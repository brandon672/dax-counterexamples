[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RequestPath,
    [Parameter(Mandatory = $true)][string]$ResultPath,
    [string]$DesktopBin = $env:PBI_DESKTOP_BIN
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'engine/model.ps1')

function Find-DesktopBin([string]$Override) {
    if ($Override) {
        $candidates = @($Override)
    } else {
        $candidates = @((Join-Path $env:ProgramFiles 'Microsoft Power BI Desktop/bin'))
        $command = Get-Command 'PBIDesktop.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($command) { $candidates += Split-Path $command.Source }
        $locations = @("$env:ProgramData/Microsoft/Windows/Start Menu/Programs", "$env:APPDATA/Microsoft/Windows/Start Menu/Programs")
        $shortcuts = Get-ChildItem -Path $locations -Filter '*Power BI*.lnk' -File -Recurse -ErrorAction SilentlyContinue
        if ($shortcuts) {
            $shell = New-Object -ComObject WScript.Shell
            foreach ($shortcut in $shortcuts) {
                $target = $shell.CreateShortcut($shortcut.FullName).TargetPath
                if ($target -and [IO.Path]::GetFileName($target) -eq 'PBIDesktop.exe') { $candidates += Split-Path $target }
            }
        }
        if (Get-Command Get-AppxPackage -ErrorAction SilentlyContinue) {
            foreach ($pkg in (Get-AppxPackage '*PowerBIDesktop*' -ErrorAction SilentlyContinue)) {
                if ($pkg.InstallLocation) { $candidates += Join-Path $pkg.InstallLocation 'bin' }
            }
        }
    }
    foreach ($candidate in $candidates) {
        if ([IO.File]::Exists((Join-Path $candidate 'msmdsrv.exe')) -and
            [IO.File]::Exists((Join-Path $candidate 'Microsoft.PowerBI.AdomdClient.dll'))) {
            return [IO.Path]::GetFullPath($candidate)
        }
    }
    throw 'Set PBI_DESKTOP_BIN to the Power BI Desktop bin directory containing msmdsrv.exe and Microsoft.PowerBI.AdomdClient.dll.'
}

function Open-TabularConnection([int]$Port, [string]$Catalog) {
    $connection = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection
    $connection.ConnectionString = "Data Source=localhost:$Port;Connect Timeout=10;Initial Catalog=$Catalog"
    try { $connection.Open() }
    catch { $connection.Dispose(); throw }
    return $connection
}

function Invoke-Tmsl($Connection, $Document) {
    $command = $Connection.CreateCommand()
    try {
        $command.CommandText = ConvertTo-Json $Document -Depth 20 -Compress
        $null = $command.ExecuteNonQuery()
    } finally { $command.Dispose() }
}

function Get-FormulaCells($Connection, $Case, $Formula) {
    $table = if ($Case.task -eq 'customers') { 'Sales' } else { 'Payments' }
    $parts = for ($i = 0; $i -lt $Case.scopes.Count; $i++) {
        '"v' + $i + '",' + (Get-ScopeExpression $Case.scopes[$i] $Case.task)
    }
    $command = $Connection.CreateCommand()
    $reader = $null
    try {
        $command.CommandText = "DEFINE MEASURE '$table'[Candidate] = " + $Formula.expression + "`nEVALUATE ROW(" + ($parts -join ',') + ')'
        $reader = $command.ExecuteReader()
        if (-not $reader.Read()) { throw 'Measure query returned no result row.' }
        for ($i = 0; $i -lt $Case.scopes.Count; $i++) {
            $value = $reader.GetValue($i)
            if ($value -is [DBNull]) { $value = $null }
            if ($null -ne $value -and ($value -isnot [ValueType] -or $value -is [bool] -or $value -is [datetime])) {
                throw 'The measure must return a number or BLANK().'
            }
            [ordered]@{ case = $Case.id; formula = $Formula.id; scope = $Case.scopes[$i].id; value = $value }
        }
    } catch {
        throw "Case '$($Case.id)', formula '$($Formula.id)': $($_.Exception.GetBaseException().Message)"
    } finally {
        if ($null -ne $reader) { $reader.Dispose() }
        $command.Dispose()
    }
}

