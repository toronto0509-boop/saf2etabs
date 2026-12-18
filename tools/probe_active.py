# -*- coding: utf-8 -*-
import comtypes.client

for progid in ["Archicad.2.29", "Archicad.pln.29", "Archicad.win.29",
               "GRAPHISOFT.ShellExtension.3"]:
    try:
        obj = comtypes.client.GetActiveObject(progid)
        print("ATTACHED:", progid, type(obj))
        print("  methods:", [m for m in dir(obj) if not m.startswith("_")][:20])
    except Exception as e:
        print("no active object:", progid, "->", type(e).__name__, str(e)[:80])
