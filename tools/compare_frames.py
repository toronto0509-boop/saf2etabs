# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etabs_converter import pipeline, launcher
from etabs_converter.etabs_client import ETABSClient

edb = Path(r"D:\RESERCH\MAIN RC BUILDING\RCB_ModelC.EDB")
m, _ = pipeline.load_saf(Path(r"D:\RESERCH\MAIN RC BUILDING\RCB.xlsx"))

launcher.ensure_running(wait=60)
client = ETABSClient(log=lambda *_a: None)
client.attach(retries=20, delay=1.5)
sap = client.sap
sap.File.OpenFile(str(edb))

fname = list(sap.FrameObj.GetNameList()[1])
print("live frames:", len(fname))
live = {}
for n in fname:
    res = sap.FrameObj.GetPoints(n)
    ni, nj = res[0], res[1]
    xi, yi, zi, _ = sap.PointObj.GetCoordCartesian(ni)
    xj, yj, zj, _ = sap.PointObj.GetCoordCartesian(nj)
    key = tuple(sorted([(round(xi,4),round(yi,4),round(zi,4)),(round(xj,4),round(yj,4),round(zj,4))]))
    live.setdefault(key, []).append(n)

jmap = {j.id: j for j in m.joints}
def saf_key(f):
    a, b = jmap[f.start], jmap[f.end]
    return tuple(sorted([(round(a.x,4),round(a.y,4),round(a.z,4)),
                         (round(b.x,4),round(b.y,4),round(b.z,4))]))

saf_keys = [saf_key(f) for f in m.frames]
missing = [f.id for f, k in zip(m.frames, saf_keys) if k not in live]
print("SAF frames:", len(saf_keys), "missing live:", len(missing))
for f in m.frames:
    if f.id in missing:
        a, b = jmap[f.start], jmap[f.end]
        print(f"  {f.id} sec={f.section_id} ({a.x:.2f},{a.y:.2f},{a.z:.2f})->({b.x:.2f},{b.y:.2f},{b.z:.2f})")
# duplicates inside live
dups = {k: v for k, v in live.items() if len(v) > 1}
print("live duplicate pairs:", len(dups))
