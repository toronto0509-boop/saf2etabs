# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import comtypes.client
from comtypes import typeinfo
from etabs_converter import config

comtypes.client.GetModule(str(config.etabs_tlb()))
tlib = typeinfo.LoadTypeLibEx(str(config.etabs_tlb()))

VT = {0: "EMPTY", 2: "I2", 3: "I4", 4: "R4", 5: "R8", 7: "DATE",
      8: "BSTR", 11: "BOOL", 12: "VARIANT", 16: "I1", 17: "UI1", 18: "UI2",
      19: "UI4", 22: "I8", 23: "UI8", 24: "HRESULT", 25: "PTR", 26: "SAFEARRAY"}

for i in range(tlib.GetTypeInfoCount()):
    ti = tlib.GetTypeInfo(i)
    ta = ti.GetTypeAttr()
    if not ta or tlib.GetDocumentation(i)[0] != "cStory":
        continue
    for m in range(ta.cFuncs):
        fd = ti.GetFuncDesc(m)
        mn = ti.GetDocumentation(fd.memid)[0]
        if mn not in ("SetStories", "SetStories_2", "GetStories_2"):
            continue
        print("=" * 60)
        print(mn, "params:", fd.cParams, "returns:", VT.get(fd.elemdescFunc.tdesc.vt, fd.elemdescFunc.tdesc.vt))
        for a in range(fd.cParams):
            names = ti.GetNames(fd.memid, 0)
            vt = fd.lprgelemdescParam[a].tdesc.vt
            tag = "ARRAY(" + VT.get(vt & 0xFF, vt) + ")" if vt & 0x2000 else VT.get(vt, vt)
            pname = names[a + 1] if len(names) > a + 1 else f"arg{a}"
            print(f"  arg{a} {pname}: {tag}")
