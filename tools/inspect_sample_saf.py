# -*- coding: utf-8 -*-
import openpyxl
from pathlib import Path

p = Path(r"D:\RESERCH\converter\examples\sample_saf.xlsx")
wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
for ws in wb.worksheets:
    print("=" * 70)
    print("SHEET:", ws.title, "dims:", ws.max_row, "x", ws.max_column)
    rows = list(ws.iter_rows(values_only=True))
    for i, r in enumerate(rows[:4]):
        print(f"  row{i}:", list(r))
wb.close()
