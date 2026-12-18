# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etabs_converter import launcher
from etabs_converter.etabs_client import ETABSClient

client = ETABSClient(log=lambda *_a: None)
client.attach(retries=20, delay=1.5)
sap = client.sap
dt = sap.DatabaseTables
KEY = "Grid Definitions - Grid Lines"
tv, nf, fkeys, fnames, desc, units, imp, ret = dt.GetAllFieldsInTable(KEY)
print("fields:", list(fkeys))
tv2, fields, nr, data, ret2 = dt.GetTableForEditingArray(KEY, "", tv, list(fkeys), 0, [])
print("rows:", nr)
# data is flat per record; reshape by field count
width = len(fields)
rows = [data[i*width:(i+1)*width] for i in range(nr)]
for row in rows:
    print(dict(zip(fields, row)))

g = sap.GridSys.GetGridSysCartesian(client.existing_grid_sys())
for i, v in enumerate(g):
    print(f"g[{i}] = {v}")
