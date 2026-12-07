<#
.SYNOPSIS
    Replace the USERNAME placeholder in repository URLs.

.DESCRIPTION
    README.md, pyproject.toml and .github/ISSUE_TEMPLATE/config.yml contain
    https://github.com/USERNAME/<repository> placeholders. Run this once
    after creating the GitHub repository:

        powershell -ExecutionPolicy Bypass -File tools\set-repo-url.ps1 -User myname

    Use -Repo when the repository is not called iosrealrun-modern.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File tools\set-repo-url.ps1 -User myname
    powershell -ExecutionPolicy Bypass -File tools\set-repo-url.ps1 -User myname -Repo other-name
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$User,
    [string]$Repo = 'ios-run',
    [string]$Root
)

$ErrorActionPreference = 'Stop'

if (-not $Root) {
    $Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
}

if ($User -notmatch '^[A-Za-z0-9][A-Za-z0-9-]{0,38}$') {
    throw "Invalid GitHub user name: '$User'"
}
if ($Repo -notmatch '^[A-Za-z0-9._-]+$') {
    throw "Invalid repository name: '$Repo'"
}

$root = (Resolve-Path -LiteralPath $Root).Path
$targets = @('README.md', 'pyproject.toml', '.github\ISSUE_TEMPLATE\config.yml')
$pattern = 'https://github\.com/USERNAME/ios-run'
$replacement = 'https://github.com/{0}/{1}' -f $User, $Repo
$total = 0

foreach ($rel in $targets) {
    $path = Join-Path $root $rel
    if (-not (Test-Path -LiteralPath $path)) {
        Write-Warning "missing file, skipped: $rel"
        continue
    }
    $text = [IO.File]::ReadAllText($path)
    $count = ([regex]::Matches($text, $pattern)).Count
    if ($count -eq 0) {
        Write-Host ('no change  {0}' -f $rel)
        continue
    }
    $updated = [regex]::Replace($text, $pattern, $replacement)
    [IO.File]::WriteAllText($path, $updated, (New-Object System.Text.UTF8Encoding($false)))
    $total += $count
    Write-Host ('updated    {0}  ({1} link(s))' -f $rel, $count)
}

Write-Host ''
if ($total -eq 0) {
    Write-Warning 'No USERNAME placeholder found - already replaced?'
    exit 1
}
Write-Host ('Done. {0} link(s) now point to https://github.com/{1}/{2}' -f $total, $User, $Repo)
