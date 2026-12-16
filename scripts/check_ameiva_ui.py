"""Syntax-check the browser-side Ameiva application with Node.js."""
import re,subprocess,tempfile
from pathlib import Path
html=(Path(__file__).resolve().parents[1]/"noesis_workspace.html").read_text(encoding="utf-8")
blocks=re.findall(r"<script>(.*?)</script>",html,re.S)
if len(blocks)!=1:raise SystemExit("Expected exactly one inline application script")
with tempfile.NamedTemporaryFile("w",suffix=".js",encoding="utf-8") as f:
    f.write(blocks[0]);f.flush()
    subprocess.run(["node","--check",f.name],check=True)
print("Ameiva browser application JavaScript syntax: OK")
