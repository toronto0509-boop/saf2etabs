# -*- coding: utf-8 -*-
import comtypes.client
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etabs_converter import config

comtypes.client.GetModule(str(config.etabs_tlb()))
obj = comtypes.client.GetActiveObject(config.ETABS_PROGID)
sap = obj.SapModel

print("file:", sap.GetModelFilename())
res = sap.PropMaterial.GetNameList()
count, names = res[0], res[1]
print("material count:", count)
for n in names:
    print("  MAT:", n)

fres = sap.PropFrame.GetNameList()
print("frame sections:", list(fres[1]))
ares = sap.PropArea.GetNameList()
print("area sections:", list(ares[1]))
