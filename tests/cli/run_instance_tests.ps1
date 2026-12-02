$ErrorActionPreference = 'Stop'

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$python = if ($env:PYTHON) { $env:PYTHON } else { Join-Path $repoRoot '.venv\Scripts\python.exe' }
if (-not (Get-Command $python -ErrorAction SilentlyContinue)) {
    throw "Interpreteur Python introuvable : $python"
}

if ($env:CONTAINER_ENGINE) {
    $engine = $env:CONTAINER_ENGINE
} elseif (Get-Command podman -ErrorAction SilentlyContinue) {
    $engine = 'podman'
} elseif (Get-Command docker -ErrorAction SilentlyContinue) {
    $engine = 'docker'
} else {
    throw 'Docker ou Podman est requis.'
}
if (-not (Get-Command $engine -ErrorAction SilentlyContinue)) {
    throw "Moteur de conteneur introuvable : $engine"
}

$coreDir = Join-Path $repoRoot 'src\core'
$containerfile = Join-Path $coreDir 'containerfile.core'
if (-not (Test-Path -LiteralPath $containerfile -PathType Leaf)) {
    throw "Containerfile introuvable : $containerfile"
}

$id = [guid]::NewGuid().ToString('N')
$tempDir = Join-Path ([System.IO.Path]::GetTempPath()) "concordia-instance-tests-$id"
$containerName = "concordia-integration-$id"
$imageTag = "localhost/concordia-integration:$id"
$containerAttempted = $false
$imageAttempted = $false
$environmentNames = @('CONCORDIA_INSTANCE_PORTS', 'CONCORDIA_KEYRING_SERVICE', 'CONCORDIA_TEST_CONFIG', 'PYTHONPATH')
$previousEnvironment = @{}
foreach ($name in $environmentNames) {
    $previousEnvironment[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
}

try {
    New-Item -ItemType Directory -Path $tempDir | Out-Null
    $acl = Get-Acl -LiteralPath $tempDir
    $acl.SetAccessRuleProtection($true, $false)
    $identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
    $rule = [System.Security.AccessControl.FileSystemAccessRule]::new(
        $identity, 'FullControl', 'ContainerInherit, ObjectInherit', 'None', 'Allow'
    )
    $acl.AddAccessRule($rule)
    Set-Acl -LiteralPath $tempDir -AclObject $acl

    $existing = & $engine ps --all --filter "name=$containerName" --format '{{.Names}}'
    if ($LASTEXITCODE -ne 0) { throw 'Impossible de verifier les conteneurs existants.' }
    if ($existing -contains $containerName) { throw 'Le nom du conteneur temporaire est deja utilise.' }

    $tokens = & $python -c 'import secrets; print(secrets.token_urlsafe(32)); print(secrets.token_urlsafe(32))'
    if ($LASTEXITCODE -ne 0 -or $tokens.Count -ne 2) { throw 'Impossible de generer les tokens.' }
    $envFile = Join-Path $tempDir 'container.env'
    $envContents = "CONCORDIA_BEARER_TOKEN=$($tokens[0])`nCONCORDIA_CONF_BEARER_TOKEN=$($tokens[1])`nCONCORDIA_MIN_LEN_TOKEN=12`n"
    [System.IO.File]::WriteAllText($envFile, $envContents, [System.Text.UTF8Encoding]::new($false))
    $tokens = $null
    $envContents = $null

    Write-Host "Construction de l'image Concordia avec $engine..."
    $imageAttempted = $true
    & $engine build --file $containerfile --tag $imageTag $coreDir
    if ($LASTEXITCODE -ne 0) { throw "La construction de l'image a echoue." }

    Write-Host 'Demarrage du conteneur integration...'
    $containerAttempted = $true
    & $engine run --detach --name $containerName --env-file $envFile `
        --publish '127.0.0.1::39000' --publish '127.0.0.1::39270' `
        --publish '127.0.0.1::39271' --publish '127.0.0.1::39272' `
        --publish '127.0.0.1::39273' $imageTag
    if ($LASTEXITCODE -ne 0) { throw 'Le demarrage du conteneur a echoue.' }

    $mappedPorts = @{}
    foreach ($port in @(39000, 39270, 39271, 39272, 39273)) {
        $mapping = & $engine port $containerName "$port/tcp"
        if ($LASTEXITCODE -ne 0 -or $mapping -notmatch ':(\d+)$') {
            throw "Impossible de determiner le port hote pour $port/tcp."
        }
        $mappedPorts[$port] = [int]$Matches[1]
    }
    $ports = @($mappedPorts[39000], $mappedPorts[39270], $mappedPorts[39271], $mappedPorts[39272], $mappedPorts[39273])
    $env:CONCORDIA_INSTANCE_PORTS = $ports -join ','
    $env:CONCORDIA_KEYRING_SERVICE = "concordia-cli-integration-$id"
    $env:CONCORDIA_TEST_CONFIG = Join-Path $tempDir 'config.json'
    $env:PYTHONPATH = (Join-Path $repoRoot 'src\cli\src') + [IO.Path]::PathSeparator + $previousEnvironment['PYTHONPATH']

    $config = @{
        addresses = @{ core = '127.0.0.1'; cli = '127.0.0.1' }
        ports = @{ core = $ports[0]; input = $ports[1]; output = $ports[2]; ia = $ports[3]; config = $ports[4] }
    }
    [System.IO.File]::WriteAllText($env:CONCORDIA_TEST_CONFIG, ($config | ConvertTo-Json -Depth 4), [System.Text.UTF8Encoding]::new($false))

    $deadline = [DateTime]::UtcNow.AddSeconds(90)
    $ready = $false
    while ([DateTime]::UtcNow -lt $deadline) {
        try {
            foreach ($port in $ports) {
                $response = Invoke-WebRequest -Uri "http://127.0.0.1:$port/health" -UseBasicParsing -TimeoutSec 2
                if ($response.StatusCode -ne 200) { throw "Health HTTP $($response.StatusCode)" }
            }
            $ready = $true
            break
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    if (-not $ready) { throw "Delai depasse en attendant les cinq APIs." }
    Write-Host 'Les cinq APIs repondent.'

    $testRunner = @'
import os
from pathlib import Path
import pytest
import concordia.commands.config.storage as storage

storage.CONFIG_FILE = Path(os.environ["CONCORDIA_TEST_CONFIG"])
storage.CONFIG_DIR = storage.CONFIG_FILE.parent
raise SystemExit(pytest.main(["-v", "-m", "integration", "tests/cli/test_config/test_instance.py"]))
'@
    Push-Location $repoRoot
    try {
        & $python -c $testRunner
        if ($LASTEXITCODE -ne 0) { throw "Les tests d'integration ont echoue (code $LASTEXITCODE)." }
    } finally {
        Pop-Location
    }
} finally {
    $ErrorActionPreference = 'Continue'
    if ($containerAttempted) { & $engine rm --force $containerName 2>&1 | Out-Null }
    if ($imageAttempted) { & $engine image rm $imageTag 2>&1 | Out-Null }
    if (Test-Path -LiteralPath $tempDir) { Remove-Item -LiteralPath $tempDir -Recurse -Force }
    foreach ($name in $environmentNames) {
        [Environment]::SetEnvironmentVariable($name, $previousEnvironment[$name], 'Process')
    }
}