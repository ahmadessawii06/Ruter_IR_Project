param([switch]$RefreshLock)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'
$version = (Get-Content -LiteralPath '.python-version' -Raw).Trim()
if ($version -ne '3.12.10') { throw 'Expected Python 3.12.10 in .python-version.' }
if (-not (Test-Path -LiteralPath 'requirements.txt')) { throw 'requirements.txt is missing.' }

# Install uv in the current user's directory, without changing global PATH.
$uvDir = Join-Path $env:LOCALAPPDATA 'ReutersIR\uv'
$uv = Join-Path $uvDir 'uv.exe'
if (-not (Test-Path -LiteralPath $uv)) {
    Write-Host 'Installing uv from the official Astral installer...'
    $installer = Join-Path ([System.IO.Path]::GetTempPath()) ('uv-install-' + [guid]::NewGuid().ToString() + '.ps1')
    $previousInstallDir = $env:UV_UNMANAGED_INSTALL
    try {
        $env:UV_UNMANAGED_INSTALL = $uvDir
        Invoke-WebRequest -UseBasicParsing -Uri 'https://astral.sh/uv/install.ps1' -OutFile $installer
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $installer
        if ($LASTEXITCODE -ne 0) { throw 'uv installer failed.' }
    }
    finally {
        $env:UV_UNMANAGED_INSTALL = $previousInstallDir
        Remove-Item -LiteralPath $installer -ErrorAction SilentlyContinue
    }
}
if (-not (Test-Path -LiteralPath $uv)) { throw 'uv.exe was not found after installation.' }
function Invoke-Uv {
    & $uv @args
    if ($LASTEXITCODE -ne 0) { throw "uv failed (exit $LASTEXITCODE): $args" }
}
function Invoke-ProjectPython {
    & $python @args
    if ($LASTEXITCODE -ne 0) { throw "Project Python failed (exit $LASTEXITCODE): $args" }
}

Write-Host "Preparing Python $version..."
Invoke-Uv python install $version
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$actual = ''
if (Test-Path -LiteralPath $python) {
    $actual = & $python -c 'import platform; print(platform.python_version())'
    if ($LASTEXITCODE -ne 0) { $actual = '' }
}
if ($actual -ne $version) {
    # Replaces only the local, disposable virtual environment, not system Python.
    Invoke-Uv venv --clear --python $version .venv
}
Invoke-ProjectPython -c 'import sys; assert sys.version_info[:3] == (3, 12, 10); print(sys.version)'

# The first teammate generates the lock; everyone else uses the committed file.
if ($RefreshLock -or -not (Test-Path -LiteralPath 'requirements-lock.txt')) {
    Write-Host 'Resolving dependencies and creating Windows lock file...'
    Invoke-Uv pip compile --python $python requirements.txt -o requirements-lock.txt
}
Write-Host 'Installing locked dependencies (including the spaCy model)...'
Invoke-Uv pip sync --python $python requirements-lock.txt
Invoke-Uv pip check --python $python

Write-Host 'Checking NLP models and downloading the embedding model if needed...'
$modelCheck = @'
import spacy
from sentence_transformers import SentenceTransformer

nlp = spacy.load("en_core_web_lg")
assert nlp.meta["version"] == "3.8.0", nlp.meta["version"]
print("spaCy model OK", flush=True)

model = SentenceTransformer("all-MiniLM-L6-v2", device="cpu")
assert model.encode("test").shape == (384,)
print("Embedding model OK", flush=True)
'@
$modelCheck | & $python -
if ($LASTEXITCODE -ne 0) { throw "NLP model check failed (exit $LASTEXITCODE)." }

Write-Host 'SETUP COMPLETE' -ForegroundColor Green
Write-Host 'Run tests: .\.venv\Scripts\python.exe -m pytest -q (requires project dataset)'
Write-Host 'Activate if needed: .\.venv\Scripts\Activate.ps1'
Write-Host 'Docker Desktop, the Reuters dataset, and indexing are separate steps.'
