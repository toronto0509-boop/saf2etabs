# saf2etabs — Archicad SAF → ETABS 22 converter

Converts an Archicad 29 **SAF (`.xlsx`)** analytical model into a native **ETABS 22 `.EDB`** model through the CSI OAPI: joints, frame members, wall/slab area members, rectangle and area properties, materials and base supports — all reconstructed at exact source coordinates.

Unlike a direct IFC import, this route keeps **walls and slabs** (the IFC Design Transfer View import drops both) and puts beams on the same joints as the columns, so connectivity comes out clean.

```
SAF.xlsx  →  saf2etabs  →  Model.EDB  (opens in ETABS like any other model)
```

## 0. Folder layout

Everything the converter needs lives in this one folder — copy it anywhere.

```
converter/
├── README.md                     this guide
├── LICENSE                       MIT
├── pyproject.toml                package metadata + the `saf2etabs` command
├── app_entry.py                  PyInstaller launcher (frozen .exe entry)
├── .gitignore
├── etabs_converter/              the package
│   ├── main.py                   CLI: doctor / inspect / dry-run / build / verify
│   ├── gui.py                    one-window Tk app (the .exe entry point)
│   ├── pipeline.py                shared load/build/verify path (CLI + GUI)
│   ├── config.py                 ETABS discovery, units, tolerances
│   ├── etabs_client.py           comtypes OAPI read + write helpers
│   ├── launcher.py, reload_probe.py   launch ETABS, prove a file reloads
│   ├── saf_reader.py             SAF .xlsx reader
│   ├── connectivity.py, section_mapper.py, material_mapper.py
│   ├── model_builder.py          ordered model creation
│   ├── validator.py              read-back comparison (P_e, deviations, supports)
│   ├── README.md                 developer notes + ETABS API quirks table
│   └── data/blank_shell.EDB      bundled file-born base model (36 KB)
├── tests/                        offline tests, no ETABS needed
├── examples/
│   ├── sample_saf.xlsx           the validation workbook
│   └── README.md                 expected output for the sample
└── packaging/build_exe.ps1       one-file .exe build for non-Python users
```

---

## 1. Requirements

| Requirement | Detail |
|---|---|
| OS | Windows 10/11 (the CSI API is COM-based) |
| ETABS | ETABS 19–22, licensed and installed. The converter **launches ETABS itself** if it isn't running. |
| Python | 3.10+ (only if you install from source; the `.exe` build needs nothing) |

The converter never modifies your SAF workbook and never deletes existing `.EDB` files unless `--force` is given.

## 2. Install

### For a new user: the one-click app (no Python, no commands)

