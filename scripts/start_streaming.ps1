<#
.SYNOPSIS  Start the UrbanFlow streaming pipeline (idempotent).
.EXAMPLE   .\scripts\start_streaming.ps1                 # stack + both Spark jobs + driver sim + ride replay
.EXAMPLE   .\scripts\start_streaming.ps1 -NoReplay       # only the jobs (feed data yourself)
.EXAMPLE   .\scripts\start_streaming.ps1 -Speedup 600 -FromBeginning
#>
param(
    [int]$Speedup = 3600,         # simulated seconds per wall second for the ride replay
    [switch]$NoReplay,            # don't start the ride replay
    [switch]$NoDrivers,           # don't start the driver simulator
    [switch]$FromBeginning        # rides job reads the Kafka log from earliest (fresh checkpoint needed)
)
# docker writes progress to stderr; PS 5.1 would treat that as fatal under 'Stop', so check exit codes instead
$ErrorActionPreference = 'Continue'
Set-Location (Split-Path $PSScriptRoot -Parent)

function Test-SparkJob([string]$name) {
    # "[s]tream_x" trick: the grep's own command line must not match its own pattern
    $pattern = "[$($name[0])]$($name.Substring(1))"
    $n = docker compose exec -T spark-master sh -c "grep -l '$pattern' /proc/[0-9]*/cmdline 2>/dev/null | wc -l"
    return ([int]("$n".Trim()) -gt 0)
}

if (-not (docker info 2>$null)) { throw 'Docker is not running. Start Docker Desktop first.' }

Write-Host '==> Starting stack' -ForegroundColor Cyan
docker compose up -d --build
if ($LASTEXITCODE) { throw 'docker compose up failed' }
docker compose run --rm tools python /app/scripts/init_lake.py | Out-Null   # bucket must exist for checkpoints
if ($LASTEXITCODE) { throw 'init_lake failed' }

$spark = '/opt/spark/bin/spark-submit', '--master', 'spark://spark-master:7077', '--executor-memory', '1g', '--py-files', '/opt/jobs/common.py'

if (Test-SparkJob 'stream_drivers.py') { Write-Host '==> stream_drivers already running' }
else {
    Write-Host '==> Starting stream_drivers' -ForegroundColor Cyan
    docker compose exec -d spark-master @spark --total-executor-cores 1 /opt/jobs/stream_drivers.py
}

if (Test-SparkJob 'stream_rides.py') { Write-Host '==> stream_rides already running' }
else {
    Write-Host '==> Starting stream_rides' -ForegroundColor Cyan
    $extra = if ($FromBeginning) { @('--from-beginning') } else { @() }
    docker compose exec -d spark-master @spark --total-executor-cores 2 /opt/jobs/stream_rides.py @extra
}

if (-not $NoDrivers) {
    Write-Host '==> Starting driver simulator (background)' -ForegroundColor Cyan
    docker compose run --rm -d tools python /app/scripts/driver_simulator.py --rate 20 | Out-Null
}
if (-not $NoReplay) {
    Write-Host "==> Starting ride replay x$Speedup (background)" -ForegroundColor Cyan
    docker compose run --rm -d tools python /app/scripts/replay_producer.py --speedup $Speedup | Out-Null
}

Write-Host "`nUp. Spark http://localhost:8080 | Grafana http://localhost:3000 | Prometheus http://localhost:9090" -ForegroundColor Green
