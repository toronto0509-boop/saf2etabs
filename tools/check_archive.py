import sys
from PyInstaller.archive.readers import CArchiveReader

exe = sys.argv[1]
r = CArchiveReader(exe)
entries = list(r.toc.keys())
edb = [n for n in entries if n.lower().endswith(".edb") or "blank_shell" in n.lower()]
print("EDB entries:", edb)
for n in entries:
    if "etabs_converter" in n.lower() and "data" in n.lower():
        print("data:", n)
