#!/usr/bin/env python3
"""Minimal bot reader and draft proposer for the closed Tlon Mail lab."""
import argparse
import base64
import mimetypes
from pathlib import Path
import getpass
import http.client
import json
import secrets
import sys

class Bot:
    """Keep the token with the caller. Never put it in model context."""
    def __init__(self,port,token):
        if not 1024<=port<=65535 or not token or not token.isascii():
            raise ValueError("Use the local port and the token from Connect a local bot.")
        self.port,self.token=port,token

    def _post(self,payload):
        c=http.client.HTTPConnection("127.0.0.1",self.port,timeout=15)
        try:
            c.request("POST","/api",json.dumps(payload,ensure_ascii=False).encode("utf-8"),
                      {"Content-Type":"application/json","Authorization":"Bearer "+self.token})
            response=c.getresponse()
            result=json.load(response)
            if response.status!=200:
                raise ValueError(result.get("error","Request failed."))
            if "plan" in result or len(result["boxes"])!=1 or result["boxes"][0]["kind"]!="bot":
                raise ValueError("Use a bot token from Mail settings. Keep the owner link private.")
            return result
        finally:
            c.close()

    def inbox(self):
        return self._post({"op":"snapshot"})

    def propose(self,to,subject,body,request,parent="",attachments=None):
        box=self.inbox()["boxes"][0]
        if box["mode"]!="review": raise ValueError("This bot has receive-only access.")
        return self._post(dict(op="draft",to=to,subject=subject,body=body,parent=parent,request=request,attachments=attachments or []))["uid"]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",required=True,type=int)
    p.add_argument("--to",help="Optional. Propose a new draft to this local recipient.")
    p.add_argument("--subject")
    p.add_argument("--body")
    p.add_argument("--attach", action="append", type=Path, default=[],
                   help="Propose this local file. Repeat for up to 8 files totaling 1 MiB.")
    p.add_argument("--request",help="Reuse the same request ID and content if retrying a draft.")
    args=p.parse_args()
    if (args.attach or any(v is not None for v in [args.to,args.subject,args.body])) and not (
            args.to and args.subject and (args.body or args.attach)):
        p.error("Supply --to, --subject and at least one of --body or --attach.")
    if (len(args.attach)>8 or any(not f.is_file() for f in args.attach)
            or sum(f.stat().st_size for f in args.attach)>1048576):
        p.error("Attach up to 8 ordinary files with a combined limit of 1 MiB.")
    if not sys.stdin.isatty(): p.error("Enter the mailbox token in a private terminal.")
    bot=Bot(args.port,getpass.getpass("Mailbox token from Connect a local bot: ").strip())
    if args.to:
        req=args.request or secrets.token_hex(12)
        print("Draft request",json.dumps(req),flush=True)
        files=[dict(name=f.name,type=mimetypes.guess_type(str(f))[0] or "application/octet-stream",
                    data=base64.b64encode(f.read_bytes()).decode("ascii")) for f in args.attach]
        uid=bot.propose(args.to,args.subject,args.body or "",req,attachments=files)
        print("Saved for owner review",json.dumps(uid))
    else:
        inbox=bot.inbox()
        print(json.dumps({"mailbox":inbox["boxes"][0]["id"]+"@"+inbox["domain"],
                         "received":[{"from":m["peer"],"subject":m["subject"],"unread":m["unread"]}
                           for m in inbox["letters"] if m["stage"]=="inbox"]},indent=2))
if __name__=="__main__":
    try: main()
    except (ValueError,OSError,http.client.HTTPException) as e:
        raise SystemExit(str(e)) from None
