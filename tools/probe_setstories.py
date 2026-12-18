# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from etabs_converter.etabs_client import ETABSClient
from etabs_converter import config

c = ETABSClient()
c.attach()
c.open_file(str(config.DEFAULT_SHELL))
print("before:", c.stories())

n = 10
names = [f"F{i}" for i in range(1, n + 1)]
elevs = [3.0 * i for i in range(1, n + 1)]
heights = [3.0] * n
master = [False] * n
similar = [""] * n
splice = [0.0] * n
splice_top = [0.0] * n

# Variant 1: SetStories, six arrays, no explicit count
try:
    ret = c.sap.Story.SetStories(names, elevs, heights, master, similar, splice)
    print("SetStories(6 arrays) ret:", ret)
    print("after:", c.stories())
except Exception as e:
    print("SetStories(6 arrays) exception:", type(e).__name__, e)

# reopen fresh before _2
c.open_file(str(config.DEFAULT_SHELL))
try:
    ret2 = c.sap.Story.SetStories_2(0.001, n, names, elevs, heights, master,
                                    similar, splice, splice_top)
    print("SetStories_2 ret:", ret2)
    print("after:", c.stories())
except Exception as e:
    print("SetStories_2 exception:", type(e).__name__, e)
