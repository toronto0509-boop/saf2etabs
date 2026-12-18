# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etabs_converter import launcher
from etabs_converter.etabs_client import ETABSClient

launcher.ensure_running(wait=60)
client = ETABSClient(log=lambda *_a: None)
client.attach(retries=20, delay=1.5)
sap = client.sap
print("file:", client.model_filename())

# joints
names = list(sap.PointObj.GetNameList()[1])
xs, ys, zs = [], [], []
for n in names:
    x, y, z, _ = sap.PointObj.GetCoordCartesian(n)
    xs.append(x); ys.append(y); zs.append(z)
print(f"joints={len(names)}")
print(f"X {min(xs):.3f} .. {max(xs):.3f}")
print(f"Y {min(ys):.3f} .. {max(ys):.3f}")
print(f"Z {min(zs):.3f} .. {max(zs):.3f}")

# grid system origin / type
g = sap.GridSys.GetGridSysCartesian("G1")
print("\nGetGridSysCartesian:")
labels = ["Xo","Yo","RZ","StoryRangeDefault","TopStory","BotStory","BubbleSize",
          "GridColor","NumXLines","IDX","OrdX","VisX","BubX",
          "NumYLines","IDY","OrdY","VisY","BubY",
          "NumGen","IDGen","GenX1","GenY1","GenX2","GenY2","VisGen","BubGen","ret"]
for lab, val in zip(labels, g):
    print(f"  {lab:18} {val}")

# GetGridSys_2 layout
g2 = sap.GridSys.GetGridSys_2("G1")
print("\nGetGridSys_2 tuple len:", len(g2))
for i, v in enumerate(g2):
    print(f"  [{i}] {type(v).__name__}: {v if not isinstance(v,(list,tuple)) else list(v)}")

# origin via GetGridSys
o = sap.GridSys.GetGridSys("G1")
print("\nGetGridSys (X,Y,RZ,ret):", o)

# transformation matrix
m = sap.GridSys.GetTransformationMatrix("G1")
print("\nTransform:", m)
