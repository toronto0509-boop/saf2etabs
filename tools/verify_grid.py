# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etabs_converter import launcher
from etabs_converter.etabs_client import ETABSClient

launcher.ensure_running(wait=60)
client = ETABSClient(log=lambda *_a: None)
client.attach(retries=20, delay=1.5)
sap = client.sap
print("file:", client.model_filename())
g = sap.GridSys.GetGridSysCartesian("G1")
print("X-lines (parallel X, constant Y):", list(zip(g[9], g[10])))
print("Y-lines (parallel Y, constant X):", list(zip(g[14], g[15])))
print("joints", len(client.point_names()), "frames", len(client.frame_names()),
      "areas", len(client.area_names()), "stories", len(client.stories()))
