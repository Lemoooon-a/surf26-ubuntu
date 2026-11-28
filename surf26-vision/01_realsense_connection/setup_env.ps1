$ErrorActionPreference = "Stop"

$StepDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $StepDirectory

Write-Host "Python version:"
python --version

if (-not (Test-Path -LiteralPath ".venv")) {
    Write-Host "Creating virtual environment..."
    python -m venv .venv
}

Write-Host "Installing Step 01 dependencies..."
& ".\.venv\Scripts\python.exe" -m pip install --upgrade pip
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
& ".\.venv\Scripts\python.exe" -m pip freeze | Set-Content -Encoding utf8 requirements-lock.txt

Write-Host ""
Write-Host "Environment is ready."
Write-Host "Next command:"
Write-Host ".\.venv\Scripts\python.exe .\scripts\00_check_device.py"

