# -*- coding: utf-8 -*-
"""One-off relocation sweep: rewrite hard-coded C: study paths to D:\\RESERCH
and make converter\\tools sys.path bootstraps relative to the script location."""
import re
import pathlib

root = pathlib.Path(r"D:\RESERCH")
skip = {".venv311", "pyi-build", "__pycache__"}
old_prefix = r"D:\RESERCH"

updated = []
for f in root.rglob("*.py"):
    if any(part in skip for part in f.parts):
        continue
    text = f.read_text(encoding="utf-8")
    orig = text
    text = re.sub(
        r'sys\.path\.insert\(0, r?"[^"]*\\converter"\)',
        'sys.path.insert(0, str(Path(__file__).resolve().parents[1]))',
        text,
    )
    if "Path(__file__)" in text and "from pathlib import Path" not in text:
        text = re.sub(r"(import sys\n)", r"\1from pathlib import Path\n", text, count=1)
    text = text.replace(old_prefix, "D:\\RESERCH")
    if text != orig:
        f.write_text(text, encoding="utf-8")
        updated.append(str(f.relative_to(root)))

print(f"updated {len(updated)} files:")
for u in updated:
    print(" ", u)
