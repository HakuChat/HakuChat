param(
    # Restart only the app gateway (port 8843) so code changes take effect. The voice engine keeps running.
    [switch]$Restart,
    # Path to speech.cpp's speech.exe. Default: the HARU_SPEECH_EXE environment variable, then "speech" on PATH.
    [string]$SpeechExe = $(if ($env:HARU_SPEECH_EXE) { $env:HARU_SPEECH_EXE } else { 'speech' }),
    # GPU for Haru. List yours with: speech devices   (e.g. Vulkan0, Vulkan1, CUDA0)
    [string]$Device = $(if ($env:HARU_DEVICE) { $env:HARU_DEVICE } else { 'Vulkan0' }),
    # Haru model tag known to speech.cpp. Q8_0 is about 6.6 GB and fits an 8 GB card.
    [string]$Model = $(if ($env:HARU_MODEL) { $env:HARU_MODEL } else { 'haru-4b:q8_0' })
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$runDir = Join-Path $PSScriptRoot '.haru'
New-Item -ItemType Directory -Force -Path $runDir | Out-Null
function Test-HaruEndpoint([string]$Url) {
    try { (Invoke-WebRequest -Uri $Url -TimeoutSec 2 -UseBasicParsing).StatusCode -eq 200 }
    catch { $false }
}
# The project's own Python (see README); fall back to the system one.
$venvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$python = if (Test-Path -LiteralPath $venvPython) { $venvPython } else { (Get-Command python).Source }

if ($Restart) {
    $owner = (Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8843 -State Listen -ErrorAction SilentlyContinue).OwningProcess
    if ($owner) {
        # Only stop our own gateway: a Python process running server.py. Anything else on 8843 is left alone.
        $cmd = (Get-CimInstance Win32_Process -Filter "ProcessId=$owner").CommandLine
        if ($cmd -notmatch 'server\.py') { throw "Port 8843 is used by another program (process $owner), not the Haku Chat gateway. Close that program, then try again." }
        Stop-Process -Id $owner -Force
        for ($i=0; $i -lt 10 -and (Test-HaruEndpoint 'http://127.0.0.1:8843/'); $i++) { Start-Sleep -Milliseconds 500 }
        Write-Output "Stopped the old app gateway (process $owner)."
    }
}

if (!(Test-HaruEndpoint 'http://127.0.0.1:8842/health')) {
    $exe = (Get-Command $SpeechExe -ErrorAction SilentlyContinue).Source
    if (!$exe) { throw "speech.cpp not found. Install it (see README) and pass -SpeechExe C:\path\to\speech.exe" }
    $speechProcess = Start-Process -FilePath $exe -ArgumentList @(
        'serve', $Model, '--host', '127.0.0.1', '--port', '8842',
        '--device', $Device, '--max-seconds', '120', '--language', 'en'
    ) -RedirectStandardError "$runDir\voice.log" -RedirectStandardOutput "$runDir\voice.out" -WindowStyle Hidden -PassThru
    for ($i=0; $i -lt 120 -and !(Test-HaruEndpoint 'http://127.0.0.1:8842/health'); $i++) {
        if ($speechProcess.HasExited) { throw "Voice startup failed. See .haru\voice.log" }
        Start-Sleep -Seconds 1
    }
    if (!(Test-HaruEndpoint 'http://127.0.0.1:8842/health')) { throw 'Voice startup timed out. See .haru\voice.log' }
}
if (!(Test-HaruEndpoint 'http://127.0.0.1:8843/')) {
    Start-Process -FilePath $python -ArgumentList 'server.py' -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardError "$runDir\app.log" -RedirectStandardOutput "$runDir\app.out"
    for ($i=0; $i -lt 15 -and !(Test-HaruEndpoint 'http://127.0.0.1:8843/'); $i++) { Start-Sleep -Seconds 1 }
    if (!(Test-HaruEndpoint 'http://127.0.0.1:8843/')) { throw "App startup failed. See .haru\app.log" }
}
Write-Output 'Haku Chat is ready on http://127.0.0.1:8843  (phone: your Tailscale Serve address, see README).'
