#!/usr/bin/env python3
"""Serve the local owner client on 127.0.0.1 with isolated, fake planets."""
import argparse
import contextlib
import fcntl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import signal
import re
import threading
import traceback
import webbrowser

from office import Office, EXAMPLES, HERE
from protocol.planets import Pair, private_dir
from protocol.message import AlreadySubmitted

def page(preview=False,nonce=""):
    def load(name): return (HERE/"web"/name).read_text()
    code="\n".join([load("sigils.js"),load("icons.js"),load("preview.js") if preview else "",
                    load("mail.js")])
    demo=json.dumps(EXAMPLES if preview else {"labels":EXAMPLES["labels"]},ensure_ascii=False).replace("<",r"\u003c")
    return (load("index.html").replace("$STYLES",load("mail.css")).replace("$NONCE",nonce)
            .replace("$JS","'use strict';\nconst localPreview="+json.dumps(preview)+", fixtures="+demo+";\n"+code)).encode("utf-8")

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def setup(self):
        super().setup()
        self.connection.settimeout(15)
    def reply(self,code,body,mime="application/json",nonce=""):
        if not isinstance(body,bytes):
            body=json.dumps(body,ensure_ascii=False,separators=(",",":")).encode("utf8")
        self.send_response(code)
        self.send_header("Content-Type",mime+"; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Content-Type-Options","nosniff")
        if self.client_allowed() and self.path=="/api":
            self.send_header("Access-Control-Allow-Origin",self.server.origin)
            self.send_header("Access-Control-Allow-Headers","Authorization, Content-Type")
            self.send_header("Access-Control-Allow-Methods","POST")
            self.send_header("Vary","Origin")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'nonce-"+nonce+
                         "'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)
    def client_allowed(self):
        return bool(self.server.origin and self.headers.get("Origin")==self.server.origin
                    and self.headers.get("Host")==self.server.host)
    def do_OPTIONS(self):
        if self.path!="/api" or not self.client_allowed():
            return self.reply(403,{"error":"Only the configured client can access this API."})
        self.reply(204,b"")
    def allowed(self):
        return (self.headers.get("Host")==self.server.host and
                self.headers.get("Origin") in (None,"http://"+self.server.host) and
                self.headers.get("Sec-Fetch-Site") in (None,"same-origin","none"))
    def do_GET(self):
        if not self.allowed(): return self.reply(403,{"error":"Only local access."})
        if self.path!="/": return self.reply(404,{"error":"Unknown resource."})
        n=secrets.token_urlsafe(18)
        self.reply(200,page(nonce=n),"text/html",n)
    def do_POST(self):
        if self.path!="/api" or not (self.allowed() or self.client_allowed()): return self.reply(403,{"error":"Local API only."})
        auth=self.headers.get("Authorization","")
        if not auth.startswith("Bearer ") or not auth.isascii():
            return self.reply(401,{"error":"Use the link printed by the launcher."})
        token=auth[7:]
        if not token: return self.reply(401,{"error":"Missing session."})
        bot=None if secrets.compare_digest(token,self.server.owner) else token
        if self.headers.get_content_type()!="application/json": return self.reply(415,{"error":"Expected JSON."})
        try:
            size=int(self.headers.get("Content-Length","0"))
            limit=2*1024*1024 if bot is not None else 32*1024*1024
            if not 0<size<=limit: return self.reply(413,{"error":"Request too large."})
            payload=json.loads(self.rfile.read(size))
            result=self.server.office.request(payload,bot)
        except AlreadySubmitted as exc:
            return self.reply(409,{"error":str(exc),**exc.receipt})
        except (ValueError,KeyError,TypeError,OverflowError,RecursionError) as exc:
            reason=str(exc) if type(exc).__name__ in ("PolicyError","Reject") else "Invalid request."
            return self.reply(409,{"error":reason})
        except Exception:
            traceback.print_exc()
            return self.reply(503,{"error":"Connection interrupted. Refresh before trying again."})
        self.reply(200,result)

@contextlib.contextmanager
def serve(office,port=0,origin=None):
    if origin:
        match=re.fullmatch(r"https?://(?:localhost|127\.0\.0\.1):([0-9]{1,5})",origin)
        if not match or not 1<=int(match[1])<=65535:
            raise ValueError("The optional client origin must be an exact local hostname and port.")
    with ThreadingHTTPServer(("127.0.0.1",port),Handler) as server:
        server.host="127.0.0.1:"+str(server.server_port)
        server.office=office
        server.origin=origin
        server.owner=secrets.token_urlsafe(32)
        server.url="http://"+server.host+"/#"+server.owner
        thread=threading.Thread(target=server.serve_forever,args=(.2,),daemon=True)
        thread.start()
        try: yield server
        finally:
            server.shutdown()
            thread.join(3)
            with office.lock: pass

@contextlib.contextmanager
def running(state,build,examples=True,port=0,standalone=False,origin=None):
    private_dir(state)
    with (state/"local.lock").open("a") as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise RuntimeError("This local mail instance is already running.") from None
        pair=Pair(state,build,standalone=standalone)
        office=Office(pair)
        with pair.running(),(office.network.running() if office.network else contextlib.nullcontext()):
            office.start(examples)
            with serve(office,port,origin) as server:
                yield server

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state",type=Path,required=True,help="New private folder or an existing local demo state")
    parser.add_argument("--build",type=Path,default=Path(os.getenv("LAB_BUILD",HERE/"runtime")))
    parser.add_argument("--port",type=int,default=0)
    parser.add_argument("--open",action="store_true",help="Open the owner's local link in the default browser.")
    parser.add_argument("--empty",action="store_true",help="Start a new state without the example mail and test credits.")
    parser.add_argument("--standalone",action="store_true",help="Both planets on private direct transport. No hosting module or billing state is needed.")
    parser.add_argument("--client-origin",help="Opt in to one Tlon web development origin, for example http://127.0.0.1:3100")
    args=parser.parse_args()
    os.umask(0o077)
    stop=threading.Event()
    def end(*_): stop.set()
    signal.signal(signal.SIGHUP,end)
    signal.signal(signal.SIGTERM,end)
    signal.signal(signal.SIGINT,end)
    print("Starting two private test planets. First boot can take a minute.",flush=True)
    with running(args.state.absolute(),args.build.absolute(),not args.empty,args.port,args.standalone,args.client_origin) as server:
        print("Local demo only. Test stamps and .test addresses. Keep this link private.",flush=True)
        print(server.url,flush=True)
        if args.open: webbrowser.open(server.url)
        print("Press Ctrl-C to stop cleanly. Your mail stays in the two local piers.",flush=True)
        stop.wait()
    print("Mail stopped.",flush=True)

if __name__=="__main__": main()
