[CmdletBinding()]
param([switch]$IncludeIntegration)

$repo = Split-Path -Parent $PSScriptRoot
$reportDirectory = Join-Path $repo 'docs/test/test_auto_report'
$started = Get-Date
$reportFile = Join-Path $reportDirectory ('test-report-{0:yyyyMMdd-HHmmss-fff}-{1}.html' -f $started, $PID)
$results = [System.Collections.Generic.List[object]]::new()

function Invoke-Check {
    param(
        [string]$Name,
        [scriptblock]$Command,
        [ValidateSet('none', 'python', 'node')][string]$Format = 'none'
    )

    Write-Host "Running $Name"
    $timer = [System.Diagnostics.Stopwatch]::StartNew()
    $lines = [System.Collections.Generic.List[string]]::new()
    try {
        & $Command 2>&1 | ForEach-Object {
            $line = $_.ToString()
            $lines.Add($line)
            Write-Host $line
        }
        $code = $LASTEXITCODE
    } catch {
        $lines.Add($_.Exception.Message)
        Write-Host $_.Exception.Message
        $code = 1
    }
    $timer.Stop()
    $log = $lines -join "`n"
    $total = $passed = $failed = $skipped = '—'
    if ($Format -eq 'python' -and $log -match '(?m)^Ran (\d+) tests? in ') {
        $total = [int]$Matches[1]
        $failed = 0
        $skipped = 0
        if ($log -match '(?m)^(?:OK|FAILED) \(([^)]+)\)') {
            $summary = $Matches[1]
            foreach ($item in [regex]::Matches($summary, '(failures|errors|unexpected successes|skipped|expected failures)=(\d+)')) {
                if ($item.Groups[1].Value -in 'skipped', 'expected failures') {
                    $skipped += [int]$item.Groups[2].Value
                } else {
                    $failed += [int]$item.Groups[2].Value
                }
            }
        }
        $passed = $total - $failed - $skipped
    }
    if ($Format -eq 'node' -and $log -match '(?m)^# tests\s+(\d+)') {
        $total = [int]$Matches[1]
        if ($log -match '(?m)^# pass\s+(\d+)') { $passed = [int]$Matches[1] }
        if ($log -match '(?m)^# fail\s+(\d+)') { $failed = [int]$Matches[1] }
        if ($log -match '(?m)^# skipped\s+(\d+)') { $skipped = [int]$Matches[1] }
    }
    $status = if ($code -ne 0 -or $total -eq 0) { 'FAIL' } elseif ($skipped -is [int] -and $skipped -gt 0) { 'PARTIAL' } else { 'PASS' }
    $result = [pscustomobject]@{
        Name = $Name
        Status = $status
        Total = $total
        Passed = $passed
        Failed = $failed
        Skipped = $skipped
        ExitCode = $code
        Seconds = [math]::Round($timer.Elapsed.TotalSeconds, 2)
        Log = $log
        Format = $Format
    }
    $results.Add($result)
    return $result
}

function Add-NotRun {
    param([string]$Name, [string]$Reason)
    $results.Add([pscustomobject]@{
        Name = $Name; Status = 'NOT RUN'; Total = '—'; Passed = '—'
        Failed = '—'; Skipped = '—'; ExitCode = '—'; Seconds = '—'; Log = $Reason
    })
}

function ConvertTo-HtmlText {
    param($Value)
    [System.Net.WebUtility]::HtmlEncode([string]$Value)
}

