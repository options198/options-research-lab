"""Syntax-check both browser-side Ameiva applications with Node.js."""
import re,subprocess,tempfile
from pathlib import Path
for name in ("noesis_workspace.html","ameiva_desk_r12.html","ameiva_desk_r29.html"):
    html=(Path(__file__).resolve().parents[1]/name).read_text(encoding="utf-8")
    blocks=re.findall(r"<script>(.*?)</script>",html,re.S)
    if len(blocks)!=1:raise SystemExit("Expected one inline application script: "+name)
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"app.js";path.write_text(blocks[0],encoding="utf-8")
        subprocess.run(["node","--check",str(path)],check=True)
    print(name+": JavaScript syntax OK")
