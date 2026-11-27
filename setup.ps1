# setup.ps1 - Create a Python 3.14 virtual environment and install CrewAI.
#
# Easiest: double-click setup.bat (it runs this script and keeps the window open).
# Or from PowerShell:
#   powershell -ExecutionPolicy Bypass -File .\setup.ps1
#   powershell -ExecutionPolicy Bypass -File .\setup.ps1 -Path C:\MyNewAgent

param(
    [string]$Path = $PSScriptRoot,   # default: the folder this script is in
    [string]$PythonVersion = "3.14"
)

# Native tools (uv) write progress to stderr; don't let PowerShell treat that as fatal.
# Failures are detected through exit codes instead.
$ErrorActionPreference = "Continue"

function Write-Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Stop-Setup($msg) {
    Write-Host "`nERROR: $msg" -ForegroundColor Red
    exit 1
}

# 1. Create / enter the project folder
Write-Step "Project folder: $Path"
New-Item -ItemType Directory -Force -Path $Path | Out-Null
Set-Location -LiteralPath $Path

# 2. Make sure uv is installed
Write-Step "Checking for uv"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "uv not found - installing it..."
    powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
    # Make uv usable in this session without reopening the terminal
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        Stop-Setup "uv install failed. Install it from https://docs.astral.sh/uv/ and run setup again."
    }
}
uv --version

# 3. Make sure Python 3.14 is available (uv downloads it if needed)
Write-Step "Installing Python $PythonVersion (skipped if already installed)"
uv python install $PythonVersion
if ($LASTEXITCODE -ne 0) { Stop-Setup "Could not install Python $PythonVersion" }

# 4. Create the virtual environment (recreate it if it uses a different Python)
Write-Step "Creating virtual environment .venv (Python $PythonVersion)"
$venvPython = Join-Path $Path ".venv\Scripts\python.exe"
$needVenv = $true
if (Test-Path $venvPython) {
    $existing = & $venvPython -c "import sys; print('%d.%d' % sys.version_info[:2])"
    if ($existing -eq $PythonVersion) {
        Write-Host ".venv already exists with Python $existing - reusing it."
        $needVenv = $false
    } else {
        Write-Host ".venv uses Python $existing - recreating it with $PythonVersion."
    }
}
if ($needVenv) {
    uv venv .venv --python $PythonVersion --clear
    if ($LASTEXITCODE -ne 0) { Stop-Setup "Could not create .venv" }
}

# 5. Install packages (uv venvs have no pip inside, so always use 'uv pip')
Write-Step "Installing packages from requirements.txt"
if (-not (Test-Path "requirements.txt")) {
    # ASCII = no BOM, so every tool reads it correctly
    "crewai`r`npython-dotenv" | Set-Content -Encoding ascii requirements.txt
}
uv pip install --python .venv -r requirements.txt
if ($LASTEXITCODE -ne 0) { Stop-Setup "Package install failed" }

# 6. Create a .env template if missing (ASCII so python-dotenv reads the first key correctly)
if (-not (Test-Path ".env")) {
    Write-Step "Creating .env template"
    "# Put your API keys here (remove the # to enable a line):`r`n# OPENAI_API_KEY=sk-...`r`n# GEMINI_API_KEY=...`r`n# ANTHROPIC_API_KEY=..." |
        Set-Content -Encoding ascii .env
}

# 7. Verify the install
Write-Step "Verifying imports"
& $venvPython -c "import sys, crewai, dotenv; from crewai import Agent, Task, Crew, LLM; print('Python', sys.version.split()[0]); print('crewai', crewai.__version__)"
if ($LASTEXITCODE -ne 0) { Stop-Setup "Verification failed - crewai did not import" }

Write-Host "`nSetup complete!" -ForegroundColor Green
Write-Host "Activate the environment with:  .\.venv\Scripts\Activate.ps1"
Write-Host "In VS Code: Ctrl+Shift+P -> 'Python: Select Interpreter' -> .venv\Scripts\python.exe"
exit 0
