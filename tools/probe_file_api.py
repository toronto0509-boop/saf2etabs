# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from etabs_converter.etabs_client import ETABSClient

c = ETABSClient()
c.attach()
print("File methods:", [m for m in dir(c.sap.File) if not m.startswith("_")])
print("Story count now:", c.stories())
