# etabs_converter — SAF/IFC → ETABS 22 converter package

Python package behind the `saf2etabs` console script. User-facing guide: `../README.md`.
Study documents: `../Diagnostic_Mini_Report_Archicad29_ETABS22.md`,
`../converter_requirements.md`, `../Model_B_etabs_inventory.json`.

Install (editable, from the folder that holds `pyproject.toml`):

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\saf2etabs.exe doctor
```

## Status

- **Read path proven:** comtypes early binding attaches to the running ETABS
  instance and reads joints, frames, areas, sections, materials, stories.
- **SAF reader working:** `SAF.xlsx` parses to 16 nodes, 8 columns, 8 beams,
  3 surfaces, 2 sections, 1 material; see `SAF_dump.json`.
- **Write path proven, packaged and reload-verified:** `saf2etabs build` creates
  a complete model (14 joints, 16 frames, 3 areas, 4 restraints, 2 stories,
  0.0000 mm coordinate deviation) and `--reload-test` reopens the saved `.EDB`
  in a fresh ETABS process; see `../Model_C_validation_report.md`.
- **Offline tests:** `tests/test_pipeline.py` (7 tests, no ETABS needed).

## Package layout

| Module | Role |
|---|---|
| `config.py` | ETABS discovery (`find_etabs_exe`, `etabs_tlb`), units, tolerances, GB table — no machine-specific paths |
| `model.py` | normalized dataclasses: Joint, FrameMember, AreaMember, Section, Material, Story |
| `etabs_client.py` | comtypes OAPI attach, read + write helpers, `open_file` / `wipe_model` / `prune_props` for the shell route |
| `launcher.py` | start ETABS if needed, kill it, and the reload probe (child process in dev, daemon thread in the onefile bundle) |
| `reload_probe.py` | opens one `.EDB` so a hang can be timed out |
| `geometry.py` | mm→m, origin removal, member classification |
| `connectivity.py` | coincident-node merge, disconnected-end and gap report |
| `material_mapper.py` | GB concrete grade → material; no-design fallback |
| `section_mapper.py` | equal-section de-duplication, beam orientation check |
| `saf_reader.py` | SAF `.xlsx` reader (real Archicad schema) |
| `model_builder.py` | ordered creation: materials → sections → stories → joints → frames/areas |
| `validator.py` | joint matching, preservation P_e, property/support checks (`saf2etabs verify`) |
| `main.py` | CLI: `doctor`, `inspect`, `dry-run`, `build`, `verify` |
| `data/blank_shell.EDB` | bundled file-born shell (2 storeys, N-mm, no objects) |

## ETABS 22 API quirks found while building this (all verified)

| Quirk | Consequence |
|---|---|
| `File.NewBlank()` raises `-2147023170` and kills the instance | never call it |
| `InitializeNewModel(units)` works, but the model it creates cannot be saved into a reopenable `.EDB` | always build inside a file-born shell |
| `Story.SetStories_2` always returns 1 (rejected) | shape stories with per-story `SetHeight`, ordered by elevation via `GetStories_2` (never `GetNameList`, which is reverse-elevation) |
| `PropMaterial.AddMaterial` first argument is an out-param; ETABS names from the Grade field | `ChangeName` afterwards |
| `PropMaterial.Delete` / `PropArea.Delete` return 1 for code-default props (`Deck1`, `4000Psi`) | leave them, report them as inert |
| Frozen onefile: `sys.executable` is the bundled GUI exe; a child `python -m <probe>` relaunches the converter window | under `sys.frozen` the reload probe runs in a joined daemon thread; child process stays for source/dev runs |
| The OAPI `GridSys` interface has no axis-line setter (only origin/rotation) | write lines through the editable database table `Grid Definitions - Grid Lines`; `X (Cartesian)` = constant-X vertical line (X ordinate, lettered A…), `Y (Cartesian)` = constant-Y horizontal line (Y ordinate, numbered 1…); then `ApplyEditedTables` |
| The OAPI exchanges object data and table values in the **present units**, not the stored database unit | after opening the shell, `SetPresentUnits(kN-m)` once; the builder then writes metres, kN/m², m-thickness throughout. The shell's saved database unit is left untouched |

## Known defects this design addresses (from Model-B)

- D-1/D-2: walls and slab must be instantiated as area objects; the direct
  importer drops generic `IfcWall` and non-curve slab profiles.
- D-7/D-8: joints are merged by tolerance; residual beam-column elevation
  gaps and plan offsets are logged, not forced.
- D-5/D-6: equal sections are de-duplicated; beam depth/width orientation is
  checked against local axes.
- D-9: ground storey is reconstructed from end-point elevations.
- D-10: survey offset is removed and recorded.
- D-13: GB material grade is assigned from a code table; missing grade is
  flagged no-design instead of a guessed default.

## Next steps

1. ~~Export a real SAF `.xlsx` from Archicad 29; finalize `saf_reader.py` schema.~~ Done (`SAF.xlsx`).
2. ~~Confirm setter signatures; implement client write methods.~~ Done and verified.
3. Verify Model-A ground truth in the PLN (supports, releases, load magnitudes; confirm GB grade).
4. Add load patterns/cases per GB 50009-2012 + GB 55002-2021, run the analysis, and compare Model-B / Model-C / Model-R responses.

## Run it

All commands are run from the `converter` folder so the package imports:

```powershell
Set-Location 'D:\RESERCH\converter'
```

Prerequisites: Python 3.11 with `comtypes` and `openpyxl` installed (the bundled
`.venv311` already has them); **ETABS 22 already running**, or let `saf2etabs`
launch it (`--no-launch` disables that).

### Build into ETABS

**Never build on a fresh API-created model.** A model created by
`InitializeNewModel` / `File.NewBlank` saves fine but ETABS **cannot reopen it**
(blank window, then "not responding"); the archive also lacks the `.ebk` / `.ico`
companions. Builds therefore start from a *file-born shell* — the bundled
`data/blank_shell.EDB` by default:

```powershell
Set-Location 'D:\RESERCH\converter'
.venv311\Scripts\python.exe -m etabs_converter build "..\MAIN RC BUILDING\RCB.xlsx" -o "..\MAIN RC BUILDING\RCB_ModelC.EDB" --force --reload-test
```

`build` opens the shell, wipes every object, builds materials/sections/stories/
joints/frames/areas/restraints, prunes unused properties, saves the `.EDB`, and
`--reload-test` proves the archive loads in a fresh ETABS process.

Verified result: 14 joints, 16 frames, 3 areas, 4 restrained joints, 2 stories at
2.880 / 5.750 m, 0.0000 mm coordinate deviation.

Options: `--shell <edb>` (use another shell, e.g. a taller building's),
`--force`, `--no-launch`, `--reload-timeout`.

### Read-only inspect

```powershell
.venv311\Scripts\python.exe -m etabs_converter inspect
```

### Dry-run build plan (no ETABS writes)

```powershell
.venv311\Scripts\python.exe -m etabs_converter dry-run "..\MAIN RC BUILDING\RCB.xlsx"
```

### Verify the open model against the SAF

```powershell
.venv311\Scripts\python.exe -m etabs_converter verify "..\MAIN RC BUILDING\RCB.xlsx"
```

### Environment check, tests, syntax

```powershell
.venv311\Scripts\python.exe -m etabs_converter doctor
python -m pytest tests -q
python -m compileall etabs_converter
```

### Making a new shell

`tools\make_shell.py` turns any ETABS-saved `.EDB` into a wiped shell:

```powershell
python tools\make_shell.py "some_model.EDB" "my_shell.EDB" --stories 6 --height 3.0
```
