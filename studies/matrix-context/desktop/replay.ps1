# Run in Windows PowerShell with the packaged Matrix.pbix open in Power BI Desktop.
param(
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [int]$DesktopProcessId
)
$ErrorActionPreference = 'Stop'

$output = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
if (Test-Path -LiteralPath $output) { throw 'Choose a new output directory for this replay.' }

if ($DesktopProcessId) {
    $desktop = Get-Process -Id $DesktopProcessId
} else {
    $candidates = @(Get-Process -Name PBIDesktop -ErrorAction SilentlyContinue | Where-Object {
        $_.MainWindowTitle -eq 'Matrix' -or $_.MainWindowTitle -like 'Matrix - *'
    })
    if ($candidates.Count -ne 1) {
        throw 'Open Matrix.pbix, or supply its Power BI Desktop process ID with -DesktopProcessId.'
    }
    $desktop = $candidates[0]
}
if ($desktop.ProcessName -ne 'PBIDesktop') { throw 'The process must be Power BI Desktop.' }
$engine = @(Get-CimInstance Win32_Process -Filter "Name='msmdsrv.exe' AND ParentProcessId=$($desktop.Id)")
if ($engine.Count -ne 1 -or $engine[0].CommandLine -notmatch '(?:^|\s)-s\s+"([^"]+)"') {
    throw 'Cannot locate the local model owned by this Desktop process.'
}
$dataDirectory = $Matches[1]
$portFile = Join-Path $dataDirectory 'msmdsrv.port.txt'
$port = [int]((Get-Content -LiteralPath $portFile -Raw -Encoding Unicode).Trim([char]0).Trim())
$bin = Split-Path -Parent $desktop.Path
[void][Reflection.Assembly]::LoadFrom((Join-Path $bin 'Microsoft.PowerBI.AdomdClient.dll'))

$connection = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection
$connection.ConnectionString = "Data Source=localhost:$port;Connect Timeout=10"
$results = @{}
try {
    $connection.Open()
    foreach ($axis in 'fact', 'dimension') {
        $command = $connection.CreateCommand()
        $command.CommandText = [IO.File]::ReadAllText((Join-Path $PSScriptRoot "$axis.dax"))
        $reader = $null
        try {
            $reader = $command.ExecuteReader()
            $rows = @()
            while ($reader.Read()) {
                $row = [ordered]@{}
                for ($i = 0; $i -lt $reader.FieldCount; $i++) {
                    $value = $reader.GetValue($i)
                    if ($value -is [DBNull]) { $value = $null }
                    elseif ($value -is [DateTime]) { $value = $value.ToString('yyyy-MM-dd') }
                    $row[$reader.GetName($i)] = $value
                }
                $rows += ,$row
            }
            $results[$axis] = $rows
        } finally {
            if ($reader) { $reader.Dispose() }
            $command.Dispose()
        }
    }
} finally {
    $connection.Dispose()
}
$parent = [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($output)).FullName
$staging = Join-Path $parent ('.matrix-replay-' + [guid]::NewGuid())
$null = [IO.Directory]::CreateDirectory($staging)
try {
    foreach ($axis in 'fact', 'dimension') {
        $file = Join-Path $staging "$axis.json"
        [IO.File]::WriteAllText($file, (ConvertTo-Json -InputObject $results[$axis] -Depth 5),
                               [Text.UTF8Encoding]::new($false))
    }
    # A rename publishes both files together and fails if another replay claimed this name.
    [IO.Directory]::Move($staging, $output)
} finally {
    if ([IO.Directory]::Exists($staging)) {
        foreach ($axis in 'fact', 'dimension') { [IO.File]::Delete((Join-Path $staging "$axis.json")) }
        [IO.Directory]::Delete($staging, $false)
    }
}
Write-Output "Saved both visual query results in $output"
