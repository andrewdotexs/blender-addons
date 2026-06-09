# Valida e builda le extensions del monorepo in dist/.
#
# Uso:
#   .\tools\build.ps1               # tutti gli addon
#   .\tools\build.ps1 sketch_cad    # uno solo
param([string]$Addon)

$root = Split-Path $PSScriptRoot -Parent
$dist = Join-Path $root 'dist'
New-Item -ItemType Directory -Force $dist | Out-Null

$addons = if ($Addon) {
    @(Get-Item (Join-Path $root $Addon))
} else {
    Get-ChildItem $root -Directory | Where-Object {
        Test-Path (Join-Path $_.FullName 'blender_manifest.toml')
    }
}

if (-not $addons) {
    Write-Error "Nessuna extension trovata in $root"
    exit 1
}

foreach ($a in $addons) {
    Write-Host "== $($a.Name) ==" -ForegroundColor Cyan
    blender --command extension validate $a.FullName
    if ($LASTEXITCODE -ne 0) { Write-Error "Validazione fallita: $($a.Name)"; exit 1 }
    blender --command extension build --source-dir $a.FullName --output-dir $dist
    if ($LASTEXITCODE -ne 0) { Write-Error "Build fallita: $($a.Name)"; exit 1 }
}

Write-Host "Build completata in $dist" -ForegroundColor Green
