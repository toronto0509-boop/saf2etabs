# -*- coding: utf-8 -*-
import shutil
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etabs_converter import config, launcher, pipeline
from etabs_converter.etabs_client import ETABSClient

src = Path(r"D:\RESERCH\MAIN RC BUILDING\RCB_ModelC.EDB")
scratch = Path(r"D:\RESERCH\MAIN RC BUILDING\RCB_scratch.EDB")
shutil.copy(src, scratch)

m, _ = pipeline.load_saf(Path(r"D:\RESERCH\MAIN RC BUILDING\RCB.xlsx"))
tol = config.NODE_MERGE_TOL_MM / 1000
def cluster(vals):
    vals = sorted(round(v, 4) for v in vals)
    out = []
    for v in vals:
        if not out or v - out[-1] > tol:
            out.append(v)
    return out
xs = cluster([j.x for j in m.joints])
ys = cluster([j.y for j in m.joints])
letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

if not launcher.ensure_running(wait=60):
    sys.exit("no ETABS")
client = ETABSClient(log=print)
client.attach(retries=20, delay=1.5)
sap = client.sap
sap.File.OpenFile(str(scratch))
dt = sap.DatabaseTables

KEY = "Grid Definitions - Grid Lines"
tv, nf, fkeys, fnames, _, _, _, ret = dt.GetAllFieldsInTable(KEY)
print("fields:", list(fkeys))

tv2, fields, nr, data, ret2 = dt.GetTableForEditingArray(KEY, "", tv, list(fkeys), 0, [])
print("existing rows:", nr, "ret", ret2)
for row in data:
    print(list(zip(fields, row)))

# Build replacement rows
rows = []
for i, y in enumerate(ys):
    rows.append(["G1", "X (Cartesian)", letters[i], f"{y*1000:.3f}", "", "", "", "", "", "End", ""])
for i, x in enumerate(xs, start=1):
    rows.append(["G1", "Y (Cartesian)", str(i), f"{x*1000:.3f}", "", "", "", "", "", "End", ""])

flat = [v for row in rows for v in row]
ret3 = dt.SetTableForEditingArray(KEY, tv2, list(fields), len(rows), flat)
print("SetTable ret:", ret3)

fe, ne, nw, ni, log, ret4 = dt.ApplyEditedTables(False)
print("Apply ret:", ret4, "fatal:", fe, "errors:", ne, "warn:", nw)
print("log:", log[:500])

# read back
g = sap.GridSys.GetGridSysCartesian("G1")
print("readback NumXLines:", g[8], "IDsX:", g[9], "ordX:", g[10])
print("readback NumYLines:", g[13], "IDsY:", g[14], "ordY:", g[15])

sap.File.Save(str(scratch))
print("saved", scratch)
