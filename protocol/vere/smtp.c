/// @file
/// Local fixture. Only two loopback destinations. No public bind or dial.
/// The free path never reads a postage grant. On the hosted path the native
/// transport consumes a short-lived grant issued by the host outside Arvo.
/// The vane makes all SMTP decisions. TCP handles never enter Arvo.
#include "vere.h"
#include <openssl/ssl.h>
#include <openssl/err.h>
#include <openssl/pem.h>
#include <openssl/evp.h>
#include <time.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <stdlib.h>
#include <string.h>

#define SMTP_TAG c3_s4('s','m','t','p')
#define SMTP_SIGN c3_s4('s','i','g','n')
#define SMTP_DIAL c3_s4('d','i','a','l')
#define SMTP_STLS c3_s4('s','t','l','s')
#define SMTP_SECU c3_s4('s','e','c','u')
#define SMTP_PEERS 8
#define SMTP_LINES 256
#define SMTP_BYTES 16384
#define SMTP_MESSAGE (2u * 1024u * 1024u)
#define SMTP_IDLE 30000
// A recipient may be committing thousands of lines on slow storage. The
// final DATA response gets its own bounded budget, independently of the UI.
#define SMTP_FINAL 180000
#define SMTP_TTL 300000

typedef struct smtp_driver smtp_driver;
typedef struct smtp_peer {
  uv_tcp_t          tcp;
  uv_write_t        write;
  uv_connect_t      connect;
  smtp_driver*      driver;
  struct smtp_peer* next;
  c3_w              id;
  uint64_t          expires, idle;
  int               waiting, writing, quit;
  int               relay, envelope;
  long              expiry;
  char              permit[65], from[256], to[256];
  int               start_tls, secure, body;
  SSL*              ssl;
  char              wire[16384];
  size_t            used;
  char*             message;       // signed DATA only, bounded and owned until close
  size_t            start, length;
  char              in[SMTP_BYTES], out[SMTP_BYTES];
} smtp_peer;

struct smtp_driver {
  u3_auto     car;              // must be first
  uv_tcp_t    listener;
  uv_timer_t  timer;
  SSL_CTX    *client, *server;
  smtp_peer*  peers;
  c3_w        serial, count;
  unsigned    batch;
  int         port, peer_port, relay_port, active, refs, garden, managed;
  const char *grant;
  EVP_PKEY   *dkim;
  const char *peer_mx, *peer_ip, *local_ip, *store;
};

static void smtp_pump(smtp_peer* p);

static void
smtp_plan(smtp_driver* d, u3_noun card)
{
  u3_noun wire = u3nc(SMTP_TAG, u3_nul);
  u3_auto_plan(&d->car, u3_ovum_init(0, SMTP_TAG, wire, card));
}

static void
smtp_free_peer(uv_handle_t* h)
{
  smtp_peer* p = h->data;
  SSL_free(p->ssl);
  if ( p->message ) c3_free(p->message);
  c3_free(p);
}

// Unlink before starting close. In-flight write callbacks check is_closing.
static void
smtp_close(smtp_peer* p, int notify)
{
  smtp_driver* d = p->driver;
  smtp_peer** link = &d->peers;
  while ( *link != p ) link = &(*link)->next;
  *link = p->next;
  d->count--;
  if ( notify ) smtp_plan(d, u3nc(c3__shut, p->id));
  uv_close((uv_handle_t*)&p->tcp, smtp_free_peer);
}

static void
smtp_sweep(uv_timer_t* timer)
{
  smtp_driver* d = timer->data;
  uint64_t now = uv_now(u3L);
  smtp_peer *p = d->peers, *next;
  for ( ; p; p = next ) {
    next = p->next;
    if ( now >= p->idle || now >= p->expires ) {
      u3l_log("smtp: %s lab connection timed out",p->id ? "inbound" : "outbound");
      smtp_close(p, 1);
    }
  }
}

// Move ciphertext through memory BIOs, so the libuv loop never blocks
// on a handshake. SSL and key material remain in Vere.
static int
smtp_tls_begin(smtp_peer* p)
{
  BIO *rb = BIO_new(BIO_s_mem()), *wb = BIO_new(BIO_s_mem());
  p->ssl = SSL_new(p->id ? p->driver->server : p->driver->client);
  if ( !rb || !wb || !p->ssl ) {
    BIO_free(rb);
    BIO_free(wb);
    return 0;
  }
  SSL_set_bio(p->ssl, rb, wb); // transfers ownership
  if ( p->id ) SSL_set_accept_state(p->ssl);
  else {
    const char *authority = p->relay ? "out.bots.test" : p->driver->peer_mx;
    SSL_set_connect_state(p->ssl);
    if ( 1 != SSL_set1_host(p->ssl, authority) ||
         1 != SSL_set_tlsext_host_name(p->ssl, authority) ) return 0;
  }
  return 1;
}

