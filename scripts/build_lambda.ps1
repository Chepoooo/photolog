<#
.SYNOPSIS
  Empaqueta la función Lambda con Pillow para Linux y crea build/thumbnail.zip.

.EXAMPLE
  .\scripts\build_lambda.ps1
#>
param(
    [string]$PythonVersion = "3.13",
    [string]$OutDir = (Join-Path $PSScriptRoot "..\build")
)

$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..")
$source = Join-Path $root "lambda\thumbnail\handler.py"
$outDir = [System.IO.Path]::GetFullPath($OutDir)
$stage = Join-Path $outDir "lambda"
$zip = Join-Path $outDir "thumbnail.zip"

# Usa el Python del virtualenv si existe.
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }

if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
if (Test-Path $zip) { Remove-Item $zip -Force }
New-Item -ItemType Directory -Force -Path $stage | Out-Null

Copy-Item $source $stage

Write-Host "Instalando Pillow para Linux ($PythonVersion)..."
& $python -m pip install `
    --target $stage `
    --platform manylinux2014_x86_64 `
    --implementation cp `
    --python-version $PythonVersion `
    --only-binary=:all: `
    --upgrade `
    --quiet `
    "Pillow==13.0.0"

# Sobran binarios y metadatos de Windows.
Get-ChildItem $stage -Recurse -Directory -Include "bin", "__pycache__" |
    Remove-Item -Recurse -Force
Get-ChildItem $stage -Filter "*.dist-info" -Directory | Remove-Item -Recurse -Force

Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::CreateFromDirectory($stage, $zip)

$size = [math]::Round((Get-Item $zip).Length / 1MB, 2)
Write-Host "Listo: $zip ($size MB)" -ForegroundColor Green
