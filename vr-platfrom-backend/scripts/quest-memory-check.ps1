param(
    [string]$Adb = 'C:\Program Files\Unity\Hub\Editor\2022.3.45f1c1\Editor\Data\PlaybackEngines\AndroidPlayer\SDK\platform-tools\adb.exe',
    [string]$Serial = '2G0YC5ZG7N011L',
    [ValidateRange(1,120)][int]$Samples = 12,
    [ValidateRange(1,60)][int]$IntervalSeconds = 5,
    [switch]$Launch
)
$ErrorActionPreference = 'Stop'
$package = 'com.smartlayout.vr'
$state = & $Adb -s $Serial get-state 2>&1
if ($LASTEXITCODE -ne 0 -or "$state".Trim() -ne 'device') { throw 'Quest USB debugging is not connected/authorized.' }
$folder = Join-Path $PSScriptRoot '../test_output/quest-memory'
New-Item -ItemType Directory -Path $folder -Force | Out-Null
$output = Join-Path $folder ((Get-Date -Format 'yyyyMMdd-HHmmss') + '.log')
"Host time: $(Get-Date -Format o)" | Out-File $output -Encoding utf8
& $Adb -s $Serial shell dumpsys package $package | Select-String 'versionCode=|versionName=' | Out-File $output -Append
if ($Launch) {
    & $Adb -s $Serial shell monkey -p $package -c android.intent.category.LAUNCHER 1 | Out-File $output -Append
    if ($LASTEXITCODE -ne 0) { throw 'Application launch failed.' }
}
for ($i = 0; $i -lt $Samples; $i++) {
    $appPid = (& $Adb -s $Serial shell pidof $package 2>&1 | Out-String).Trim()
    $line = "$(Get-Date -Format o) sample=$i pid=$appPid"
    $line | Tee-Object -FilePath $output -Append
    if ($appPid -match '^\d+$') {
        & $Adb -s $Serial shell dumpsys meminfo $package | Out-File $output -Append
    }
    & $Adb -s $Serial shell cat /proc/meminfo | Select-String 'MemTotal:|MemAvailable:|SwapFree:' | Out-File $output -Append
    if ($i -lt $Samples - 1) { Start-Sleep -Seconds $IntervalSeconds }
}
# Do not clear device logs: historical evidence must remain available. Filter
# rather than copying unrelated applications' log content into this report.
& $Adb -s $Serial logcat -d -b main -b system -b crash -b events -t 4000 |
    Select-String 'com.smartlayout.vr|lowmemorykiller|OutOfMemory|Failed to allocate|GLTF|LoadGlb|RoomManager' |
    Out-File $output -Append
Write-Output "Report: $output"
