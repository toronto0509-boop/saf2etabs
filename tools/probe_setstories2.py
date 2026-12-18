# -*- coding: utf-8 -*-
"""Probe: replace the shell's story set with 10 stories @3.0 m via SetStories."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from etabs_converter.etabs_client import ETABSClient

N = 10
H = 3.0
names = [f"F{i:02d}" for i in range(1, N + 1)]
elevs = [round(i * H, 4) for i in range(N + 1)]
heights = [H] * N
master = [True] + [False] * (N - 1)
similar = ["None"] + [names[0]] * (N - 1)
splice = [False] * N
splh = [0.0] * N

c = ETABSClient()
c.attach()
shell = str(Path(__file__).resolve().parent.parent / "etabs_converter" / "data" / "blank_shell.EDB")
c.open_file(shell)
print("before:", c.stories())

ret = c.sap.Story.SetStories(names, elevs, heights, master, similar, splice, splh)
print("SetStories ret =", ret)

st = c.sap.Story.GetStories_2()
print("after names :", list(st[2]))
print("after elevs :", [round(x, 3) for x in st[3]])
print("after hgts  :", [round(x, 3) for x in st[4]])
