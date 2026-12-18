# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import comtypes.client
from etabs_converter import config

comtypes.client.GetModule(str(config.etabs_tlb()))
# Attach only to enumerate; if ETABS is closed, the TLB typelib still loads.
import comtypes.automation
try:
    obj = comtypes.client.GetActiveObject(config.ETABS_PROGID)
    sap = obj.SapModel
    story = sap.Story
    print("Story methods:", [m for m in dir(story) if not m.startswith("_")])
except Exception as e:
    print("attach failed:", type(e).__name__, str(e)[:100])