$utf8 = New-Object Text.UTF8Encoding($false)
$process = $null
$admin = $null
$runRoot = $null
$runName = '.dax-run-' + [guid]::NewGuid().ToString('N')
try {
    if (-not [Environment]::Is64BitProcess -or $PSVersionTable.PSEdition -ne 'Desktop') {
        throw 'Run this adapter in 64-bit Windows PowerShell 5.1 (powershell.exe).'
    }
    $inputFile = (Get-Item -LiteralPath $RequestPath).FullName
    $outputFile = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ResultPath)
    if ($inputFile -eq $outputFile) { throw 'RequestPath and ResultPath must be distinct.' }
    $request = [IO.File]::ReadAllText($inputFile, $utf8) | ConvertFrom-Json
    if ($request.protocol -ne 1 -or -not $request.cases.Count -or -not $request.formulas.Count) {
        throw 'Expected protocol 1 with nonempty cases and formulas.'
    }
    $bin = Find-DesktopBin $DesktopBin
    [void][Reflection.Assembly]::LoadFrom((Join-Path $bin 'Microsoft.PowerBI.AdomdClient.dll'))
    $binary = Get-Item -LiteralPath (Join-Path $bin 'msmdsrv.exe')
    # The model, ephemeral port file and logs all belong to this one run.
    $runRoot = (New-Item -ItemType Directory -Path (Join-Path $PSScriptRoot $runName)).FullName
    $dir = [System.Security.SecurityElement]::Escape($runRoot)
    $settings = @"
<ConfigurationSettings>
  <DeploymentMode>1</DeploymentMode><Port>0</Port><PrivateProcess>$PID</PrivateProcess><InstanceVisible>0</InstanceVisible>
  <Network><ListenOnlyOnLocalConnections>1</ListenOnlyOnLocalConnections></Network>
  <DataDir>$dir</DataDir><TempDir>$dir</TempDir><LogDir>$dir</LogDir><BackupDir>$dir</BackupDir>
</ConfigurationSettings>
"@
    [IO.File]::WriteAllText((Join-Path $runRoot 'msmdsrv.ini'), $settings, $utf8)
    $arguments = @('-c','-n', [guid]::NewGuid().ToString(), '-s', ('"' + $runRoot + '"'))
    $process = Start-Process -FilePath $binary.FullName -ArgumentList $arguments -WorkingDirectory $runRoot -WindowStyle Hidden -PassThru
    $portFile = Join-Path $runRoot 'msmdsrv.port.txt'
    $deadline = [datetime]::UtcNow.AddSeconds(40)
    $port = 0
    while ([datetime]::UtcNow -lt $deadline -and -not $process.HasExited) {
        if ([IO.File]::Exists($portFile)) {
            # Desktop writes the port as UTF-16 little endian, without a BOM in some builds.
            $portText = [IO.File]::ReadAllText($portFile, [Text.Encoding]::Unicode).Trim()
            if ([int]::TryParse($portText, [ref]$port) -and $port -gt 0) { break }
        }
        Start-Sleep -Milliseconds 150
    }
    if ($port -le 0 -or $process.HasExited) { throw 'Private Power BI Desktop Tabular engine failed to start.' }
    $admin = Open-TabularConnection $port ''
    $cells = New-Object 'System.Collections.Generic.List[object]'
    foreach ($case in $request.cases) {
        if (-not $case.scopes.Count -or $null -eq $case.rows) {throw "Case '$($case.id)' requires rows and at least one scope."}
        $matching = @($request.formulas | Where-Object task -eq $case.task)
        if (-not $matching.Count) {throw "No formula for task '$($case.task)'."}
        $catalog = 'Fixture' + [guid]::NewGuid().ToString('N')
        try {
            $database = @{ name = $catalog; compatibilityLevel = 1500; model = (New-ScenarioModel $case) }
            Invoke-Tmsl $admin @{ create = @{ database = $database } }
            Invoke-Tmsl $admin @{ refresh = @{ type = 'full'; objects = @(@{database = $catalog}) } }
            $querySession = Open-TabularConnection $port $catalog
            try {
                foreach ($formula in $matching) {
                    foreach ($cell in (Get-FormulaCells $querySession $case $formula)) { $cells.Add($cell) }
                }
            } finally { $querySession.Dispose() }
            Invoke-Tmsl $admin @{ delete = @{ object = @{ database = $catalog } } }
        } catch {
            throw "Case '$($case.id)': $($_.Exception.Message)"
        }
    }
    $result = [ordered]@{
        engine = 'Microsoft Power BI Desktop Tabular (msmdsrv)'
        version = $binary.VersionInfo.ProductVersion
        cells = $cells.ToArray()
    }
    [IO.File]::WriteAllText($outputFile, (ConvertTo-Json $result -Depth 8), $utf8)
} catch {
    [Console]::Error.WriteLine("engine.ps1: $($_.Exception.Message)")
    exit 1
} finally {
    if ($null -ne $admin) { $admin.Dispose() }
    if ($null -ne $process) {
        try {
            if (-not $process.HasExited) { $process.Kill(); $process.WaitForExit() }
        } finally { $process.Dispose() }
    }
    if ($null -ne $runRoot -and (Test-Path -LiteralPath $runRoot)) {
        $created = Get-Item -LiteralPath $runRoot
        if ($created.Parent.FullName -eq [IO.Path]::GetFullPath($PSScriptRoot) -and $created.Name -eq $runName) {
            Remove-Item -LiteralPath $created.FullName -Recurse -Force
        }
    }
}
