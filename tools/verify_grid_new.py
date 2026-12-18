# -*- coding: utf-8 -*-
"""Dump the live grid lines from the attached ETABS model (Name/Type/Ordinate)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etabs_converter.etabs_client import ETABSClient

client = ETABSClient(log=lambda *_a: None)
client.attach(retries=20, delay=1.5)
sap = client.sap
dt = sap.DatabaseTables
KEY = "Grid Definitions - Grid Lines"
tv, nf, fkeys, fnames, desc, units, imp, ret = dt.GetAllFieldsInTable(KEY)
want = ["Name", "LineType", "ID", "Ordinate"]
cols = [list(fkeys).index(w) for w in want]
tv2, fields, nr, data, ret2 = dt.GetTableForEditingArray(KEY, "", tv, list(fkeys), 0, [])
width = len(fields)
print("rows:", nr, "| present units:", client.present_units())
for i in range(nr):
    row = data[i * width:(i + 1) * width]
    print({w: row[c] for w, c in zip(want, cols)})
