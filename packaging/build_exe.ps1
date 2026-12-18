param(
    [string]$OutDir = "dist"
)

# Build a single double-clickable GUI exe: SAF2ETABSConverter.exe.
# No console window, no command line. The bundled shell .EDB is collected
# inside the onefile bundle via --collect-data.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

# Always build with a project venv interpreter that has a working Tk; prefer
# the 3.11 build venv over the sandbox-backed dev venv.
$venv311 = Join-Path $root ".venv311\Scripts\python.exe"
$venvDev = Join-Path $root ".venv\Scripts\python.exe"
if (Test-Path $venv311) {
    $py = $venv311
} elseif (Test-Path $venvDev) {
    $py = $venvDev
} else {
    $py = "python"
}
Write-Host "Using interpreter: $py"

# C: often has little free space, so the PyInstaller scratch/work files go to
# the research drive; only the final exe is written back to the project dist.
$buildRoot = "D:\RESERCH\pyi-build"
New-Item -ItemType Directory -Force -Path $buildRoot | Out-Null

& $py -m PyInstaller `
    --onefile `
    --windowed `
    --name SAF2ETABSConverter `
    --distpath $OutDir `
    --workpath $buildRoot `
    --specpath $buildRoot `
    --collect-data etabs_converter `
    --hidden-import comtypes.gen `
    --hidden-import comtypes.stream `
    --hidden-import etabs_converter.reload_probe `
    --hidden-import etabs_converter.validator `
    --hidden-import etabs_converter.model_builder `
    --hidden-import etabs_converter.connectivity `
    --exclude-module _ssl `
    --exclude-module ssl `
    --exclude-module _hashlib `
    --exclude-module cryptography `
    --exclude-module numpy `
    --exclude-module PIL `
    --exclude-module pillow `
    app_entry.py

Write-Host ""
Write-Host "built: $(Join-Path $OutDir 'SAF2ETABSConverter.exe')"
