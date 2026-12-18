# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from etabs_converter.etabs_client import ETABSClient

c = ETABSClient()
c.attach()
paths = [
    r"C:\Users\AG\Documents\ETAB PROJETO\MA.EDB",
    r"C:\Users\AG\Documents\reserch\Building_Test_IFC4.EDB",
    r"C:\Users\AG\Documents\reserch\tst with slab on the beam.EDB",
    r"C:\Users\AG\Documents\reserch\无标题2.EDB",
    r"C:\Users\AG\Documents\reserch\TESTE 3 SAM\无标题.EDB",
]
for p in paths:
    if not Path(p).exists():
        continue
    try:
        c.open_file(p)
        st = c.stories()
        print(f"{len(st):2d} stories  {Path(p).name}  elev={[round(e,2) for _, e in st]}")
    except Exception as e:
        print(f"  err {Path(p).name}: {type(e).__name__} {str(e)[:60]}")
