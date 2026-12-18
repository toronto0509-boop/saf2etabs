# -*- coding: utf-8 -*-
"""Determine whether OAPI object writes and grid-table values use present units."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etabs_converter import config, launcher
from etabs_converter.etabs_client import ETABSClient

if not launcher.ensure_running(wait=60):
    sys.exit("no ETABS")
client = ETABSClient(log=print)
client.attach(retries=20, delay=1.5)
sap = client.sap

client.open_file(str(config.DEFAULT_SHELL))
client.wipe_model()

print("before: present=", config.EUNITS.get(client.present_units()),
      "database=", config.EUNITS.get(client.database_units()))

client.set_present_units(config.WORK_UNITS)
print("after set: present=", config.EUNITS.get(client.present_units()),
      "database=", config.EUNITS.get(client.database_units()))

# 1) object coordinate transfer unit
name = ""
ret = sap.PointObj.AddCartesian(5.0, 2.5, 1.0, name)
name = name or list(sap.PointObj.GetNameList()[1])[-1]
x, y, z, _ = sap.PointObj.GetCoordCartesian(name)
print(f"joint written 5.0/2.5/1.0 -> readback {x:.4f}/{y:.4f}/{z:.4f}")

# 2) grid table field unit strings
dt = sap.DatabaseTables
KEY = "Grid Definitions - Grid Lines"
tv, nf, fkeys, fnames, desc, units, imp, ret = dt.GetAllFieldsInTable(KEY)
print("grid fields:")
for k, u in zip(fkeys, units):
    print(f"  {k:12s} units={u!r}")

# 3) write a line at ordinate 3000.0 in the table, read back table and grid sys
rows = [["G1", "X (Cartesian)", "A", "3000.0", "", "", "", "", "", "End", ""]]
flat = [v for row in rows for v in row]
ret3 = dt.SetTableForEditingArray(KEY, tv, list(fkeys), len(rows), flat)
print("SetTable ret:", ret3)
fe, ne, nw, ni, log, ret4 = dt.ApplyEditedTables(False)
print("Apply ret:", ret4, "fatal:", fe, "errors:", ne, "warn:", nw)

tv2, fields, nr, data, ret2 = dt.GetTableForEditingArray(KEY, "", tv, list(fkeys), 0, [])
print("table readback rows:", nr)
for row in data:
    print("  ", list(zip(fields, row)))

g = sap.GridSys.GetGridSysCartesian("G1")
print("GridSys ordX:", g[10], "ordY:", g[15])
