param(
    [switch]$SkipPlannerBuild,
    [switch]$SkipDatabaseBackup
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$venvPython = Join-Path $root ".venv\Scripts\python.exe"
$launcherArgs = @((Join-Path $root "start.py"), "setup")
if ($SkipPlannerBuild) { $launcherArgs += "--skip-planner-build" }
if ($SkipDatabaseBackup) {
    Write-Warning "-SkipDatabaseBackup is no longer applied. Pending migrations always require a backup."
}
if (Test-Path -LiteralPath $venvPython) {
    & $venvPython @launcherArgs
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3 @launcherArgs
} else {
    & python @launcherArgs
}
exit $LASTEXITCODE
