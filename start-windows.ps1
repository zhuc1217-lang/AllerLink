param([string]$Python = "python", [string]$Broker = "mosquitto")
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$env:ALLERLINK_NATIVE = "1"
$services = @()
try {
    $services += Start-Process $Broker -ArgumentList "-c mosquitto.windows.conf" -NoNewWindow -PassThru
    $services += Start-Process $Python -ArgumentList "-m app.proxy" -NoNewWindow -PassThru
    $services += Start-Process $Python -ArgumentList "-m app.cloud" -NoNewWindow -PassThru
    Start-Sleep -Seconds 1
    foreach ($service in $services) { if ($service.HasExited) { throw "A service exited during startup" } }
    & $Python -m uvicorn app.edge:app --host 127.0.0.1 --port 8000
} finally {
    foreach ($service in $services) { if (!$service.HasExited) { $service.Kill() } }
}
