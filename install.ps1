$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    py -3.11 -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'CPython 3.11 venv creation failed' }
    & .\.venv\Scripts\python.exe -m pip install -c requirements-lock.txt .
    if ($LASTEXITCODE -ne 0) { throw 'Atlas installation failed' }
    & .\.venv\Scripts\python.exe -m aetheratlas.cli doctor
    if ($LASTEXITCODE -ne 0) { throw 'Doctor failed. Install FFmpeg with libx264 and add it to PATH.' }
} finally { Pop-Location }
