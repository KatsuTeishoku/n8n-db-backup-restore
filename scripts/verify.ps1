#!/usr/bin/env pwsh
<#
.SYNOPSIS
    Cross-platform PowerShell 7 verification suite for Project 14 (n8n Automated DB Backups & Restore Test).
#>
[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $ProjectRoot ".env"
if (-not (Test-Path $envFile)) {
    throw ".env not found at $envFile. Run bootstrap first."
}

$cfg = @{}
foreach ($line in Get-Content $envFile) {
    $t = $line.Trim()
    if (-not $t -or $t.StartsWith("#") -or ($t -notmatch "=")) { continue }
    $p = $t.Split("=", 2)
    $cfg[$p[0].Trim()] = $p[1].Trim()
}

$runnerUrl = "http://127.0.0.1:$($cfg['RUNNER_HOST_PORT'])"
$grafanaUrl = "http://127.0.0.1:$($cfg['GRAFANA_HOST_PORT'])"
$n8nUrl = "http://127.0.0.1:$($cfg['N8N_HOST_PORT'])"
$apiToken = $cfg["DBBAK_API_TOKEN"]

$passed = 0
$failed = 0

function Test-Check {
    param(
        [string]$Name,
        [scriptblock]$Action
    )
    try {
        $ok = & $Action
        if ($ok) {
            Write-Output "[PASS] $Name"
            $script:passed++
        } else {
            Write-Output "[FAIL] $Name"
            $script:failed++
        }
    } catch {
        Write-Output "[FAIL] $Name ($($_.Exception.Message))"
        $script:failed++
    }
}

Write-Output "=== Project 14 Live Verification (PowerShell 7) ==="

Test-Check -Name "Backup runner /health HTTP 200" -Action {
    $r = Invoke-RestMethod -Uri "$runnerUrl/health" -TimeoutSec 5
    return ($r.status -eq "ok")
}

Test-Check -Name "Control UI overview API returns KPIs" -Action {
    $r = Invoke-RestMethod -Uri "$runnerUrl/api/overview" -TimeoutSec 5
    return ($r.kpis.active_backups -ge 1)
}

Test-Check -Name "Grafana /api/health HTTP 200" -Action {
    $r = Invoke-RestMethod -Uri "$grafanaUrl/api/health" -TimeoutSec 5
    return ($r.database -eq "ok")
}

Test-Check -Name "n8n /healthz HTTP 200" -Action {
    $r = Invoke-WebRequest -Uri "$n8nUrl/healthz" -TimeoutSec 5
    return ($r.StatusCode -eq 200)
}

Test-Check -Name "WF-01 rejects unauthorized request (HTTP 401)" -Action {
    $resp = Invoke-WebRequest -Method Post -Uri "$n8nUrl/webhook/dbbak-backup" -SkipHttpErrorCheck -TimeoutSec 10
    return ($resp.StatusCode -eq 401)
}

Test-Check -Name "WF-02 rejects SQLi/path-traversal artifact_id (HTTP 400)" -Action {
    $headers = @{ "X-DBBak-Token" = $apiToken }
    $body = @{ artifact_id = "../secret'; DROP TABLE backup_artifacts;--" } | ConvertTo-Json
    $resp = Invoke-WebRequest -Method Post -Uri "$n8nUrl/webhook/dbbak-restore-test" -Headers $headers -ContentType "application/json" -Body $body -SkipHttpErrorCheck -TimeoutSec 10
    return ($resp.StatusCode -eq 400)
}

Test-Check -Name "WF-01 triggers live backup & returns SHA-256" -Action {
    $headers = @{ "X-DBBak-Token" = $apiToken }
    $body = @{ label = "pwsh-verify" } | ConvertTo-Json
    $r = Invoke-RestMethod -Method Post -Uri "$n8nUrl/webhook/dbbak-backup" -Headers $headers -ContentType "application/json" -Body $body -TimeoutSec 30
    return ($r.backup.status -eq "completed" -and $r.backup.sha256.Length -eq 64)
}

Test-Check -Name "WF-02 triggers live pg_restore & verifies 100% parity" -Action {
    $headers = @{ "X-DBBak-Token" = $apiToken }
    $body = @{ artifact_id = "latest" } | ConvertTo-Json
    $r = Invoke-RestMethod -Method Post -Uri "$n8nUrl/webhook/dbbak-restore-test" -Headers $headers -ContentType "application/json" -Body $body -TimeoutSec 60
    return ($r.restore.status -eq "passed" -and $r.restore.hash_parity_ok -eq $true -and $r.restore.rows_verified -eq 13000)
}

Test-Check -Name "WF-03 watchdog returns healthy" -Action {
    $headers = @{ "X-DBBak-Token" = $apiToken }
    $r = Invoke-RestMethod -Method Post -Uri "$n8nUrl/webhook/dbbak-watchdog" -Headers $headers -ContentType "application/json" -Body "{}" -TimeoutSec 15
    return ($r.status -eq "healthy")
}

Write-Output "=== Summary: $passed passed, $failed failed ==="
if ($failed -gt 0) { exit 1 }