static void
smtp_wrote(uv_write_t* req, int status)
{
  smtp_peer* p = req->data;
  if ( uv_is_closing((uv_handle_t*)&p->tcp) ) return;
  p->writing = 0;
  if ( status ) smtp_close(p, 1);
  else smtp_pump(p);
}

static void
smtp_write(smtp_peer* p, char* bytes, unsigned n)
{
  uv_buf_t buf = uv_buf_init(bytes, n);
  p->write.data = p;
  p->writing = 1;
  if ( uv_write(&p->write, (uv_stream_t*)&p->tcp, &buf, 1, smtp_wrote) ) {
    smtp_close(p, 1);
  }
}

// Drain all pending ciphertext before issuing any further socket reads.
static int
smtp_flush(smtp_peer* p)
{
  BIO* wb = SSL_get_wbio(p->ssl);
  if ( !BIO_ctrl_pending(wb) ) return 0;
  int n = BIO_read(wb, p->wire, sizeof(p->wire));
  if ( n <= 0 ) smtp_close(p, 1);
  else smtp_write(p, p->wire, (unsigned)n);
  return 1;
}

static void
smtp_alloc(uv_handle_t* h, size_t suggested, uv_buf_t* buf)
{
  smtp_peer* p = h->data;
  *buf = p->ssl
       ? uv_buf_init(p->wire, sizeof(p->wire))
       : uv_buf_init(p->in + p->used, (unsigned int)(sizeof(p->in) - p->used));
}

static void
smtp_read(uv_stream_t* stream, ssize_t n, const uv_buf_t* buf)
{
  smtp_peer* p = stream->data;
  if ( !n ) return;
  uv_read_stop(stream);
  if ( n < 0 ) { smtp_close(p, 1); return; }
  if ( p->ssl ) {
    if ( n != BIO_write(SSL_get_rbio(p->ssl), buf->base, (int)n) ) {
      smtp_close(p, 1);
      return;
    }
  }
  else p->used += (size_t)n;
  smtp_pump(p);
}

static void
smtp_need_input(smtp_peer* p)
{
  if ( uv_read_start((uv_stream_t*)&p->tcp, smtp_alloc, smtp_read) ) {
    smtp_close(p, 1);
  }
}

// Retain coalesced input. Read a line or a bounded group per Arvo grant.
// Reject bare LF, embedded CR, NUL and non-ASCII before making a cord.
static void
smtp_pump(smtp_peer* p)
{
  if ( p->start_tls ) {
    p->start_tls = 0;
    if ( p->used || p->ssl || !smtp_tls_begin(p) ) { smtp_close(p, 1); return; }
  }
  if ( p->ssl && smtp_flush(p) ) return;
  // Feed at most one block to the TLS BIO per write completion. Never
  // borrow an Arvo atom or reuse a libuv buffer during an async write.
  while ( p->message && p->start < p->length ) {
    size_t left = p->length - p->start;
    int n = (int)(left > SMTP_BYTES ? SMTP_BYTES : left);
    ERR_clear_error();
    if ( !p->secure || SSL_write(p->ssl, p->message + p->start, n) != n ) {
      smtp_close(p, 1); return;
    }
    p->start += (size_t)n;
    p->idle=uv_now(u3L)+SMTP_FINAL;
    if ( smtp_flush(p) ) return;
  }
  if ( p->message ) { c3_free(p->message); p->message = NULL; }
  if ( p->quit ) { smtp_close(p, 1); return; }
  if ( p->ssl && !p->secure ) {
    if ( !SSL_is_init_finished(p->ssl) ) {
      ERR_clear_error();
      int n = SSL_do_handshake(p->ssl);
      if ( n != 1 ) {
        if ( SSL_ERROR_WANT_READ != SSL_get_error(p->ssl,n) ) {
          smtp_close(p, 1);
          return;
        }
        if ( !smtp_flush(p) ) smtp_need_input(p);
        return;
      }
      if ( smtp_flush(p) ) return;
    }
    if ( !p->id && X509_V_OK != SSL_get_verify_result(p->ssl) ) {
      smtp_close(p, 1);
      return;
    }
    p->secure = 1;
    p->waiting = 1;
    u3l_log("smtp: %s handshake complete (%s)", p->id ? "server" : "client",
            SSL_get_version(p->ssl));
    smtp_plan(p->driver, u3nc(SMTP_SECU, p->id));
    return;
  }
  char* lf;
  while ( !(lf = memchr(p->in, '\n', p->used)) ) {
    if ( p->used >= 1001 ) { smtp_close(p, 1); return; }
    if ( !p->ssl ) { smtp_need_input(p); return; }
    ERR_clear_error();
    int n = SSL_read(p->ssl, p->in+p->used, (int)(sizeof(p->in)-p->used));
    if ( n <= 0 ) {
      if ( SSL_ERROR_WANT_READ != SSL_get_error(p->ssl, n) ) {
        smtp_close(p, 1);
        return;
      }
      if ( !smtp_flush(p) ) smtp_need_input(p);
      return;
    }
    p->used += (size_t)n;
    if ( smtp_flush(p) ) return;
  }
  // The vane grants a batch only for DATA. Never wait to fill it. Leave
  // bytes after a dot line for the next command, even in a single TCP read.
  struct { size_t off, len; } rows[SMTP_LINES];
  unsigned count = 0, limit = p->body ? p->driver->batch : 1;
  size_t off = 0;
  while ( lf && count < limit ) {
    char* start = p->in + off;
    size_t n = (size_t)(lf - start);
    if ( !n || n > 1000 || start[n-1] != '\r' ) {
      smtp_close(p, 1);
      return;
    }
    for ( size_t i = 0; i < n-1; i++ ) {
      unsigned char c = (unsigned char)start[i];
      if ( c != 9 && (c < 32 || c > 126) ) {
        smtp_close(p, 1);
        return;
      }
    }
    rows[count].off = off;
    rows[count++].len = n-1;
    off += n+1;
    if ( count == limit || (n == 2 && '.' == start[0]) ) break;
    lf = memchr(p->in + off, '\n', p->used - off);
  }
  u3_noun payload = u3_nul;
  while ( count ) {
    --count;
    u3_noun row = u3i_bytes((c3_w)rows[count].len, (c3_y*)p->in + rows[count].off);
    payload = p->body ? u3nc(row, payload) : row;
  }
  p->used -= off;
  memmove(p->in, p->in + off, p->used);
  p->idle = uv_now(u3L) + SMTP_IDLE;
  p->waiting = 1;
  c3_w tag = p->body ? c3__many : c3__line;
  smtp_plan(p->driver, u3nt(tag, p->id, payload));
}