Push-Location $repo
try {
    $null = Invoke-Check 'Backend unit tests' -Format python -Command {
        Push-Location backend
        $previousKey = $env:JWT_SECRET_KEY
        try {
            if (-not (Test-Path -LiteralPath './.venv/Scripts/python.exe')) {
                throw 'Backend virtual environment missing. See docs/test/RUN-AUTO-TEST.md.'
            }
            $env:JWT_SECRET_KEY = 'local-unit-test-key-at-least-32-bytes'
            & './.venv/Scripts/python.exe' -m unittest discover -s tests/unit -v
        } finally {
            if ($null -eq $previousKey) {
                Remove-Item Env:JWT_SECRET_KEY -ErrorAction SilentlyContinue
            } else {
                $env:JWT_SECRET_KEY = $previousKey
            }
            Pop-Location
        }
    }
    $null = Invoke-Check 'Frontend unit tests' -Format node -Command {
        $npm = Get-Command npm.cmd -ErrorAction Stop
        & $npm.Source --prefix frontend test -- --test-reporter=tap
    }
    $null = Invoke-Check 'Frontend build' -Command {
        $npm = Get-Command npm.cmd -ErrorAction Stop
        & $npm.Source --prefix frontend run build
    }
    if ($IncludeIntegration) {
        $docker = Invoke-Check 'Docker Compose startup' -Command {
            $command = Get-Command docker -ErrorAction Stop
            & $command.Source compose up --build -d --wait --wait-timeout 90
        }
        if ($docker.Status -eq 'PASS') {
            $null = Invoke-Check 'Password API integration' -Format python -Command {
                docker compose exec -T api python -m unittest -v tests.test_change_password
            }
            $null = Invoke-Check 'File API integration' -Format python -Command {
                docker compose exec -T api python -m unittest -v tests.test_file_api
            }
        } else {
            Add-NotRun 'Password API integration' 'Docker Compose startup failed.'
            Add-NotRun 'File API integration' 'Docker Compose startup failed.'
        }
    } else {
        Add-NotRun 'API integration tests' 'Run with -IncludeIntegration to start Docker Compose and run both suites.'
    }
} finally {
    Pop-Location
    $null = New-Item -ItemType Directory -Path $reportDirectory -Force -ErrorAction Stop
    $rows = foreach ($result in $results) {
        $cells = foreach ($value in @($result.Name, $result.Status, $result.Total, $result.Passed,
                $result.Failed, $result.Skipped, $result.ExitCode, $result.Seconds)) {
            '<td>' + (ConvertTo-HtmlText $value) + '</td>'
        }
        '<tr>' + ($cells -join '') + '</tr>'
    }
    $logs = foreach ($result in $results) {
        '<details><summary>' + (ConvertTo-HtmlText $result.Name) +
            '</summary><pre>' + (ConvertTo-HtmlText $result.Log) + '</pre></details>'
    }
    $timestamp = $started.ToString('yyyy-MM-dd HH:mm:ss zzz')
    @"
<!doctype html>
<html lang="vi">
<meta charset="utf-8">
<title>Báo cáo kiểm thử Data Cleaner</title>
<style>
body { font: 16px system-ui, sans-serif; margin: 40px auto; padding: 0 20px; max-width: 1060px; color: #182233; }
table { border-collapse: collapse; width: 100%; }
th, td { padding: 10px; border: 1px solid #d0d8e2; text-align: center; }
th { background: #eef3f8; }
th:first-child, td:first-child { text-align: left; }
details { margin: 12px 0; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; background: #f5f7fa; padding: 12px; }
</style>
<h1>Báo cáo kiểm thử Data Cleaner</h1>
<p>Bắt đầu lúc $timestamp</p>
<table>
<thead><tr><th>Bước</th><th>Trạng thái</th><th>Tổng ca</th><th>Đạt</th><th>Lỗi</th><th>Bỏ qua</th><th>Mã thoát</th><th>Giây</th></tr></thead>
<tbody>$($rows -join "`n")</tbody>
</table>
<h2>Nhật ký từng bước</h2>
$($logs -join "`n")
</html>
"@ | Set-Content -LiteralPath $reportFile -Encoding UTF8 -ErrorAction Stop
    Write-Host "Report saved: $reportFile"
    $excelFile = [System.IO.Path]::ChangeExtension($reportFile, '.xlsx')
    $reportPython = Join-Path $repo 'backend/.venv/Scripts/python.exe'
    if (-not (Test-Path -LiteralPath $reportPython)) {
        $reportPython = (Get-Command python -ErrorAction Stop).Source
    }
    @{ started = $timestamp; steps = $results.ToArray() } | ConvertTo-Json -Depth 4 -Compress |
        & $reportPython (Join-Path $PSScriptRoot 'write-test-workbook.py') $excelFile
    if ($LASTEXITCODE -ne 0) { throw 'Could not write the Excel report. The HTML report is available.' }
    Write-Host "Excel report saved: $excelFile"
}

if ($results.Status -contains 'FAIL') { exit 1 }
exit 0
