# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etabs_converter import config, launcher
from etabs_converter.etabs_client import ETABSClient

edb = Path(r"D:\RESERCH\MAIN RC BUILDING\RCB_ModelC.EDB")

if not launcher.ensure_running(wait=60):
    print("ETABS not running"); sys.exit(1)
client = ETABSClient(log=lambda *_a: None)
client.attach(retries=20, delay=1.5)
sap = client.sap
sap.File.OpenFile(str(edb))

dt = sap.DatabaseTables
res = dt.GetAllTables()
keys, names, import_type, is_empty = res[1], res[2], res[3], res[4]
for k, v, it, empty in zip(keys, names, import_type, is_empty):
    if "grid" in (str(k) + str(v)).lower():
        print(f"TABLE key='{k}' importType={it} empty={empty}")

for key in ["Grid Definitions - General", "Grid Definitions - Grid Lines"]:
    print("\n=====", key, "=====")
    tv, nf, fkeys, fnames, desc, units, imp, ret = dt.GetAllFieldsInTable(key)
    print("fields ret", ret)
    for fk, fn, d, u, im in zip(fkeys, fnames, desc, units, imp):
        print(f"  {fk!r:28} name={fn!r} imp={im} units={u}")
    # current rows
    tv2, fields, nr, data, ret2 = dt.GetTableForEditingArray(key, "", tv, list(fkeys), 0, [])
    print("rows:", nr, "ret:", ret2)
    for row in data[:10]:
        print("  ", row)
