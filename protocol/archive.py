"""Portable owner archives. Restore never dispatches a message or copies grants."""
import base64
import json
import re

from .files import (MAX_LINES, MAX_WIRE, check, load, store, sha, decode,
                    manifest, parse, unpack, multipart, upload, MULTI)
from .message import box_id, validate, decode_subject, display
from .planets import DOMAIN, PEER


def export_mail(p):
    snap = p.snapshot()
    objects = {}
    for row in snap["letters"]:
        row["raw"] = p.raw(row).decode("ascii") if row["stage"] == "inbox" else ""
        key = row["bundle"]
        if key and key not in objects:
            objects[key] = base64.b64encode(load(p.blobs, key)).decode("ascii")
    return dict(version=2, planet="~" + p.name, domain=p.domain, objects=objects, **snap)


def restore_row(p, original, objects):
    row = dict(original)
    box = box_id(row["box"])
    stage = row["stage"]
    check(stage in ("inbox", "review", "failed", "uncertain", "accepted", "discarded",
                    "queued", "sending"), "Unknown message status.")
    check(type(row["unread"]) is bool and type(row["archived"]) is bool, "Invalid flags.")
    check(re.fullmatch(r"[a-z0-9.-]{1,80}", row["uid"]), "Invalid archive ID.")
    check(all(isinstance(row[k], str) for k in ("peer", "subject", "body", "mid", "parent", "created")),
          "Invalid archive fields.")
    check(len(row["created"]) < 100 and re.fullmatch(r"~[0-9a-f.]+", row["created"]),
          "Invalid message time.")
    display(dict(row, stage="review", files="[]", subject="Date check"))
    wire = bundle = ""
    files = "[]"
    if stage == "inbox":
        raw = row["raw"].encode("ascii")
        check(len(raw) <= MAX_WIRE and raw.count(b"\r\n") <= MAX_LINES and
              (not raw or raw.endswith(b"\r\n")) and all(
                  len(x) <= 998 and re.fullmatch(rb"[\t -~]*", x) for x in raw.split(b"\r\n")),
              "Invalid original email.")
        check(re.fullmatch(r"[A-Za-z0-9._+@-]{0,254}", row["peer"]), "Invalid envelope sender.")
        check(not any(row[k] for k in ("subject", "body", "mid", "parent")), "Invalid received message.")
        wire = sha(raw)
        check(row.get("wire", wire) == wire, "Original message hash mismatch.")
        objects[wire] = raw
    else:
        checked = validate(dict(to=row["peer"], subject=decode_subject(row["subject"]),
                                body=row["body"], parent=row["parent"], attachments=bool(row.get("bundle"))), DOMAIN[PEER[p.role]])
        check(checked["subject"] == row["subject"] and len(row["mid"]) <= 240 and
              all(32 <= ord(ch) <= 126 for ch in row["mid"]), "Invalid draft headers.")
        bundle = row.get("bundle", "")
        if bundle:
            check(bundle in objects, "Archive is missing files.")
            body = objects[bundle]
            parts = unpack(parse(b"Content-Type: " + MULTI.encode() + b"\r\n\r\n" + body))
            for meta, data in parts:
                upload(dict(meta, data=base64.b64encode(data).decode("ascii")))
            files = manifest([meta for meta, _ in parts])
            check(multipart(row["body"], parts) == body, "File bundle does not match the message.")
        check(row.get("files", "[]") == files, "Attachment list mismatch.")
    for name in ("smtpPhase", "smtpCode"):
        check(re.fullmatch(r"[a-z0-9-]{0,40}", row.get(name, "")), "Invalid receipt.")
    # No outstanding approval transfers to a new instance. Treat an active
    # handoff as ambiguous, and a waiting job as a new owner draft.
    stage = {"sending": "uncertain", "queued": "review"}.get(stage, stage)
    key = sha(json.dumps([p.name, box, row["uid"], row["created"]]).encode())
    return dict(box=box, key=key, stage=stage, peer=row["peer"], created=row["created"],
                body=row["body"], subject=row["subject"], parent=row["parent"],
                mid="" if stage == "review" else row["mid"], wire=wire, bundle=bundle,
                files=files, unread="yes" if row["unread"] else "no",
                archived="yes" if row["archived"] else "no",
                smtpPhase=row.get("smtpPhase", ""), smtpCode=row.get("smtpCode", ""))


def import_mail(p, archive):
    check(isinstance(archive, dict) and archive.get("version") in (1, 2) and
          archive.get("planet") == "~" + p.name and archive.get("domain") == p.domain,
          "Choose a mail export for this planet.")
    snap = p.snapshot()
    boxes = {box_id(b["id"]): b["kind"] for b in archive["boxes"]}
    check(len(boxes) == len(archive["boxes"]) and all(k in ("human", "bot") for k in boxes.values()),
          "Invalid mailbox directory.")
    modes = {b["id"]: b["mode"] for b in archive["boxes"]}
    check(all(mode in ("off", "receive", "review") for mode in modes.values()), "Invalid mailbox policy.")
    current = {b["id"]: b["kind"] for b in snap["boxes"]}
    check(all(current.get(b, k) == k for b, k in boxes.items()), "Mailbox identity conflict.")
    encoded = archive.get("objects", {})
    check(isinstance(encoded, dict), "Invalid file objects.")
    objects = {key: decode(value, MAX_WIRE) for key, value in encoded.items()}
    check(all(sha(data) == key for key, data in objects.items()), "File integrity check failed.")
    plans = [restore_row(p, row, objects) for row in archive["letters"]]
    check(all(r["box"] in boxes for r in plans) and len({r["key"] for r in plans}) == len(plans),
          "Missing mailbox or duplicate archive ID.")
    # Validate everything before the first write. Repeating an interrupted
    # import is safe because Gall records each original archive identity.
    for key in {r[k] for r in plans for k in ("wire", "bundle") if r[k]}:
        store(p.blobs, objects[key])
    for name, kind in boxes.items():
        if name not in current:
            mode = "off" if modes[name] == "off" else "receive"
            check(p.command(name, "policy", mode=mode, kind=kind) == "updated",
                  "Unable to restore a mailbox.")
    existing = {(r["box"], r["uid"]): r for r in snap["letters"]}
    count = 0
    for plan, old in zip(plans, archive["letters"]):
        box = plan.pop("box")
        same = existing.get((box, old["uid"]))
        if same and same["created"] == old["created"]:
            continue
        uid = p.command(box, "restore", **plan)
        check(uid.startswith(("out-", "import-")), "Could not restore message.")
        count += (box, uid) not in existing
    return count
