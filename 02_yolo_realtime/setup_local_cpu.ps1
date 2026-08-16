$ErrorActionPreference = "Stop"

$StepDirectory = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $StepDirectory

$EnvironmentName = "surf26-vision"
$EnvironmentList = conda env list --json | ConvertFrom-Json
$EnvironmentExists = $false

foreach ($EnvironmentPath in $EnvironmentList.envs) {
    if ((Split-Path -Leaf $EnvironmentPath) -eq $EnvironmentName) {
        $EnvironmentExists = $true
        break
    }
}

if (-not $EnvironmentExists) {
    Write-Host "Creating Conda environment: $EnvironmentName"
    conda env create -f environment.yml
}
else {
    Write-Host "Conda environment already exists: $EnvironmentName"
}

Write-Host "Updating pip..."
conda run -n $EnvironmentName python -m pip install --upgrade pip

Write-Host "Installing CPU PyTorch..."
conda run -n $EnvironmentName python -m pip install `
    torch torchvision `
    --index-url https://download.pytorch.org/whl/cpu

Write-Host "Installing common vision dependencies..."
conda run -n $EnvironmentName python -m pip install -r requirements.txt

Write-Host "Writing dependency lock file..."
conda run -n $EnvironmentName python -m pip freeze |
    Set-Content -Encoding utf8 requirements-lock-local-cpu.txt

Write-Host ""
Write-Host "Environment is ready: $EnvironmentName"
Write-Host "Next commands:"
Write-Host "conda activate $EnvironmentName"
Write-Host "python .\scripts\00_check_environment.py"
Write-Host "python .\scripts\01_download_model.py"

