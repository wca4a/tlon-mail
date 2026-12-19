"""Exercise the actual UI and both test planets from a fresh state."""
from pathlib import Path
import os
import tempfile
import subprocess
import argparse
from server import running,HERE
p=argparse.ArgumentParser()
p.add_argument("--build",type=Path,default=Path(os.getenv("LAB_BUILD",HERE/"runtime")))
p.add_argument("--scratch",type=Path)
args=p.parse_args()
os.umask(0o077)
with tempfile.TemporaryDirectory(dir=args.scratch,prefix="ui-") as root:
    with running(Path(root),args.build) as server:
        subprocess.run(["node",str(HERE/"tests/client.cjs")],env=dict(os.environ,TEST_OWNER=server.url),check=True)
