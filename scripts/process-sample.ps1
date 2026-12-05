param(
    [Parameter(Mandatory = $false)]
    [string]$InputPath = "samples\example",

    [Parameter(Mandatory = $false)]
    [string]$OutputPath = "output\example",

    [Parameter(Mandatory = $false)]
    [int]$Triangles = 1000
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$processingDir = Join-Path $repoRoot "processing"

function Resolve-FromRoot {
    param([string]$PathValue)
    if ([System.IO.Path]::IsPathRooted($PathValue)) {
        return $PathValue
    }
    return Join-Path $repoRoot $PathValue
}

$inputFull = Resolve-FromRoot $InputPath
$outputFull = Resolve-FromRoot $OutputPath

if (-not (Test-Path -LiteralPath $inputFull)) {
    throw "Input photo set was not found: $inputFull"
}

if (-not (Test-Path -LiteralPath $processingDir)) {
    throw "Processing folder was not found: $processingDir"
}

Write-Host "Polyte sample processing"
Write-Host "Input:  $inputFull"
Write-Host "Output: $outputFull"
Write-Host "Target: $Triangles triangles"

Push-Location -LiteralPath $processingDir
try {
    python -m polyte_process $inputFull $outputFull --triangles $Triangles
    if ($LASTEXITCODE -ne 0) {
        throw "polyte_process exited with code $LASTEXITCODE"
    }
}
finally {
    Pop-Location
}
