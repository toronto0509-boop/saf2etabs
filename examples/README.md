# Example — sample SAF workbook

`sample_saf.xlsx` is the Archicad 29 SAF export used to validate this converter
(2-storey reinforced-concrete frame: 8 columns 250×250, 8 beams 250×500,
2 walls 200 mm, 1 slab 240 mm, material `C12/15`).

Try it without touching any existing model:

```powershell
.venv\Scripts\saf2etabs.exe dry-run examples\sample_saf.xlsx
```

Expected plan (abridged):

```
joints=14 frames=16 areas=3 sections=4 sections
node merges=2, single-use ends=4
material C12/15 -> 'C12-15' (NO-DESIGN, SAF grade kept), E=27100000 kN/m², nu=0.2
stories: base 0.000 m, 2 storey level(s) at [2.88, 5.75] m
joints created: 14 / frames created: 16 / areas created: 3
base restraints applied to 4 joints at Z=0.000 m
```

Then convert for real (needs ETABS installed):

```powershell
.venv\Scripts\saf2etabs.exe build examples\sample_saf.xlsx -o examples\sample_model.EDB --reload-test
.venv\Scripts\saf2etabs.exe verify examples\sample_saf.xlsx
```

Expected result:

| Metric | Value |
|---|---|
| joints | 14 (16 SAF nodes, 2 sub-millimetre duplicates merged) |
| frame members | 16 (8 columns + 8 beams) |
| area members | 3 (2 walls + 1 slab) |
| max coordinate deviation | 0.0000 mm |
| preservation P_e | 1.00 across all types |
| supports | 4 base joints, UX/UY/UZ fixed |

Note the two properties that make this sample interesting: the SAF grade is
`C12/15` (Eurocode-style, not a GB grade), so the material is deliberately
created as *No-design* with the SAF elasticity rather than letting ETABS
substitute a C30 template; and the beam levels sit at 2.880 m / 5.750 m rather
than at round storey heights.
