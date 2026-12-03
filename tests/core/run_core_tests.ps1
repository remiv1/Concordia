$ErrorActionPreference = 'Stop'

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$python = if ($env:PYTHON) { $env:PYTHON } else { Join-Path $repoRoot '.venv\Scripts\python.exe' }
if (-not (Get-Command $python -ErrorAction SilentlyContinue)) {
    throw "Interpreteur Python introuvable : $python"
}

& $python -m coverage --version
if ($LASTEXITCODE -ne 0) {
    throw 'Le module Python coverage est requis. Installez requirements.test.txt.'
}

$coverageFile = Join-Path ([System.IO.Path]::GetTempPath()) "concordia-core-coverage-$([guid]::NewGuid().ToString('N'))"
$previousCoverageFile = [Environment]::GetEnvironmentVariable('COVERAGE_FILE', 'Process')
$testStatus = 0
$coverageStatus = 0

try {
    $env:COVERAGE_FILE = $coverageFile
    Push-Location $repoRoot
    try {
        & $python -m coverage run --branch "--source=$(Join-Path $repoRoot 'src\core')" `
            -m pytest -v (Join-Path $repoRoot 'tests\core')
        $testStatus = $LASTEXITCODE

        & $python -m coverage report --show-missing
        $coverageStatus = $LASTEXITCODE
    } finally {
        Pop-Location
    }
} finally {
    if ($null -eq $previousCoverageFile) {
        Remove-Item Env:COVERAGE_FILE -ErrorAction SilentlyContinue
    } else {
        $env:COVERAGE_FILE = $previousCoverageFile
    }
    if (Test-Path -LiteralPath $coverageFile) {
        Remove-Item -LiteralPath $coverageFile -Force
    }
}

if ($testStatus -ne 0) {
    exit $testStatus
}
exit $coverageStatus