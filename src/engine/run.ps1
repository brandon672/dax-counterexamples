[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RequestPath,
    [Parameter(Mandatory = $true)][string]$ResultPath,
    [string]$DesktopBin = $env:PBI_DESKTOP_BIN
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'model.ps1')
. (Join-Path $PSScriptRoot 'protocol2.ps1')
. (Join-Path $PSScriptRoot 'matrix.ps1')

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
        $command.CommandTimeout = 30
        $command.CommandText = ConvertTo-Json $Document -Depth 20 -Compress
        $null = $command.ExecuteNonQuery()
    } finally { $command.Dispose() }
}

function Get-FormulaCells($Connection, [string]$CaseId, [object[]]$Scopes, $Formula, [string]$Query) {
    $command = $Connection.CreateCommand()
    $reader = $null
    try {
        $command.CommandText = $Query
        $command.CommandTimeout = 30
        $reader = $command.ExecuteReader()
        if (-not $reader.Read()) { throw 'Measure query returned no result row.' }
        for ($i = 0; $i -lt $Scopes.Count; $i++) {
            $value = $reader.GetValue($i)
            if ($value -is [DBNull]) { $value = $null }
            if ($null -ne $value -and ($value -isnot [ValueType] -or $value -is [bool] -or $value -is [datetime] -or
                [double]::IsNaN([double]$value) -or [double]::IsInfinity([double]$value))) {
                throw 'The measure must return a finite number or BLANK().'
            }
            [ordered]@{ case = $CaseId; formula = $Formula.id; scope = $Scopes[$i].id; value = $value }
        }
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
$publicFailure = 'Expected 64-bit Windows PowerShell 5.1, a readable request and a distinct result path.'
try {
    if (-not [Environment]::Is64BitProcess -or $PSVersionTable.PSEdition -ne 'Desktop') {
        throw 'Run this adapter in 64-bit Windows PowerShell 5.1 (powershell.exe).'
    }
    $inputFile = (Get-Item -LiteralPath $RequestPath).FullName
    $outputFile = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ResultPath)
    if ($inputFile -eq $outputFile) { throw 'RequestPath and ResultPath must be distinct.' }
    $request = [IO.File]::ReadAllText($inputFile, $utf8) | ConvertFrom-Json
    if ($request.protocol -in @(3, 4, 5)) {
        $validLayout = if ($request.protocol -eq 3) {
            $request.task.id -eq '07' -and $request.task.measure_table -eq 'Sales'
        } elseif ($request.protocol -eq 4) {
            $request.task.id -eq 'account-balance' -and $request.task.measure_table -eq 'Balances'
        } else {
            $request.task.id -cmatch '^cross-model-(0[1-9]|10)$' -and
                $null -ne $request.task.schema.E.Entity -and $null -ne $request.task.schema.D.Date
        }
        if (-not $validLayout -or $null -eq $request.case.tables -or [string]::IsNullOrWhiteSpace($request.reference)) {
            throw 'Invalid matrix request.'
        }
    } else {
        if (-not $request.formulas.Count) { throw 'Expected a nonempty formula list.' }
        if ($request.protocol -eq 1 -and $request.cases.Count) {
            $tasks = foreach ($group in ($request.cases | Group-Object task)) {
                [pscustomobject]@{id = $group.Name; cases = $group.Group}
            }
        } elseif ($request.protocol -eq 2 -and $request.tasks.Count) {
            $tasks = $request.tasks
        } else { throw 'Expected protocol 1 with cases, or protocol 2 with tasks.' }
        $taskIds = @($tasks | ForEach-Object { $_.id })
        if (@($request.formulas | Where-Object { $_.task -notin $taskIds }).Count) {
            $publicFailure = 'A formula refers to a task outside the request.'
            throw $publicFailure
        }
    }
    $publicFailure = 'Cannot start the private Power BI Desktop engine. Check PBI_DESKTOP_BIN and write access to the project directory.'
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
    if ($request.protocol -in @(3, 4, 5)) {
        $publicFailure = 'Cannot build the matrix model or read the private Power BI engine.'
        $result = Invoke-MatrixRun $request $admin $port $binary.VersionInfo.ProductVersion
        $publicFailure = 'Cannot write the matrix recording at the requested destination.'
        [IO.File]::WriteAllText($outputFile, (ConvertTo-Json $result -Depth 8), $utf8)
        return
    }
    $cells = New-Object 'System.Collections.Generic.List[object]'
    $issues = New-Object 'System.Collections.Generic.List[object]'
    $publicFailure = 'Invalid fixture, scope or relationship, or the private Tabular engine became unavailable.'
    foreach ($task in $tasks) {
        $matching = @($request.formulas | Where-Object task -eq $task.id)
        if (-not $matching.Count) { throw "No formula for task '$($task.id)'." }
        foreach ($case in $task.cases) {
            if (-not $case.scopes.Count) { throw 'Each case requires at least one scope.' }
            $catalog = 'Fixture' + [guid]::NewGuid().ToString('N')
            if ($request.protocol -eq 2) {
                $model = New-ProtocolTwoModel $task $case
                $homeTable = $task.measure_table
            } else {
                if ($null -eq $case.rows) { throw 'Protocol 1 case requires rows.' }
                $model = New-ScenarioModel $case
                $homeTable = if ($case.task -eq 'customers') { 'Sales' } else { 'Payments' }
            }
            $homeDefinition = $model.tables | Where-Object { $_.name -eq $homeTable }
            if (-not $homeDefinition) {throw 'Measure table not found in the fixture schema.'}
            $parts = @(for ($i = 0; $i -lt $case.scopes.Count; $i++) {
                $scope = $case.scopes[$i]
                $expr = if ($request.protocol -eq 2) {Get-ProtocolTwoScope $task $scope} else {Get-ScopeExpression $scope $case.task}
                '"v' + $i + '",' + $expr
            })
            $query = 'EVALUATE ROW(' + ($parts -join ',') + ')'
            $database = @{ name = $catalog; compatibilityLevel = 1500; model = $model }
            Invoke-Tmsl $admin @{ create = @{ database = $database } }
            Invoke-Tmsl $admin @{ refresh = @{ type = 'full'; objects = @(@{database = $catalog}) } }
            try {
                foreach ($formula in $matching) {
                    try {
                        if ([string]::IsNullOrWhiteSpace($formula.expression) -or $formula.expression.Length -gt 65536) {
                            throw 'The measure expression length is invalid.'
                        }
                        $homeDefinition.measures = @(@{ name = 'Candidate'; expression = [string]$formula.expression })
                        Invoke-Tmsl $admin @{createOrReplace = @{object = @{database = $catalog; table = $homeTable}; table = $homeDefinition}}
                    } catch {
                        if ($process.HasExited) { throw 'Private engine terminated.' }
                        $diagnostic = Get-PublicDaxError $_.Exception
                        if ($request.protocol -eq 1) {
                            $publicFailure = "Case '$($case.id)', formula '$($formula.id)': $diagnostic"
                            throw $publicFailure
                        }
                        $issues.Add([ordered]@{case = $case.id; formula = $formula.id; message = $diagnostic})
                        continue
                    }
                    # A connection failure is an infrastructure error, not a failing measure.
                    $querySession = Open-TabularConnection $port $catalog
                    try {
                        try {
                            $observed = @(Get-FormulaCells $querySession $case.id $case.scopes $formula $query)
                            foreach ($cell in $observed) { $cells.Add($cell) }
                        } catch {
                            if ($process.HasExited) { throw 'Private engine terminated.' }
                            $diagnostic = Get-PublicDaxError $_.Exception
                            if ($request.protocol -eq 1) {
                                $publicFailure = "Case '$($case.id)', formula '$($formula.id)': $diagnostic"
                                throw $publicFailure
                            }
                            if (Test-CandidateDefinitionError $querySession) {
                                $issues.Add([ordered]@{case = $case.id; formula = $formula.id; message = $diagnostic})
                                continue
                            }
                            if ($case.scopes.Count -eq 1) {
                                $issues.Add([ordered]@{case = $case.id; formula = $formula.id; scope = $case.scopes[0].id; message = $diagnostic})
                                continue
                            }
                            # A failing expression in one column can abort the whole ROW().
                            # Recompute each column before claiming its context also failed.
                            for ($i = 0; $i -lt $case.scopes.Count; $i++) {
                                $scope = $case.scopes[$i]
                                $singleQuery = 'EVALUATE ROW(' + $parts[$i] + ')'
                                try {
                                    $cell = Get-FormulaCells $querySession $case.id @($scope) $formula $singleQuery
                                    $cells.Add($cell)
                                } catch {
                                    if ($process.HasExited) { throw 'Private engine terminated.' }
                                    $scopeError = Get-PublicDaxError $_.Exception
                                    $issues.Add([ordered]@{case = $case.id; formula = $formula.id; scope = $scope.id; message = $scopeError})
                                }
                            }
                        }
                    } finally {
                        $querySession.Dispose()
                    }
                }
            } finally { Invoke-Tmsl $admin @{ delete = @{ object = @{ database = $catalog } } } }
        }
    }
    $result = [ordered]@{
        engine = 'Microsoft Power BI Desktop Tabular (msmdsrv)'
        version = $binary.VersionInfo.ProductVersion
        cells = $cells.ToArray()
    }
    if ($request.protocol -eq 2) { $result.errors = $issues.ToArray() }
    $publicFailure = 'Cannot write the result file at the requested destination.'
    [IO.File]::WriteAllText($outputFile, (ConvertTo-Json $result -Depth 8), $utf8)
} catch {
    [Console]::Error.WriteLine("DAX engine: $publicFailure")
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
