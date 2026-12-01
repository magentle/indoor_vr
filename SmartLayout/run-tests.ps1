<#
.SYNOPSIS
Runs the Unity test suite headlessly and returns a real pass/fail exit code.

.DESCRIPTION
Unity's test runner exits 0 even when tests fail, so the NUnit XML is parsed to
decide the exit code. Only "0 = all green" and "1 = anything else" are returned,
so this can sit in CI or a pre-push hook unchanged.

.PARAMETER UnityPath
Path to Unity.exe. Defaults to $env:UNITY_EDITOR, then to the newest editor
installed under C:\Program Files\Unity\Hub\Editor.

.PARAMETER Platform
EditMode (fast, no scene loading) or PlayMode.

.PARAMETER ResultsPath
Where the NUnit XML is written. Defaults to Logs\UnityTests\<Platform>.xml.

.EXAMPLE
.\run-tests.ps1
.EXAMPLE
.\run-tests.ps1 -Platform PlayMode
#>
[CmdletBinding()]
param(
    [string]$UnityPath = $env:UNITY_EDITOR,
    [ValidateSet('EditMode', 'PlayMode')][string]$Platform = 'EditMode',
    [string]$ResultsPath
)

$ErrorActionPreference = 'Stop'
$project = $PSScriptRoot

if (-not $UnityPath) {
    $UnityPath = Get-ChildItem 'C:\Program Files\Unity\Hub\Editor' -Directory -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending |
        ForEach-Object { Join-Path $_.FullName 'Editor\Unity.exe' } |
        Where-Object { Test-Path $_ } |
        Select-Object -First 1
}
if (-not $UnityPath -or -not (Test-Path $UnityPath)) {
    Write-Host 'Test run FAILED: Unity editor not found. Set UNITY_EDITOR or pass -UnityPath.' -ForegroundColor Red
    exit 1
}

if (-not $ResultsPath) { $ResultsPath = Join-Path $project "Logs\UnityTests\$Platform.xml" }
$logPath = [System.IO.Path]::ChangeExtension($ResultsPath, '.log')
New-Item -ItemType Directory -Force -Path (Split-Path $ResultsPath) | Out-Null

$arguments = @(
    '-batchmode', '-nographics',
    '-projectPath', $project,
    '-runTests', '-testPlatform', $Platform,
    '-testResults', $ResultsPath,
    '-logFile', $logPath
)

$process = Start-Process -FilePath $UnityPath -ArgumentList $arguments -Wait -PassThru

if (-not (Test-Path $ResultsPath)) {
    Write-Host "Test run FAILED: no results produced (unity exit $($process.ExitCode)). See $logPath" -ForegroundColor Red
    exit 1
}

$run = ([xml](Get-Content -Raw $ResultsPath)).'test-run'
$total = [int]$run.total
$passed = [int]$run.passed
$failed = [int]$run.failed
$skipped = [int]$run.skipped

Write-Host "$Platform tests: $passed passed, $failed failed, $skipped skipped, $total total"
Write-Host "Results: $ResultsPath"
Write-Host "Log:     $logPath"

# A suite that collects nothing is a failure too: the test assembly silently
# failed to load, which would otherwise look like a green run.
if ($failed -gt 0 -or $total -eq 0 -or $run.result -ne 'Passed') {
    Write-Host 'Test run FAILED.' -ForegroundColor Red
    exit 1
}
exit 0