Build the standalone app once on a machine with Python:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_exe.ps1
# -> dist\SAF2ETABSConverter.exe
```

Copy `SAF2ETABSConverter.exe` to any colleague's machine. They only need
**Windows and a licensed ETABS install** — the Python runtime, `comtypes` and
the shell model are bundled inside the exe.

What the user does:

1. Double-click `SAF2ETABSConverter.exe`.
2. **Browse…** to their SAF `.xlsx` wherever it lives — the workbook is not
   moved or copied.
3. (Optional) **Check SAF (preview)** to see joints/frames/areas and any
   missing-data warnings before converting.
4. **Convert to ETABS.** The app reads the SAF, starts ETABS if needed,
   builds the model, saves `<SAF name>_ModelC.EDB` in the same folder as the
   workbook, and reopens the file in a fresh ETABS process to prove it loads.

The output path can be changed with **Save as…**; the app never overwrites a
file without asking.

### From source (engineers iterating)

```powershell
cd converter
python -m venv .venv
.venv\Scripts\python -m pip install -e .
```

`.venv\Scripts\saf2etabs.exe` is now the CLI; `saf2etabs-gui` opens the same
windowed app from source. The `.venv311` folder in this project is the
Python 3.11 build venv used to produce the exe (the sandbox Python lacks a
working Tcl/Tk; any system Python 3.11–3.13 with tkinter works for the build).

## 3. Quick start

```powershell
saf2etabs doctor                                   # 1. is this machine ready?
saf2etabs build SAF.xlsx -o Model_C.EDB --reload-test   # 2. convert + prove it loads
saf2etabs verify SAF.xlsx                          # 3. read the result back and compare
```

That's the whole workflow. `build` prints every decision it makes (material created, section mapped, story height set, restraint applied) so the run can be pasted into a report or a methods chapter.

### All commands

| Command | What it does |
|---|---|
| `doctor` | Checks Python deps, ETABS install, API type library, shell model, running instance. Run this first on any new machine. |
| `inspect` | Inventory of whatever model is currently open in ETABS. |
| `dry-run SAF.xlsx` | Parses the SAF and prints the build plan. **Touches nothing** — safe to run before a build. |
| `build SAF.xlsx -o out.EDB` | Builds the model and saves the `.EDB`. Options: `--shell` (base model), `--force` (overwrite), `--reload-test` (verify), `--no-launch`. |
| `verify SAF.xlsx` | Reads the open model back and compares joints, preservation, properties and supports against the SAF. Exit code 0 = pass. |

### Exit codes

`0` success · `2` input/shell missing · `3` output exists without `--force` · `5` the saved file could not be reopened.

## 4. What gets transferred

| SAF sheet | Becomes in ETABS |
|---|---|
| `StructuralPointConnection` | joints (exact X/Y/Z), sub-5 mm duplicates merged |
| `StructuralCurveMember` (Column/Beam) | frame objects with the mapped rectangle property |
| `StructuralCrossSection` | `CS*` rectangle properties, `t3` = depth, `t2` = width |
| `StructuralSurfaceMember` (Wall/Panel) | area objects — walls and slabs, with their own area properties |
| `StructuralMaterial` | one ETABS material per SAF material, E and ν from the SAF |
| — | base supports: UX/UY/UZ fixed, rotations free at the lowest level |
| — | reference grid: Cartesian axes anchored to column intersections (X ordinates → constant-X vertical lines A, B, …; Y ordinates → constant-Y horizontal lines 1, 2, …); wall/slab/beam edge nodes do not spawn extra axes, and a column-less model falls back to all joints |

**Grid note.** The Archicad SAF export carries no grid/axis sheet, so original axis names and spacing are not available to the converter. The grid you see in ETABS is a **reference grid derived from the column coordinates**, not the Archicad grid. Axes are clustered with a 50 mm tolerance to absorb section eccentricity; off-axis stair/wall/slab nodes are ignored as grid anchors. If an unusual member line still needs an axis, add it in ETABS under *Define → Grid Systems*.

**Not transferred, by design:** loads, load patterns, combinations, end releases and openings. The SAF export carries no load magnitudes, no restraint data and no release columns, so those must be defined in ETABS per the applicable code. The tool deliberately does not invent them — it reports what is missing instead.

### Materials and concrete grade

The converter keeps the **SAF elasticity** (E from the material sheet). If the SAF grade is a GB grade (`C30`, `C35`…) it is created as a China/GB design material. If it is a Eurocode-style label such as `C12/15`, the material is created as **No-design** with the SAF E, because asking ETABS for a GB material makes it silently substitute a template (e.g. C30 → 30 GPa), which would falsify the model's stiffness. Always check `Model_C_validation_report.md`-style output for the material decision line.

## 5. The shell model — read this if you build a different building

ETABS 22 has a defect that matters here: a model created from scratch through the API (`InitializeNewModel` / `File.NewBlank`) **saves to an `.EDB` that cannot be reopened** — the window goes blank and the software stops responding, even though the API read-back looks perfect. Nothing about the geometry is wrong; the file simply isn't a valid archive.

So every build starts inside a **shell**: an ordinary `.EDB` that ETABS itself once saved, whose objects have been wiped. A shipped shell (`etabs_converter/data/blank_shell.EDB`, N-mm units) is used by default.

Limits and workarounds:

- The shell only needs to be a valid, ETABS-saved archive. The converter rebuilds the whole story set from the SAF through `cStory.SetStories`, so the shell's own storey count and heights are overwritten — a 2-storey bundled shell works for a 10-storey (or any) building.
- The shell's saved database unit is inherited unchanged (N-mm in the bundled one). The OAPI, however, exchanges coordinates, sections and table values in the **present units**; `build` calls `SetPresentUnits(kN-m)` right after opening the shell, so the metre-based model lands correctly and ETABS converts to its stored database unit internally.
- If you ever want your own base model, pass `--shell my_shell.EDB`; it must be an `.EDB` ETABS itself has saved (never an API-born blank).

## 6. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| ETABS blank, then "not responding" when opening the result | Model was built without a shell (old builds) | rebuild with `--shell`; keep `--reload-test` on |
| `cannot attach to ETABS` | No ETABS instance, or a stale instance from a crash | close ETABS (`taskkill /IM ETABS.exe /F`) and rerun |
| `802`/`CO_E_SERVER_EXEC_FAILURE` | COM launched instead of attached | let the tool launch ETABS (`doctor` shows whether it's running) |
| Material shows `MAT-1` / `4000Psi-1` | ETABS names materials from the grade field | expected; the converter renames to the SAF name afterwards |
| `--reload-test` fails | The saved archive is unloadable | you are on a non-file-born shell — pass `--shell` a model ETABS saved itself |
| `ChangeName(MAT->…) returned 1` | The base model already holds a material of that name (e.g. an earlier build reused as base) | handled automatically: leftover properties are reset after wiping and an existing matching material is reused; normally leave **Base model** empty |
| `File.Save returned 1` | Output given as a spaced relative path | resolved internally to an absolute path; if it still fails, check the folder is writable and not open in another program |
| A ghost near-zero storey appears | Two levels differ by less than the 5 mm merge tolerance | elevations are snapped to the nearest level before story heights are set |
| Building and grid sit ~1000× apart in the plan view | API transfer unit still matched the shell's N-mm present units while metre coordinates/grid were written | fixed in the converter: present units are switched to kN-m before any object is added; rebuild the model |
| `Failed to extract libcrypto-3.dll: decompression resulted in return code -1` | onefile unpacking chokes on the OpenSSL DLLs Python bundles for `ssl`/`_hashlib`, which this app never uses | the build excludes `_ssl`, `ssl`, `_hashlib`, `cryptography` and `numpy`; if it still fails on a locked-down PC, switch to the onedir package (folder, no temp extraction) |
| A second blank converter window appears after the build | the frozen exe's reload probe was spawned through `sys.executable`, which relaunches the GUI instead of the probe | fixed: in the onefile bundle the probe runs in a background thread with a timeout; source/dev builds still use a child process |
| Grid axes do not match the Archicad drawing | the SAF has no grid sheet; axes are anchored to column coordinates, and the OAPI can only write them through the database table | expected for now; adjust lines in *Define → Grid Systems* |

The app refuses to use the output file itself as the base model (**Base model** and **Output model** must differ).

## 7. Development

```powershell
python -m pytest tests -q          # offline: parsing, merging, matching (no ETABS)
python -m compileall etabs_converter
```

Layout and the full table of ETABS API quirks live in `etabs_converter/README.md`. The offline test suite covers the SAF reader, node merging, section de-duplication and joint matching; the ETABS-facing half is covered by `build --reload-test` plus `verify`.

## 8. Status and limits

- Verified on ETABS 22.1.0 with an Archicad 29.0.2 SAF export (14 joints / 16 frames / 3 areas, 0.0000 mm coordinate deviation).
- Rectangle sections are supported; steel profiles and non-rectangular SAF shapes are read but fall back to a rectangle placeholder, and are flagged in the run log.
- Analysis setup (patterns, cases, combinations, design preferences) is intentionally left to the engineer.
- Not tested against ETABS 19/20/21 or against SAF from other authoring tools; `doctor` will tell you if the API type library is present.

Portions of the API behaviour recorded here were established empirically against ETABS 22.1.0; treat version-specific notes as empirical, not documented, behaviour.
