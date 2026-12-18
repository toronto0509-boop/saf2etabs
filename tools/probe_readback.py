# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etabs_converter import config, launcher
from etabs_converter.etabs_client import ETABSClient

client = ETABSClient(log=lambda *_a: None)
client.attach(retries=20, delay=1.5)
sap = client.sap
print("present:", config.EUNITS.get(client.present_units()),
      "database:", config.EUNITS.get(client.database_units()))

names = list(sap.PointObj.GetNameList()[1])
xs, ys, zs = [], [], []
for n in names:
    x, y, z, _ = sap.PointObj.GetCoordCartesian(n)
    xs.append(x); ys.append(y); zs.append(z)
print(f"joints={len(names)}")
print(f"X range {min(xs):.4f} .. {max(xs):.4f}")
print(f"Y range {min(ys):.4f} .. {max(ys):.4f}")
print(f"Z range {min(zs):.4f} .. {max(zs):.4f}")

gname = client.existing_grid_sys()
g = sap.GridSys.GetGridSysCartesian(gname)
print("grid system:", gname)
print("  X-lines (const Y) IDs:", list(g[9]), "ordY:", [round(v, 4) for v in g[10]])
print("  Y-lines (const X) IDs:", list(g[14]), "ordX:", [round(v, 4) for v in g[15]])

# sections
for n in list(sap.PropFrame.GetNameList()[1]):
    print("frame prop", n, sap.PropFrame.GetRectangle(n))
for n in list(sap.PropArea.GetNameList()[1]):
    print("area prop", n, sap.PropArea.GetSlab(n))

print("stories:", [(n, round(e, 3)) for n, e in client.stories()])
