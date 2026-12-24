# Builds dist\CarChief-Portable.zip. GitHub runs this for every push; it also works on your own PC.
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true
Set-Location (Split-Path $PSScriptRoot)
$version = (Select-String -Path app\__init__.py -Pattern '"(.+)"').Matches[0].Groups[1].Value

# Building empties dist\CarChief, so never run your own copy from there.
$data = "dist\CarChief\Data"
if (Test-Path $data) { throw "dist\CarChief\Data has saved setups in it. Move that folder somewhere safe, then build again." }
try { Invoke-RestMethod http://127.0.0.1:8095/healthz -TimeoutSec 2 | Out-Null; $busy = $true } catch { $busy = $false }
if ($busy) { throw "Car Chief is running. Quit it from the icon near the clock, then build again." }

python -m pip install -r requirements.txt pyinstaller pytest httpx
if ($LASTEXITCODE) { throw "pip failed" }
python -m pytest -q
if ($LASTEXITCODE) { throw "tests failed" }
python -m PyInstaller --noconfirm --clean --windowed --name CarChief --icon packaging\icon.ico `
  --add-data "app\static;app\static" --add-data "app\cars;app\cars" desktop.py
if ($LASTEXITCODE) { throw "PyInstaller failed" }

Copy-Item packaging\START-HERE.txt dist\CarChief\

# Make sure the finished program really starts, and keeps its data in its own folder, before it goes to anyone.
Remove-Item Env:SETUP_HELPER_DATA -ErrorAction SilentlyContinue
$exe = "dist\CarChief\CarChief.exe"
$p = Start-Process $exe "--check" -PassThru -Wait
if ($p.ExitCode) { throw "the built program failed its self-check" }
$p = Start-Process $exe "--no-tray" -PassThru
try {
  $ok = $false
  foreach ($i in 1..30) {
    Start-Sleep 1
    try { $ok = (Invoke-RestMethod http://127.0.0.1:8095/healthz).version -eq $version } catch {}
    if ($ok) { break }
  }
  if (-not $ok) { throw "the built program did not answer" }
  if ((Invoke-WebRequest http://127.0.0.1:8095/ -UseBasicParsing).Content -notmatch "Car Chief") { throw "the page is missing" }
  if (-not (Test-Path "$data\setup-helper.db")) { throw "data was not saved in the program's folder" }
} finally {
  Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
  $p.WaitForExit()
  # The download must never contain anyone's data. This only holds what the check above just made.
  if (Test-Path $data) { Remove-Item $data -Recurse -Force }
}

Compress-Archive -Path dist\CarChief -DestinationPath dist\CarChief-Portable.zip -Force
Write-Host "Built dist\CarChief-Portable.zip version $version"
