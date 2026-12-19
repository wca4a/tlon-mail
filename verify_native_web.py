"""Host only a local compiled test screen alongside the two-ship lab."""
import argparse
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import os
from pathlib import Path
import subprocess
import tempfile
import threading
from server import running,HERE
class Static(SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        if self.path not in ("/","/integration.js"): return self.send_error(404)
        super().do_GET()
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--build",type=Path,default=Path(os.getenv("LAB_BUILD",HERE/"runtime")))
    ap.add_argument("--client",type=Path,required=True)
    ap.add_argument("--scratch",type=Path)
    args=ap.parse_args()
    os.umask(0o077)
    handler=lambda *a: Static(*a,directory=str(args.client.resolve()))
    with ThreadingHTTPServer(("127.0.0.1",0),handler) as client:
        thread=threading.Thread(target=client.serve_forever,daemon=True)
        thread.start()
        try:
            origin=f"http://127.0.0.1:{client.server_port}"
            with tempfile.TemporaryDirectory(dir=args.scratch,prefix="rn-") as root:
                with running(Path(root),args.build,origin=origin) as server:
                    subprocess.run(["node",str(HERE/"tests/native-web.cjs")],
                                   env=dict(os.environ,CLIENT_ORIGIN=origin,TEST_OWNER=server.url),check=True)
        finally:
            client.shutdown()
            thread.join()
if __name__=="__main__": main()
