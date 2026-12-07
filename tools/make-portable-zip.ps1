<#
.SYNOPSIS
    Build a clean, portable zip of iosrealrun-modern.

.DESCRIPTION
    A virtual environment can never be shipped: .venv\pyvenv.cfg records the
    absolute path of the base Python that created it, so a copied .venv fails
    with "No Python at 'C:\Users\<other user>\...'". This script packages only
    the files that are safe to move:

        - excludes .venv, caches, pytest temp dirs and local config
        - keeps start.bat / start.sh, which rebuild the environment on the
          target machine

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File tools\make-portable-zip.ps1

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File tools\make-portable-zip.ps1 -OutPath D:\iosrealrun-modern.zip
#>
[CmdletBinding()]
param(
    [string]$OutPath,
    [string]$SourceRoot
)

$ErrorActionPreference = 'Stop'

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $SourceRoot) { $SourceRoot = Split-Path -Parent $scriptDir }
if (-not $OutPath) { $OutPath = Join-Path $SourceRoot 'dist\iosrealrun-modern-portable.zip' }

$root = (Resolve-Path -LiteralPath $SourceRoot).Path
if (-not (Test-Path (Join-Path $root 'start.bat'))) {
    throw "start.bat not found in $root - point -SourceRoot at the project folder"
}
if (-not (Test-Path (Join-Path $root 'requirements.txt'))) {
    throw "requirements.txt not found in $root"
}

$outDir = Split-Path -Parent $OutPath
if (-not (Test-Path $outDir)) { New-Item -ItemType Directory -Path $outDir -Force | Out-Null }
$stageParent = Join-Path $outDir ('.iosr-pack-' + [guid]::NewGuid().ToString('N'))
$stage = Join-Path $stageParent 'iosrealrun-modern'
New-Item -ItemType Directory -Path $stage -Force | Out-Null

try {
    # /XD takes directory names (wildcards allowed), /XF file names.
    $rcArgs = @(
        $root, $stage, '/E',
        '/XD', '.git', '.venv', '.venv-*', '.pytest_cache', '.ruff_cache',
        '.mypy_cache', '__pycache__', 'dist', 'node_modules', 'pytest-of-*',
        '/XF', 'config.yaml', 'myroute.txt', '*.log',
        '/NFL', '/NDL', '/NJH', '/NJS', '/NP', '/R:1', '/W:1'
    )
    robocopy @rcArgs | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed with exit code $LASTEXITCODE" }

    # Personal route files are git-ignored; keep only the bundled example.
    $routesDir = Join-Path $stage 'routes'
    if (Test-Path -LiteralPath $routesDir) {
        Get-ChildItem -LiteralPath $routesDir -File -Filter '*.txt' |
            Where-Object { $_.Name -ne 'swust-track.txt' } |
            ForEach-Object {
                Remove-Item -LiteralPath $_.FullName -Force
                Write-Host ('excluded personal route: routes\{0}' -f $_.Name)
            }
    }

    $outDir = Split-Path -Parent $OutPath
    if (-not (Test-Path $outDir)) { New-Item -ItemType Directory -Path $outDir -Force | Out-Null }
    if (Test-Path $OutPath) { Remove-Item -LiteralPath $OutPath -Force }

    Compress-Archive -Path (Join-Path $stageParent '*') -DestinationPath $OutPath -CompressionLevel Optimal -Force

    $files = @(Get-ChildItem -LiteralPath $stage -Recurse -File -Force)
    $zip = Get-Item -LiteralPath $OutPath
    $hash = (Get-FileHash -LiteralPath $OutPath -Algorithm SHA256).Hash
    Write-Host ''
    Write-Host ('Packed {0} files -> {1}' -f $files.Count, $zip.FullName)
    Write-Host ('Size   : {0:N1} MB' -f ($zip.Length / 1MB))
    Write-Host ('SHA256 : {0}' -f $hash)
    Write-Host ''
    Write-Host 'On the target computer: unzip, then double-click start.bat (Windows) or run ./start.sh.'
}
finally {
    if (Test-Path $stageParent) { Remove-Item -LiteralPath $stageParent -Recurse -Force -ErrorAction SilentlyContinue }
}
