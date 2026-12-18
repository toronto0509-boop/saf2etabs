# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etabs_converter import launcher, config
from etabs_converter.etabs_client import ETABSClient

launcher.ensure_running(wait=60)
client = ETABSClient(log=lambda *_a: None)
client.attach(retries=20, delay=1.5)
sap = client.sap
print("present units:", config.EUNITS.get(client.present_units(), client.present_units()))
print("database units:", config.EUNITS.get(sap.GetDatabaseUnits(), sap.GetDatabaseUnits()))

# frame sections
names = list(sap.PropFrame.GetNameList()[1])
print("frame props:", names)
for n in names:
    res = sap.PropFrame.GetRectangle(n)
    print(" ", n, res)

# slab sections
anames = list(sap.PropArea.GetNameList()[1])
print("area props:", anames)
for n in anames:
    res = sap.PropArea.GetSlab(n)
    print(" ", n, res)

# one joint
jn = list(sap.PointObj.GetNameList()[1])[:3]
for n in jn:
    print("joint", n, sap.PointObj.GetCoordCartesian(n))

# stories
print("stories:", client.stories())
