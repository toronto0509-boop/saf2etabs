# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from etabs_converter.etabs_client import ETABSClient

root = Path(r"C:\Program Files\Computers and Structures\ETABS 22\Verification")
c = ETABSClient()
c.attach()

edbs = list((root / "Design Examples" / "Concrete Frame").glob("*.edb"))
edbs += list((root / "Analysis Examples").glob("*.edb"))

for p in sorted(edbs):
    try:
        c.open_file(str(p))
        st = c.stories()
        print(f"{len(st):2d} stories  {p.name}  elev={[round(e,1) for _, e in st]}")
    except Exception as e:
        print(f"  err {p.name}: {type(e).__name__} {str(e)[:60]}")