// Only a trusted runtime can read this fixed, private, one-shot permit.
// There is no network token or payment information in the ship event log.
// A missing grant fails closed, even when the user runs their own Gall code.
static int
smtp_permit(smtp_peer *p, u3_atom uid)
{
  smtp_driver *d = p->driver;
  if ( !d->managed ) return 1;
  if ( !d->grant ) return 0;
  char grant[800], route = 0, tail = 0;
  // Scope a permit to one queued job. Never consume another job's file.
  char path[4096], id[65];
  c3_w size = u3r_met(3, uid);
  if ( size < 5 || size >= sizeof(id) ) return 0;
  u3r_bytes(0, size, (c3_y*)id, uid);
  id[size] = 0;
  if ( strncmp(id,"out-",4) || strspn(id+4,"0123456789abcdef.-") != size-4 ) return 0;
  int pl = snprintf(path,sizeof(path),"%s.%s",d->grant,id);
  if ( pl < 1 || (size_t)pl >= sizeof(path) ) return 0;
  int fd = open(path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
  if ( fd < 0 ) return 0;
  struct stat st;
  int ok = !fstat(fd, &st) && S_ISREG(st.st_mode) && !(st.st_mode & 0077)
      && st.st_uid == geteuid() && st.st_size > 0 && st.st_size < sizeof(grant)
      && !unlink(path);
  ssize_t n = ok ? read(fd, grant, sizeof(grant)-1) : -1;
  close(fd);
  if ( n <= 0 || n != st.st_size ) return 0;
  grant[n] = 0;
  if ( 5 != sscanf(grant, "%c %ld %64[0-9a-f] %255s %255s %c",
                   &route, &p->expiry, p->permit, p->from, p->to, &tail)
       || strlen(p->permit)!=64 || (route!='S' && route!='D')
       || p->expiry < time(NULL) || p->expiry > time(NULL)+120 ) return 0;
  p->relay = route=='S';
  return 1;
}

// Read exactly one immutable MIME body from this pier by its SHA-256.
// Filenames and paths in email never reach openat. A missing or modified
// file aborts the transfer before we send any DATA bytes.
static int
smtp_bundle(smtp_peer *p, size_t at, c3_w *n)
{
  char key[65], hex[65];
  if ( !p->driver->store || *n != at+64+3 ) return 0;
  memcpy(key,p->out+at,64);
  key[64]=0;
  if ( strspn(key,"0123456789abcdef") != 64 ) return 0;
  int dir = open(p->driver->store,O_RDONLY | O_NOFOLLOW | O_DIRECTORY);
  if ( dir < 0 ) return 0;
  int fd = openat(dir,key,O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
  close(dir);
  if ( fd < 0 ) return 0;
  struct stat st;
  int ok = !fstat(fd,&st) && S_ISREG(st.st_mode) && !(st.st_mode & 0077)
        && st.st_uid == geteuid() && st.st_size > 2
        && st.st_size <= SMTP_MESSAGE - at - 1024;
  size_t len = ok ? (size_t)st.st_size : 0, pos = 0;
  char *body = p->message + at;
  while ( pos < len ) {
    ssize_t part = read(fd,body+pos,len-pos);
    if ( part <= 0 ) break;
    pos += (size_t)part;
  }
  close(fd);
  unsigned char digest[EVP_MAX_MD_SIZE];
  unsigned int count = 0;
  if ( !ok || pos != len || memcmp(body+len-2,"\r\n",2) ||
       EVP_Digest(body,len,digest,&count,EVP_sha256(),NULL) != 1 || count!=32 ) return 0;
  for ( int i=0; i<32; ++i ) snprintf(hex+2*i,3,"%02x",digest[i]);
  if ( memcmp(hex,key,64) ) return 0;
  // Generated multipart bodies are 7-bit, never dot-leading and contain
  // only CRLF line endings. Enforce that contract again at the wire.
  size_t col=0, lines=0;
  for ( size_t i=0; i<len; ++i ) {
    unsigned char c=(unsigned char)body[i];
    if ( c=='\r' ) {
      if ( ++i>=len || body[i]!='\n' || ++lines>32750 ) return 0;
      col=0;
    }
    else if ( c<32 || c>126 || (!col && c=='.') || ++col>998 ) return 0;
  }
  p->message[at+len]='.';
  *n=(c3_w)(at+len+1);
  return 1;
}

// Verify the frozen To/From, Message-ID, subject, threading and UTF-8 body
// before signing. Host and ship agree on LF for line breaks in the draft.
// Only the transport converts those to MIME CRLF and folds base64 at 76.
static int
smtp_encode(smtp_peer *p, c3_w *n)
{
  unsigned char raw[3600], encoded[5000], digest[EVP_MAX_MD_SIZE];
  unsigned int len;
  if ( *n < 9 || memcmp(p->out + *n - 3, "\r\n.", 3) ) return 0;
  if ( p->driver->managed ) {
    if ( p->envelope != 2 || p->expiry < time(NULL) ||
         1 != EVP_Digest(p->out,*n,digest,&len,EVP_sha256(),NULL) || len!=32 ) return 0;
    char hex[65];
    for ( int i=0; i<32; ++i ) snprintf(hex + 2*i,3,"%02x",digest[i]);
    if ( memcmp(hex,p->permit,64) ) return 0;
    p->envelope=3;
  }
  p->out[*n]=0;
  char *sep=strstr(p->out,"\r\n\r\n");
  if ( !sep ) return 0;
  size_t at=(size_t)(sep-p->out)+4, used=0;
  p->message = c3_malloc(SMTP_MESSAGE+2);
  memcpy(p->message,p->out,at);
  if ( strstr(p->out,"\r\nContent-Type: multipart/mixed;") ) {
    return smtp_bundle(p,at,n);
  }
  for ( size_t i=at; i<*n-3; ++i ) {
    unsigned char c=(unsigned char)p->out[i];
    if ( !c || c=='\r' || used+2>sizeof(raw) ) return 0;
    if ( c=='\n' ) raw[used++]='\r';
    raw[used++]=c;
  }
  if ( !used ) return 0;
  int b=EVP_EncodeBlock(encoded,raw,(int)used);
  if ( b<=0 ) return 0;
  for ( int pos=0; pos<b; ) {
    int width=(b-pos>76)?76:b-pos;
    if ( at+width+4>=SMTP_MESSAGE ) return 0;
    memcpy(p->message+at,encoded+pos,width); at+=width; pos+=width;
    memcpy(p->message+at,"\r\n",2); at+=2;
  }
  p->message[at++]='.';
  *n=(c3_w)at;
  return 1;
}

// Restricted DKIM signer for the exact headers and base64 body emitted here.
// The DKIM key lives outside the planet and is unique to this test domain.
static int
smtp_sign(smtp_peer* p, c3_w* n)
{
  static const char* days[] = {"Sun","Mon","Tue","Wed","Thu","Fri","Sat"};
  static const char* months[] = {"Jan","Feb","Mar","Apr","May","Jun",
                                 "Jul","Aug","Sep","Oct","Nov","Dec"};
  smtp_driver* d = p->driver;
  if ( p->id || !p->secure || !d->dkim || *n < 9 ||
       memcmp(p->message + *n - 3, "\r\n.", 3) ) return 0;
  p->message[*n] = 0;
  char* split = strstr(p->message, "\r\n\r\n");
  if ( !split || split - p->message > *n - 8 ) return 0;
  size_t header_len = (size_t)(split - p->message) + 2;
  char* body = split + 4;
  if ( *body == '.' ) {
    if ( body[1] != '.' ) return 0;
    ++body;
  }
  size_t body_len = *n - (size_t)(body - p->message) - 1;
  if ( body_len < 3 ) return 0;
  time_t clock = time(NULL);
  struct tm utc;
  if ( !gmtime_r(&clock, &utc) ) return 0;
  char date[80];
  int dl = snprintf(date, sizeof(date),
        "Date: %s, %02d %s %04d %02d:%02d:%02d +0000\r\n",
        days[utc.tm_wday], utc.tm_mday, months[utc.tm_mon], 1900+utc.tm_year,
        utc.tm_hour, utc.tm_min, utc.tm_sec);
  if ( dl <= 0 || (size_t)dl >= sizeof(date) ) return 0;
  unsigned char digest[EVP_MAX_MD_SIZE], bh[64], sig[256], b64[345];
  unsigned int digest_len = 0;
  if ( 1 != EVP_Digest(body, body_len, digest, &digest_len, EVP_sha256(), NULL)
       || digest_len != 32 || 44 != EVP_EncodeBlock(bh, digest, 32) ) return 0;
  const char* opt = !strncmp(p->message, "In-Reply-To: ", 13) ? "in-reply-to:" : "";
  char pre[512];
  int pl = snprintf(pre, sizeof(pre),
          "DKIM-Signature: v=1; a=rsa-sha256; c=simple/simple; d=%s; s=lab; "
          "h=date:%sfrom:to:message-id:subject:mime-version:content-type:content-transfer-encoding; bh=%s; b=",
          d->garden ? "garden.test" : "sampel-palnet.bots.test", opt, (char*)bh);
  if ( pl <= 0 || (size_t)pl >= sizeof(pre) ) return 0;
  EVP_MD_CTX *md = EVP_MD_CTX_new();
  size_t bytes = sizeof(sig);
  int ok = md && 1 == EVP_DigestSignInit(md, NULL, EVP_sha256(), NULL, d->dkim)
              && 1 == EVP_DigestSignUpdate(md, date, (size_t)dl)
              && 1 == EVP_DigestSignUpdate(md, p->message, header_len)
              && 1 == EVP_DigestSignUpdate(md, pre, (size_t)pl)
              && 1 == EVP_DigestSignFinal(md, sig, &bytes);
  EVP_MD_CTX_free(md);
  if ( !ok || bytes != 256 || 344 != EVP_EncodeBlock(b64, sig, 256) ) return 0;
  size_t add = (size_t)pl + 344 + 2 + (size_t)dl;
  if ( add + *n + 2 > SMTP_MESSAGE ) return 0;
  memmove(p->message + add, p->message, *n);
  memcpy(p->message, pre, (size_t)pl);
  memcpy(p->message + pl, b64, 344);
  memcpy(p->message + pl + 344, "\r\n", 2);
  memcpy(p->message + pl + 346, date, (size_t)dl);
  *n += (c3_w)add;
  return 1;
}

static void
smtp_send(smtp_driver* d, c3_w id, c3_o bye, u3_atom txt, c3_w mode)
{
  smtp_peer* p = d->peers;
  while ( p && p->id != id ) p = p->next;
  if ( !p || !p->waiting || p->writing ) return;
  int start_tls = (SMTP_STLS == mode);
  p->body = (c3__read == mode);
  if ( start_tls && (p->ssl || p->used) ) { smtp_close(p, 1); return; }
  p->start_tls = start_tls;
  p->waiting = 0;
  p->quit = (c3y == bye);
  c3_w n = u3r_met(3, txt);
  if ( n > sizeof(p->out)-2 || (!n && p->quit) ) {
    smtp_close(p, 1);
    return;
  }
  if ( !n ) {
    smtp_pump(p);
    return;
  }
  u3r_bytes(0, n, (c3_y*)p->out, txt);
  if ( !p->id && (mode==c3__read || (start_tls &&
       (n!=8 || memcmp(p->out,"STARTTLS",8)))) ) { smtp_close(p,1); return; }
  if ( !p->id && d->managed && mode==c3__send && n>4 ) {
    // Constrain every client command at the host boundary, including before
    // DATA. This driver never permits a second recipient or a second DATA.
    char expected[300];
    p->out[n]=0;
    if ( !strncmp(p->out,"EHLO ",5) && !p->envelope &&
         !strcmp(p->out,"EHLO mx.sampel-palnet.bots.test") ) {}
    else if ( !strcmp(p->out,"STARTTLS") && !p->envelope ) {}
    else if ( p->secure && p->envelope<2 ) {
      if ( !p->envelope ) snprintf(expected,sizeof(expected),"MAIL FROM:<%s>",p->from);
      else snprintf(expected,sizeof(expected),"RCPT TO:<%s>",p->to);
      if ( strlen(expected)!=n || memcmp(expected,p->out,n) || p->expiry < time(NULL) ) {
        smtp_close(p,1); return;
      }
      ++p->envelope;
    }
    else { smtp_close(p,1); return; }
  }
  if ( !p->id && d->managed && mode==c3__send && n && n<=4 &&
       !((n==4 && !memcmp(p->out,"DATA",4) && p->secure && p->envelope==2) ||
         (n==4 && !memcmp(p->out,"QUIT",4))) ) { smtp_close(p,1); return; }
  if ( mode == SMTP_SIGN && (!smtp_encode(p,&n) || !smtp_sign(p, &n)) ) {
    u3l_log("smtp: no signature, aborting lab transfer");
    smtp_close(p, 1);
    return;
  }
  if ( mode == SMTP_SIGN ) {
    memcpy(p->message+n, "\r\n", 2);
    p->start=0;
    p->length=n+2;
    p->idle=uv_now(u3L)+SMTP_FINAL;
    smtp_pump(p);
    return;
  }
  memcpy(p->out+n, "\r\n", 2);
  if ( !p->ssl ) { smtp_write(p, p->out, n+2); return; }
  ERR_clear_error();
  if ( !p->secure || SSL_write(p->ssl, p->out, (int)n+2) != (int)n+2 ) {
    smtp_close(p, 1);
    return;
  }
  if ( p->quit ) SSL_shutdown(p->ssl);
  smtp_pump(p);
}

static void
smtp_accept(uv_stream_t* srv, int status)
{
  smtp_driver* d = srv->data;
  if ( status ) return;
  smtp_peer* p = c3_calloc(sizeof(*p));
  if ( uv_tcp_init(u3L, &p->tcp) ) { c3_free(p); return; }
  p->tcp.data = p;
  if ( uv_accept(srv, (uv_stream_t*)&p->tcp) || d->count >= SMTP_PEERS ||
       d->serial >= 0x7ffffffe || d->car.dep_h >= 64 ) {
    uv_close((uv_handle_t*)&p->tcp, smtp_free_peer);
    return;
  }
  uv_tcp_nodelay(&p->tcp, 1);
  p->driver = d;
  p->id = ++d->serial;
  p->idle = uv_now(u3L) + SMTP_IDLE;
  p->expires = uv_now(u3L) + SMTP_TTL;
  p->waiting = 1;
  p->next = d->peers;
  d->peers = p;
  d->count++;
  smtp_plan(d, u3nc(c3__open, p->id));
}

static void
smtp_listen(smtp_driver* d)
{
  if ( d->active ) return;
  struct sockaddr_storage addr;
  memset(&addr, 0, sizeof(addr));
  int v6 = !strcmp(d->local_ip,"::1");
  int err = v6
          ? uv_ip6_addr("::1", d->port, (struct sockaddr_in6*)&addr)
          : uv_ip4_addr("127.0.0.1", d->port, (struct sockaddr_in*)&addr);
  if ( !err ) err = uv_tcp_bind(&d->listener, (const struct sockaddr*)&addr,
                                 v6 ? UV_TCP_IPV6ONLY : 0);
  if ( !err ) err = uv_timer_start(&d->timer, smtp_sweep, 1000, 1000);
  if ( !err ) err = uv_listen((uv_stream_t*)&d->listener, SMTP_PEERS, smtp_accept);
  if ( err ) {
    u3l_log("smtp: listener unavailable: %s", uv_strerror(err));
    return;
  }
  d->active = 1;
  u3l_log("smtp: body batch cap %u lines, %u bytes", d->batch, SMTP_BYTES);
  u3l_log("smtp: lab listener %s:%d (fake only)",
          v6 ? "[::1]" : "127.0.0.1", d->port);
}

// The lab client (id 0) can connect ONLY to the other loopback address.
// No destination supplied by Arvo, email content, or a remote peer.
static void
smtp_connected(uv_connect_t* req, int status)
{
  smtp_peer* p = req->data;
  if ( uv_is_closing((uv_handle_t*)&p->tcp) ) return;
  if ( status ) smtp_close(p, 1);
  else smtp_pump(p);
}

static void
smtp_dial(smtp_driver* d, u3_atom uid)
{
  for ( smtp_peer* q = d->peers; q; q = q->next ) {
    if ( !q->id ) return;
  }
  smtp_peer* p = c3_calloc(sizeof(*p));
  if ( !d->active || d->count > SMTP_PEERS - 2 || uv_tcp_init(u3L, &p->tcp) ) {
    c3_free(p);
    smtp_plan(d, u3nc(c3__shut, 0));
    return;
  }
  p->tcp.data = p;
  p->connect.data = p;
  p->driver = d;
  p->idle = uv_now(u3L) + SMTP_IDLE;
  p->expires = uv_now(u3L) + SMTP_TTL;
  p->next = d->peers;
  d->peers = p;
  d->count++;
  struct sockaddr_storage addr;
  memset(&addr, 0, sizeof(addr));
  if ( !smtp_permit(p,uid) ) {
    u3l_log("smtp: no valid hosted permit, refusing dial");
    smtp_close(p,1); return;
  }
  int port = p->relay ? d->relay_port : d->peer_port;
  const char *ip = p->relay ? "127.0.0.1" : d->peer_ip;
  int v6 = !strcmp(ip,"::1");
  struct sockaddr_storage source;
  memset(&source,0,sizeof(source));
  int err = v6 ? uv_ip6_addr(ip,port,(struct sockaddr_in6*)&addr)
               : uv_ip4_addr(ip,port,(struct sockaddr_in*)&addr);
  if ( !err ) err = v6 ? uv_ip6_addr("::1",0,(struct sockaddr_in6*)&source)
                        : uv_ip4_addr("127.0.0.1",0,(struct sockaddr_in*)&source);
  if ( !err ) err = uv_tcp_bind(&p->tcp,(const struct sockaddr*)&source,0);
  if ( !err ) u3l_log("smtp: lab dial %s -> %s:%d", v6 ? "[::1]" : "127.0.0.1", ip, port);
  if ( err ||
       uv_tcp_connect(&p->connect, &p->tcp, (const struct sockaddr*)&addr,
                      smtp_connected) ) {
    smtp_close(p, 1);
  }
}

static c3_o
smtp_kick(u3_auto* car, u3_noun wire, u3_noun card)
{
  smtp_driver* d = (smtp_driver*)car;
  u3_noun tag, id, bye, txt;
  c3_o ok = c3n;
  if ( c3y == u3r_p(wire, SMTP_TAG, &tag) && u3_nul == tag ) {
    if ( c3y == u3r_p(card, c3__live, &tag) && u3_nul == tag ) {
      ok = c3y;
      smtp_listen(d);
    }
    else if ( c3y == u3r_p(card, SMTP_DIAL, &tag) && c3y == u3ud(tag) ) {
      ok = c3y;
      smtp_dial(d,tag);
    }
    else if ( c3y == u3r_trel(card, &tag, &id, &txt) &&
              (SMTP_STLS == tag || c3__read == tag) &&
              c3y == u3a_is_cat(id) && c3y == u3ud(txt) ) {
      ok = c3y;
      smtp_send(d, id, c3n, txt, tag);
    }
    else if ( c3y == u3r_qual(card, &tag, &id, &bye, &txt) &&
              (c3__send == tag || (SMTP_SIGN == tag && 0 == id)) && c3y == u3a_is_cat(id) &&
              (c3y == bye || c3n == bye) && c3y == u3ud(txt) ) {
      ok = c3y;
      smtp_send(d, id, bye, txt, tag);
    }
  }
  u3z(wire);
  u3z(card);
  return ok;
}

static void
smtp_talk(u3_auto* car)
{
  smtp_plan((smtp_driver*)car, u3nc(c3__born, u3_nul));
  car->liv_o = c3y;
}

static void
smtp_unref(uv_handle_t* handle)
{
  smtp_driver* d = handle->data;
  if ( !--d->refs ) {
    SSL_CTX_free(d->server);
    SSL_CTX_free(d->client);
    EVP_PKEY_free(d->dkim);
    c3_free(d);
  }
}

static void
smtp_exit(u3_auto* car)
{
  smtp_driver* d = (smtp_driver*)car;
  while ( d->peers ) smtp_close(d->peers, 0);
  uv_close((uv_handle_t*)&d->listener, smtp_unref);
  uv_close((uv_handle_t*)&d->timer, smtp_unref);
}

u3_auto*
u3_smtp_io_init(u3_pier* pier)
{
  const char* val = getenv("URBIT_SMTP_LAB_PORT");
  if ( c3y != pier->fak_o || !val || !*val ) return 0;
  char* end;
  long port = strtol(val, &end, 10);
  if ( *end || port < 1024 || port > 65535 ) return 0;
  const char* side = getenv("URBIT_MAIL_SIDE");
  if ( !side || (strcmp(side, "garden") && strcmp(side, "hosted") && strcmp(side, "owned")) ) return 0;
  const char* dial = getenv("URBIT_MAIL_PEER_PORT");
  const char* relay = getenv("URBIT_MAIL_RELAY_PORT");
  long peer_port = dial ? strtol(dial, &end, 10) : port;
  if ( *end || peer_port<1024 || peer_port>65535 ) return 0;
  long relay_port = relay ? strtol(relay, &end, 10) : port;
  if ( *end || relay_port<1024 || relay_port>65535 ) return 0;
  smtp_driver* d = c3_calloc(sizeof(*d));
  d->peer_port = (int)peer_port;
  d->relay_port = (int)relay_port;
  d->grant = getenv("URBIT_MAIL_GRANT");
  d->garden = !strcmp(side, "garden");
  d->managed = !strcmp(side, "hosted");
  // The test bootstrap resolves private MX records. Accept just the expected
  // name and loopback address. A route outside this pair disables the driver.
  d->peer_mx = getenv("URBIT_MAIL_PEER_MX");
  d->peer_ip = getenv("URBIT_MAIL_PEER_IP");
  d->local_ip = getenv("URBIT_MAIL_LOCAL_IP");
  d->store = getenv("URBIT_MAIL_BLOBS");
  if ( !d->peer_mx || !d->peer_ip || !d->local_ip || !d->store ||
       (strcmp(d->local_ip,"::1") && strcmp(d->local_ip,"127.0.0.1")) ||
       strcmp(d->peer_mx, d->garden ? "mx.sampel-palnet.bots.test" : "mx.garden.test") ||
       (strcmp(d->peer_ip,"::1") && strcmp(d->peer_ip,"127.0.0.1")) ) {
    c3_free(d);
    return 0;
  }
  if ( uv_tcp_init(u3L, &d->listener) ) { c3_free(d); return 0; }
  d->listener.data = d;
  d->refs = 1;
  if ( uv_timer_init(u3L, &d->timer) ) {
    uv_close((uv_handle_t*)&d->listener, smtp_unref);
    return 0;
  }
  d->timer.data = d;
  d->refs++;
  const char* cert = getenv("URBIT_SMTP_LAB_CERT");
  const char* key = getenv("URBIT_SMTP_LAB_KEY");
  const char* peer = getenv("URBIT_MAIL_PEER_CERT");
  const char* signing_key = getenv("URBIT_MAIL_DKIM_PATH");
  FILE* file = signing_key ? fopen(signing_key, "rb") : NULL;
  if ( file ) {
    d->dkim = PEM_read_PrivateKey(file, NULL, NULL, NULL);
    fclose(file);
  }
  d->server = SSL_CTX_new(TLS_server_method());
  d->client = SSL_CTX_new(TLS_client_method());
  if ( !d->dkim || EVP_PKEY_base_id(d->dkim) != EVP_PKEY_RSA ||
       EVP_PKEY_bits(d->dkim) != 2048 || !cert || !key || !peer || !d->client || !d->server ||
       1 != SSL_CTX_set_min_proto_version(d->server, TLS1_2_VERSION) ||
       1 != SSL_CTX_set_min_proto_version(d->client, TLS1_2_VERSION) ||
       1 != SSL_CTX_use_certificate_chain_file(d->server, cert) ||
       1 != SSL_CTX_use_PrivateKey_file(d->server, key, SSL_FILETYPE_PEM) ||
       1 != SSL_CTX_check_private_key(d->server) ||
       1 != SSL_CTX_set_default_verify_paths(d->client) ||
       1 != SSL_CTX_load_verify_locations(d->client, peer, NULL) ) {
    u3l_log("smtp: missing or invalid lab TLS configuration, disabling");
    smtp_exit(&d->car);
    return 0;
  }
  // Optional operator CA bundle augments the system paths. The lab still
  // requires the configured peer certificate, MX DNS name and loopback IP.
  const char *roots = getenv("URBIT_MAIL_CA_FILE");
  if ( roots && 1 != SSL_CTX_load_verify_locations(d->client,roots,NULL) ) {
    u3l_log("smtp: invalid CA bundle, disabling");
    smtp_exit(&d->car);
    return 0;
  }
  SSL_CTX_set_options(d->server, SSL_OP_NO_RENEGOTIATION | SSL_OP_NO_COMPRESSION);
  SSL_CTX_set_options(d->client, SSL_OP_NO_RENEGOTIATION | SSL_OP_NO_COMPRESSION);
  SSL_CTX_set_verify(d->client, SSL_VERIFY_PEER, NULL);
  // Reference mode for an otherwise identical single-line timing run.
  const char* single = getenv("URBIT_SMTP_LAB_SINGLE");
  d->batch = (single && !strcmp(single, "1")) ? 1 : SMTP_LINES;
  d->port = (int)port;
  d->car.nam_m = SMTP_TAG;
  d->car.liv_o = c3n;
  d->car.io.talk_f = smtp_talk;
  d->car.io.kick_f = smtp_kick;
  d->car.io.exit_f = smtp_exit;
  return &d->car;
}
