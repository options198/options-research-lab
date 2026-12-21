"""Find a working existing Astronaut interpreter, test and run without pip."""
import os
from pathlib import Path
import subprocess as sp
import sys

root = Path(__file__).resolve().parent
base = Path(os.environ["LOCALAPPDATA"])/"Ameiva"/"environments"
candidates = sorted(base.glob("py313-*/Scripts/python.exe"), key=lambda p:p.stat().st_mtime, reverse=True)
for py in [*candidates, Path(sys.executable)]:
    try:
        check = sp.run([str(py), "-B", "-c", "import moomoo, astronaut_opend"], cwd=root, timeout=45)
    except (OSError, sp.TimeoutExpired):
        continue
    if not check.returncode:
        print("Reusing", py, flush=True)
        sp.run([str(py), "-B", "-m", "unittest", "test_astronaut_opend"], cwd=root, check=True)
        raise SystemExit(sp.call([str(py), "-B", "-u", "astronaut_opend.py", *sys.argv[1:]], cwd=root))
raise SystemExit("No working existing Astronaut Python with moomoo and New York timezone data. Nothing installed.")
