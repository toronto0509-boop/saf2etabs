# -*- coding: utf-8 -*-
import comtypes.client
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etabs_converter import config

comtypes.client.GetModule(str(config.etabs_tlb()))
obj = comtypes.client.GetActiveObject(config.ETABS_PROGID)
sap = obj.SapModel

print("current file:", sap.GetModelFilename())
file_methods = [m for m in dir(sap.File) if "Save" in m]
print("save methods:", file_methods)

target = Path(r"D:\RESERCH\NEW USER TEST\Q BULDING_test.EDB")
print("target exists:", target.exists())

r1 = sap.File.Save(str(target))
print("Save(absolute) ret:", r1)
print("filename now:", sap.GetModelFilename())
