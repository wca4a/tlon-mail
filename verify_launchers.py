"""Check the Mac launchers and switching service modes on the same data.
Run in the locally installed kit or pass LAB_BUILD to point to a custom build.
This test never opens the browser and uses a disposable state directory.
"""
import contextlib
import http.client
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
from urllib.parse import urlsplit

HERE=Path(__file__).resolve().parent

@contextlib.contextmanager
def launch(kit,standalone,root):
    env=dict(os.environ, MAIL_STATE=str(root), MAIL_BROWSER="0")
    name="Start-Self-Hosted.command" if standalone else "Start-Mail.command"
    with subprocess.Popen([str(kit/name)],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                          text=True,env=env) as child:
        try:
            for line in child.stdout:
                if line.startswith("http://127.0.0.1:"):
                    link=urlsplit(line.strip())
                    break
            else: raise RuntimeError("No local owner session.")
            def owner(op,**kw):
                c=http.client.HTTPConnection("127.0.0.1",link.port,timeout=15)
                try:
                    c.request("POST","/api",json.dumps(dict(op=op,**kw)),
                            {"Content-Type":"application/json","Authorization":"Bearer "+link.fragment})
                    res=c.getresponse()
                    data=json.load(res)
                    assert res.status==200,res.status
                    return data
                finally:
                    c.close()
            yield owner
        finally:
            if child.poll() is None: child.send_signal(signal.SIGINT)
            assert child.wait(timeout=90)==0
            assert "Mail stopped." in child.stdout.read()

def main():
    if not __debug__: raise RuntimeError("Run with assertions enabled")
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="mail-") as temp:
        work=Path(temp)
        root=work/"data"
        with launch(HERE,False,root) as owner:
            first=owner("snapshot")
            assert len(first["letters"])==9 and first["plan"]["available"]==10
            msg=next(x for x in first["letters"] if x["stage"]=="review")
            owner("flag",uid=first["letters"][0]["uid"],box=first["letters"][0]["box"],flag="archive")
            baseline=owner("export")["archive"]
        print("PASS packaged starter, seed mail, owner session and Ctrl-C shutdown")
        # This copy of the application physically omits the hosting package.
        bare=work/"bare"
        bare.mkdir()
        for f in ["Start-Mail.command","Start-Self-Hosted.command","server.py","office.py","examples.json"]:
            shutil.copy2(HERE/f,bare/f)
        for d in ["protocol","web"]: shutil.copytree(HERE/d,bare/d)
        if "LAB_BUILD" not in os.environ: (bare/"runtime").symlink_to(HERE/"runtime",target_is_directory=True)
        before=(root/"network/postage.sqlite3").read_bytes()
        with launch(bare,True,root) as free:
            assert free("export")["archive"]==baseline
            assert free("snapshot")["plan"] is None
            result=free("send",uid=msg["uid"],version=msg["version"],box=msg["box"],
                       to=msg["peer"],subject=msg["subject"],parent=msg["parent"],body=msg["body"],
                       price=0,confirm="send-once")
            assert result["stage"]=="accepted"
            assert len(free("snapshot",scope="garden")["letters"])==1
        assert (root/"network/postage.sqlite3").read_bytes()==before
        print("PASS same data, physical removal of hosting code, free direct send and unchanged ledger")
        with launch(HERE,False,root) as owner:
            resumed=owner("snapshot")
            assert resumed["plan"]["available"]==10 and resumed["plan"]["today"]==0
            assert sum(x["stage"]=="accepted" for x in resumed["letters"])==1
            assert len(owner("snapshot",scope="garden")["letters"])==1
        print("PASS hosted relaunch, preserved correspondence and no extra delivery or charge")
if __name__=="__main__": main()
