"""Bounded MIME and content-addressed, pier-local storage for the mail lab."""
import base64
import binascii
import hashlib
import json
import os
import re
import stat
import tempfile
import unicodedata
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from urllib.parse import quote

MAX_FILES = 8
MAX_FILES_BYTES = 1 << 20
MAX_WIRE = 2 << 20
MAX_LINES = 32768
MAX_NAME = 150
TYPE = re.compile(r"[a-z0-9][a-z0-9!#$&^_.+-]{0,48}/[a-z0-9][a-z0-9!#$&^_.+-]{0,75}")
DIGEST = re.compile(r"[a-f0-9]{64}")
MULTI = 'multipart/mixed; boundary="=_planet_mail"'
MARK = b"--=_planet_mail"
DEFAULT = "application/octet-stream"


class Reject(ValueError):
    """A safe message for the local API."""


def check(ok, message):
    if not ok:
        raise Reject(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(folder, key):
    check(isinstance(key, str) and DIGEST.fullmatch(key), "Invalid mail object.")
    try:
        check(not folder.is_symlink(), "Invalid mail folder.")
        fd = os.open(folder / key, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            st = os.fstat(fd)
            check(stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid() and
                  not st.st_mode & 0o077 and st.st_size <= MAX_WIRE, "Invalid mail object.")
            raw = stream.read(MAX_WIRE + 1)
    except OSError as exc:
        raise Reject("Missing mail content. Restore the complete pier.") from exc
    check(len(raw) <= MAX_WIRE and sha(raw) == key, "Mail content failed its integrity check.")
    return raw


def store(folder, raw, *, created=None):
    """Bytes are durable before their reference can replace the Gall copy."""
    from .planets import private_dir
    check(len(raw) <= MAX_WIRE, "Message exceeds the wire limit.")
    private_dir(folder)
    key = sha(raw)
    target = folder / key
    if not target.exists():
        with tempfile.NamedTemporaryFile(dir=folder) as tmp:
            tmp.write(raw)
            tmp.flush()
            os.fsync(tmp.fileno())
            try:
                os.link(tmp.name, target)
                if created is not None:
                    created.append(target)
            except FileExistsError:
                pass
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    load(folder, key)
    return key


def clean_name(value):
    text = unicodedata.normalize("NFC", str(value or "")).replace("\\", "/").split("/")[-1]
    text = "".join(c if c.isprintable() and c not in ':*?"<>|' else "_" for c in text)
    return text.encode("utf-8", "replace")[:MAX_NAME].decode("utf-8", "ignore").strip(" .") or "attachment.bin"


def describe(name, kind, data):
    return dict(name=clean_name(name), type=kind if TYPE.fullmatch(kind) else DEFAULT,
                size=len(data), sha256=sha(data))


def decode(value, limit=MAX_FILES_BYTES):
    check(isinstance(value, str) and len(value) <= 4 * ((limit + 2) // 3), "File is too large.")
    try:
        raw = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise Reject("Invalid base64 file.") from exc
    check(len(raw) <= limit, "File is too large.")
    return raw


def upload(item):
    check(isinstance(item, dict) and isinstance(item.get("name"), str), "File name required.")
    name, kind = item["name"], item.get("type") or DEFAULT
    check(clean_name(name) == name, "Use a plain file name up to 150 bytes, without paths or controls.")
    check(isinstance(kind, str) and TYPE.fullmatch(kind.lower()) and
          not kind.lower().startswith(("multipart/", "message/")), "Invalid file type.")
    data = decode(item.get("data"))
    meta = describe(name, kind.lower(), data)
    check(all(k not in item or item[k] == meta[k] for k in ("size", "sha256")), "File changed.")
    return meta, data


def manifest(items):
    return json.dumps(items, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def encode(raw):
    return base64.encodebytes(raw).replace(b"\n", b"\r\n")


def multipart(body, files):
    """The boundary cannot occur at the start of a base64 line."""
    check(0 < len(files) <= MAX_FILES and sum(len(data) for _, data in files) <= MAX_FILES_BYTES,
          "Attach up to 8 files totaling 1 MiB.")
    parts = [MARK, b"Content-Type: text/plain; charset=utf-8", b"Content-Transfer-Encoding: base64",
             b"", encode(body.replace("\n", "\r\n").encode()).rstrip(b"\r\n")]
    for meta, data in files:
        filename = quote(meta["name"], safe="")
        parts.extend([MARK, b"Content-Type: " + meta["type"].encode("ascii"),
                      b"Content-Disposition: attachment; filename*=utf-8''" + filename.encode("ascii"),
                      b"Content-Transfer-Encoding: base64", b"", encode(data).rstrip(b"\r\n")])
    return b"\r\n".join(parts + [MARK + b"--", b""])


class PlainHTML(HTMLParser):
    """Text fallback only. Never render, load a URL or expose active markup."""
    hidden = {"head", "script", "style", "template", "noscript", "svg"}
    blocks = {"br", "p", "li", "div", "h1", "h2", "tr", "blockquote"}

    def __init__(self):
        super().__init__()
        self.skip = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.hidden:
            self.skip += 1
        if not self.skip and tag in self.blocks:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.hidden and self.skip:
            self.skip -= 1
        if not self.skip and tag in self.blocks:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def parse(raw):
    check(len(raw) <= MAX_WIRE, "Message too large.")
    return BytesParser(policy=policy.default).parsebytes(raw)


def body_text(msg):
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None or part.get_filename():
        return "[No text body]"
    try:
        value = part.get_content()
    except (LookupError, UnicodeError, ValueError):
        value = (part.get_payload(decode=True) or b"").decode("utf8", "replace")
    if not isinstance(value, str):
        return "[Unsupported body]"
    if part.get_content_type() == "text/html":
        parser = PlainHTML()
        parser.feed(value)
        parser.close()
        value = re.sub(r"\n{2,}", "\n", "".join(parser.parts)).strip()
    text = value.replace("\r\n", "\n").replace("\r", "\n")
    return text if len(text) <= 65536 else text[:65536] + "\n[Body shortened. Full text in export.]"


def unpack(msg):
    files = []
    pending = [msg]
    while pending:
        part = pending.pop()
        kind = part.get_content_type().lower()
        name = part.get_filename()
        if part.is_multipart() and kind.startswith("multipart/"):
            pending.extend(reversed(list(part.iter_parts())))
        elif name or part.get_content_disposition() == "attachment" or kind not in ("text/plain", "text/html"):
            data = part.get_payload(decode=True)
            if data is None:
                # Preserve encapsulated messages as files. Never open their contents inline.
                data = part.as_bytes(policy=policy.SMTP)
            files.append((describe(name, kind, data), data))
            if len(files) >= 64:
                break
    return files


def bundled(folder, row):
    if not row["bundle"]:
        check(row["files"] == "[]", "Missing file bundle.")
        return []
    raw = load(folder, row["bundle"])
    files = unpack(parse(b"Content-Type: " + MULTI.encode() + b"\r\n\r\n" + raw))
    check(manifest([meta for meta, _ in files]) == row["files"] and
          multipart(row["body"], files) == raw, "Attachment list changed. Review the draft again.")
    return files
