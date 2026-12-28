#!/usr/bin/env pwsh
<#
.SYNOPSIS
    Bootstraps Project 14 (n8n Automated Database Backups & Restore Test) on Windows 11 + Docker Desktop or Linux PowerShell 7.
#>
[CmdletBinding()]
param(
    [ValidateSet("standalone", "attach")]
    [string]$Mode = "standalone"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Push-Location $ProjectRoot

function Get-RandomHex {
    param([int]$ByteLength = 24)
    $bytes = [byte[]]::new($ByteLength)
    [System.Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
    return ([System.BitConverter]::ToString($bytes) -replace "-", "").ToLowerInvariant()
}

try {
    Write-Output "[bootstrap.ps1] Project 14: n8n Automated Database Backups & Restore Test (mode=$Mode)"

    $envFile = Join-Path $ProjectRoot ".env"
    if (-not (Test-Path $envFile)) {
        Write-Output "[bootstrap.ps1] Generating .env with cryptographically random secrets..."
        $envLines = @(
            "PROJECT_VERSION=1.0.0",
            "TZ=Asia/Manila",
            "SOURCE_PG_DB=app_prod",
            "SOURCE_PG_USER=app_reader",
            "SOURCE_PG_PASSWORD=$(Get-RandomHex -ByteLength 20)",
            "RESTORE_PG_DB=restore_admin",
            "RESTORE_PG_USER=restore_tester",
            "RESTORE_PG_PASSWORD=$(Get-RandomHex -ByteLength 20)",
            "META_PG_DB=dbbak_meta",
            "META_PG_USER=dbbak_admin",
            "META_PG_PASSWORD=$(Get-RandomHex -ByteLength 20)",
            "GRAFANA_HOST_PORT=3006",
            "GRAFANA_ADMIN_USER=admin",
            "GRAFANA_ADMIN_PASSWORD=$(Get-RandomHex -ByteLength 16)",
            "RUNNER_HOST_PORT=8104",
            "DBBAK_HMAC_SECRET=$(Get-RandomHex -ByteLength 32)",
            "DBBAK_API_TOKEN=$(Get-RandomHex -ByteLength 24)",
            "N8N_HOST_PORT=5684",
            "N8N_ENCRYPTION_KEY=$(Get-RandomHex -ByteLength 24)",
            "N8N_OWNER_EMAIL=admin@dbbak.local",
            "N8N_OWNER_PASSWORD=DbBak!$(Get-RandomHex -ByteLength 10)",
            "N8N_WEBHOOK_BASE=http://127.0.0.1:5684",
            "N8N_CONTAINER=dbbak-n8n",
            "GFS_KEEP_DAILY=7",
            "GFS_KEEP_WEEKLY=4",
            "GFS_KEEP_MONTHLY=3",
            "RPO_MAX_AGE_MINUTES=1440",
            "RESTORE_TEST_MAX_AGE_MINUTES=10080"
        )
        Set-Content -Path $envFile -Value $envLines -Encoding utf8
    }

    $cfg = @{}
    foreach ($line in Get-Content $envFile) {
        $trimmed = $line.Trim()
        if (-not $trimmed -or $trimmed.StartsWith("#") -or ($trimmed -notmatch "=")) { continue }
        $parts = $trimmed.Split("=", 2)
        $cfg[$parts[0].Trim()] = $parts[1].Trim()
    }

    if ($Mode -eq "standalone") {
        & docker compose --profile standalone up -d --build
    } else {
        & docker compose up -d --build
    }
    if ($LASTEXITCODE -ne 0) { throw "docker compose up failed with exit code $LASTEXITCODE" }

    $runnerPort = $cfg["RUNNER_HOST_PORT"]
    $grafanaPort = $cfg["GRAFANA_HOST_PORT"]
    $n8nPort = $cfg["N8N_HOST_PORT"]
    $n8nContainer = if ($Mode -eq "standalone") { $cfg["N8N_CONTAINER"] } else { "n8n" }

    Write-Output "[bootstrap.ps1] Waiting for backup-runner, Grafana, and n8n..."
    for ($i = 0; $i -lt 45; $i++) {
        try {
            $h1 = Invoke-RestMethod -Uri "http://127.0.0.1:$runnerPort/health" -TimeoutSec 2
            $h2 = Invoke-RestMethod -Uri "http://127.0.0.1:$grafanaPort/api/health" -TimeoutSec 2
            if ($h1.status -eq "ok" -and $h2.database -eq "ok") { break }
        } catch {
            Start-Sleep -Seconds 2
        }
    }

    if ($Mode -eq "standalone") {
        for ($i = 0; $i -lt 45; $i++) {
            try {
                $null = Invoke-WebRequest -Uri "http://127.0.0.1:$n8nPort/healthz/readiness" -TimeoutSec 2
                break
            } catch {
                Start-Sleep -Seconds 2
            }
        }
        $ownerBody = @{
            email = $cfg["N8N_OWNER_EMAIL"]
            firstName = "Jhaycee"
            lastName = "Acain"
            password = $cfg["N8N_OWNER_PASSWORD"]
        } | ConvertTo-Json
        try {
            $null = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:$n8nPort/rest/owner/setup" -ContentType "application/json" -Body $ownerBody
        } catch {
            Write-Verbose "Owner already initialized."
        }
    }

    $wfFiles = @(
        "workflows/01-scheduled-backup-and-retention.json",
        "workflows/02-scheduled-restore-test.json",
        "workflows/03-backup-watchdog.json"
    )
    foreach ($wf in $wfFiles) {
        $base = Split-Path -Leaf $wf
        $dest = $n8nContainer + ":/tmp/" + $base
        & docker cp $wf $dest
        & docker exec -u root $n8nContainer chown node "/tmp/$base"
        & docker exec -u node $n8nContainer n8n import:workflow --input="/tmp/$base"
        & docker exec -u node $n8nContainer rm -f "/tmp/$base"
    }
    foreach ($wfId in @("dbbak-wf-01", "dbbak-wf-02", "dbbak-wf-03")) {
        & docker exec -u node $n8nContainer n8n publish:workflow --id=$wfId 2>$null
    }
    & docker restart $n8nContainer | Out-Null

    Write-Output "[bootstrap.ps1] Stack ready!"
    Write-Output "  - Control UI : http://127.0.0.1:$runnerPort"
    Write-Output "  - Grafana    : http://127.0.0.1:$grafanaPort/d/dbbak-overview"
    Write-Output "  - n8n UI     : http://127.0.0.1:$n8nPort"
} finally {
    Pop-Location
}
