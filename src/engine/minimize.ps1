[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$RunRoot)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'model.ps1')
. (Join-Path $PSScriptRoot 'protocol2.ps1')
. (Join-Path $PSScriptRoot 'matrix.ps1')

function Get-DesktopBin {
    if ($env:PBI_DESKTOP_BIN) { $dirs = @($env:PBI_DESKTOP_BIN) }
    else {
        $dirs = @((Join-Path $env:ProgramFiles 'Microsoft Power BI Desktop/bin'))
        $exe = Get-Command PBIDesktop.exe -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($exe) { $dirs += Split-Path $exe.Source }
        $menus = @("$env:ProgramData/Microsoft/Windows/Start Menu/Programs", "$env:APPDATA/Microsoft/Windows/Start Menu/Programs")
        $links = Get-ChildItem -Path $menus -Filter '*Power BI*.lnk' -File -Recurse -ErrorAction SilentlyContinue
        if ($links) {
            $wsh = New-Object -ComObject WScript.Shell
            foreach ($link in $links) {
                $path = $wsh.CreateShortcut($link.FullName).TargetPath
                if ([IO.Path]::GetFileName($path) -eq 'PBIDesktop.exe') { $dirs += Split-Path $path }
            }
        }
        if (Get-Command Get-AppxPackage -ErrorAction SilentlyContinue) {
            foreach ($pkg in (Get-AppxPackage '*PowerBIDesktop*' -ErrorAction SilentlyContinue)) {
                if ($pkg.InstallLocation) { $dirs += Join-Path $pkg.InstallLocation 'bin' }
            }
        }
    }
    foreach ($dir in $dirs) {
        if ([IO.File]::Exists((Join-Path $dir 'msmdsrv.exe')) -and
            [IO.File]::Exists((Join-Path $dir 'Microsoft.PowerBI.AdomdClient.dll'))) { return $dir }
    }
    throw 'Set PBI_DESKTOP_BIN to the bin folder of a local Power BI Desktop installation.'
}

function Open-Catalog([int]$Port, [string]$Catalog) {
    $conn = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection
    $conn.ConnectionString = "Data Source=localhost:$Port;Connect Timeout=10;Initial Catalog=$Catalog"
    try { $conn.Open() } catch { $conn.Dispose(); throw }
    return $conn
}

function Send-Tmsl($Admin, $Command) {
    $cmd = $Admin.CreateCommand()
    try {
        $cmd.CommandTimeout = 45
        $cmd.CommandText = ConvertTo-Json $Command -Depth 30 -Compress
        $null = $cmd.ExecuteNonQuery()
    } finally { $cmd.Dispose() }
}

function Send-Message($Message) {
    [Console]::Out.WriteLine((ConvertTo-Json $Message -Depth 20 -Compress))
    [Console]::Out.Flush()
}

function Add-ExternalMeasures($Model, $Request) {
    # Model measures preserve context transition inside iterators. Only the
    # name and DAX body enter TMSL, never partitions or connection metadata.
    if ($Request.protocol -ne 5 -or $Request.task.id -cne 'context-external' -or
        $null -ne $Request.reference -or $Request.task.measures -isnot [array]) {
        throw 'Invalid external measure request.'
    }
    $names = @{Candidate=$true}
    foreach ($entry in $Request.task.measures) {
        $owner = $Model.tables | Where-Object name -ceq $entry.table
        if (-not $owner -or $entry.name -isnot [string] -or [string]::IsNullOrWhiteSpace($entry.name) -or
            $names.ContainsKey($entry.name) -or $entry.expression -isnot [string] -or
            [string]::IsNullOrWhiteSpace($entry.expression) -or $entry.expression.Length -gt 65536) {
            throw 'Invalid external measure definition or home table.'
        }
        $names[$entry.name] = $true
        if (-not $owner.ContainsKey('measures')) { $owner.measures = @() }
        $owner.measures += @{name=$entry.name; expression=$entry.expression}
    }
}

function Test-ExternalMeasureError($Connection, $Measures) {
    # Tabular can retain a semantic or dependency error even when it accepts
    # the update. Validate every installed measure, including unused branches.
    $command = $Connection.CreateCommand()
    $reader = $null
    try {
        $command.CommandTimeout = 30
        $command.CommandText = 'SELECT [Name], [State] FROM $SYSTEM.TMSCHEMA_MEASURES'
        $states = @{}
        $reader = $command.ExecuteReader()
        while ($reader.Read()) { $states[[string]$reader.GetValue(0)] = [int]$reader.GetValue(1) }
        foreach ($entry in $Measures) {
            if ($states[$entry.name] -ne 1) { return $true }
        }
        return $false
    } finally {
        if ($null -ne $reader) { $reader.Dispose() }
        $command.Dispose()
    }
}

function Open-Model($Admin, $Port, $Request, $Model, $Catalog) {
    $homeDef = $Model.tables | Where-Object name -eq $Request.task.measure_table
    if (-not $homeDef) { throw 'Missing measure table.' }
    $object = @{database=$Catalog; table=$homeDef.name}
    $candidate = @{name='Candidate'; expression=[string]$Request.formula}
    $refName = if ($Request.protocol -eq 4) { 'BalanceReference' } else { 'StudyReference' }
    $siblings = @()
    if ($homeDef.ContainsKey('measures')) { $siblings = $homeDef.measures }
    try {
        Send-Tmsl $Admin @{create=@{database=@{name=$Catalog; compatibilityLevel=1500; model=$Model}}}
        Send-Tmsl $Admin @{refresh=@{type='full'; objects=@(@{database=$Catalog})}}
    } catch {
        if ($Request.task.measures) { throw 'The external measure model could not be created or refreshed.' }
        throw
    }
    $query = Open-Catalog $Port $Catalog
    try {
        # Compile the untouched candidate before installing the internal reference.
        $issue = $null
        try {
            if ([string]::IsNullOrWhiteSpace($candidate.expression) -or $candidate.expression.Length -gt 65536) {
                throw 'The measure expression length is invalid.'
            }
            $homeDef.measures = $siblings + @($candidate)
            Send-Tmsl $Admin @{createOrReplace=@{object=$object; table=$homeDef}}
        } catch {
            Confirm-MatrixConnection $query
            $issue = Get-PublicDaxError $_.Exception
        }
        if (-not $issue -and (Test-CandidateDefinitionError $query)) {
            $issue = 'The Tabular engine could not compile the supplied DAX measure.'
        }
        if ($Request.task.measures -and (Test-ExternalMeasureError $query $Request.task.measures)) {
            $issue = 'An external measure dependency is missing or invalid.'
        }
        if ($issue) { $candidate = @{name='Candidate'; expression='BLANK()'} }
        # In a candidate-only run no reference measure is installed, even on refresh.
        if ($null -ne $Request.reference) {
            $homeDef.measures = @(@{name=$refName; expression=[string]$Request.reference}, $candidate)
        } else {
            $homeDef.measures = $siblings + @($candidate)
        }
        if ($issue -or $null -ne $Request.reference) {
            Send-Tmsl $Admin @{createOrReplace=@{object=$object; table=$homeDef}}
        }
        return @{query=$query; issue=$issue; measures=$homeDef.measures}
    } catch { $query.Dispose(); throw }
}

function Resolve-ContextFailure($Connection, $Cases) {
    # Some conversions abort the whole rowset before IFERROR can tag the cell.
    # Require an isolated Candidate conversion error AND a successful twin
    # without the candidate. Never save provider messages or infer from timeout.
    $rows = New-Object 'System.Collections.Generic.List[object]'
    $failures = New-Object 'System.Collections.Generic.List[int]'
    for ($i = 0; $i -lt $Cases.Count; $i++) {
        try {
            $data = @(Read-MatrixRows $Connection $Cases[$i].isolated)
        } catch {
            $ex = $_.Exception.GetBaseException()
            if ($ex.GetType().Name -cne 'AdomdErrorResponseException' -or
                $ex.Message -notmatch '\[Candidate\]' -or
                $ex.Message -notmatch '\b(Text|String)\b' -or
                $ex.Message -notmatch 'True/False|Boolean') {
                throw 'A context failed without an identifiable candidate conversion error.'
            }
            $data = @(Read-MatrixRows $Connection $Cases[$i].baseline)
            $failures.Add($i)
        }
        if ($data.Count -ne 1) { throw 'Expected exactly one diagnostic context.' }
        $rows.Add($data[0])
    }
    if ($failures.Count -eq 0) { throw 'A failed batch could not be attributed to a candidate cell.' }
    return @{rows=$rows.ToArray(); failures=$failures.ToArray(); reason='candidate_boolean_conversion'}
}

$utf8 = New-Object Text.UTF8Encoding($false)
[Console]::OutputEncoding = $utf8
$process = $admin = $query = $null
try {
    if (-not [Environment]::Is64BitProcess -or $PSVersionTable.PSEdition -ne 'Desktop') {
        throw 'Native minimization requires 64-bit Windows PowerShell 5.1.'
    }
    $bin = Get-DesktopBin
    [void][Reflection.Assembly]::LoadFrom((Join-Path $bin 'Microsoft.PowerBI.AdomdClient.dll'))
    $binary = Get-Item -LiteralPath (Join-Path $bin 'msmdsrv.exe')
    $dir = [System.Security.SecurityElement]::Escape($RunRoot)
    $config = @"
<ConfigurationSettings>
  <DeploymentMode>1</DeploymentMode><Port>0</Port><PrivateProcess>$PID</PrivateProcess><InstanceVisible>0</InstanceVisible>
  <Network><ListenOnlyOnLocalConnections>1</ListenOnlyOnLocalConnections></Network>
  <DataDir>$dir</DataDir><TempDir>$dir</TempDir><LogDir>$dir</LogDir><BackupDir>$dir</BackupDir>
</ConfigurationSettings>
"@
    [IO.File]::WriteAllText((Join-Path $RunRoot 'msmdsrv.ini'), $config, $utf8)
    $argsList = @('-c','-n',[guid]::NewGuid().ToString(),'-s',('"' + $RunRoot + '"'))
    $process = Start-Process -FilePath $binary.FullName -ArgumentList $argsList -WorkingDirectory $RunRoot -WindowStyle Hidden -PassThru
    $portFile = Join-Path $RunRoot 'msmdsrv.port.txt'
    $deadline = [datetime]::UtcNow.AddSeconds(40)
    $port = 0
    while ([datetime]::UtcNow -lt $deadline -and -not $process.HasExited) {
        if ([IO.File]::Exists($portFile)) {
            $contents = [IO.File]::ReadAllText($portFile,[Text.Encoding]::Unicode).Trim()
            if ([int]::TryParse($contents,[ref]$port) -and $port -gt 0) { break }
        }
        Start-Sleep -Milliseconds 100
    }
    if (-not $port -or $process.HasExited) { throw 'The private Tabular engine failed to start.' }
    $admin = Open-Catalog $port ''
    $version = $binary.VersionInfo.ProductVersion
    Send-Message @{event='ready'; version=$version}
    $identity = $null
    while ($null -ne ($line=[Console]::ReadLine())) {
        $packet = $line | ConvertFrom-Json
        $request = $packet.request
        if ($request.protocol -notin @(4,5)) { throw 'Unsupported matrix protocol.' }
        $model = New-ProtocolTwoModel $request.task $request.case
        if ($null -ne $request.task.measures) { Add-ExternalMeasures $model $request }
        # The frozen protocol-2 loader predates selectable directions. Apply
        # them to external star schemas only, before the first catalog import.
        if ($request.task.id -ceq 'context-external') {
            $links = @($request.task.relationships)
            if ($links.Count -ne $model.relationships.Count) { throw 'Invalid relationship inventory.' }
            for ($i = 0; $i -lt $links.Count; $i++) {
                $direction = $links[$i].crossFilteringBehavior
                if ($direction -cnotin @('oneDirection','bothDirections')) { throw 'Invalid filter direction.' }
                $model.relationships[$i].crossFilteringBehavior = $direction
            }
        }
        $opened = $identity -cne $packet.identity
        if ($opened) {
            if ($query) {
                $query.Dispose()
                $query = $null
                Send-Tmsl $admin @{delete=@{object=@{database=$catalog}}}
            }
            $catalog = 'Minimize' + [guid]::NewGuid().ToString('N')
            $live = Open-Model $admin $port $request $model $catalog
            $query = $live.query
            $identity = $packet.identity
            $partitions = @{}
            foreach ($t in $model.tables) { $partitions[$t.name] = $t.partitions[0].source.expression }
        } else {
            # A fresh physical DATATABLE is imported. Filters on the original facts
            # would be incorrect for candidates that call ALL or REMOVEFILTERS.
            $changed = $false
            foreach ($t in $model.tables) {
                $part = $t.partitions[0]
                if ($part.source.expression -cne $partitions[$t.name]) {
                    # Desktop materializes calculated tables as a single partition.
                    # Non-home tables already carry their own measures. The
                    # candidate's table also needs the compiled target.
                    if ($t.name -ceq $request.task.measure_table) { $t.measures = $live.measures }
                    $obj = @{database=$catalog; table=$t.name}
                    Send-Tmsl $admin @{createOrReplace=@{object=$obj; table=$t}}
                    $partitions[$t.name] = $part.source.expression
                    $changed = $true
                }
            }
            if ($changed) {
                Send-Tmsl $admin @{refresh=@{type='full'; objects=@(@{database=$catalog})}}
                if ($request.task.measures -and (Test-ExternalMeasureError $query $request.task.measures)) {
                    $live.issue = 'An external measure dependency is missing or invalid.'
                }
            }
        }
        $axes = [ordered]@{}
        $batchCount = 0
        foreach ($axis in $request.queries.PSObject.Properties) {
            if ($axis.Name -cnotin @('fact','dimension')) { throw 'Unknown native axis.' }
            $views = [ordered]@{}
            foreach ($kind in @('matrix','scalar')) {
                $queries = $axis.Value.$kind
                if ($queries -isnot [array]) { throw 'Expected a list of native queries.' }
                $views[$kind] = Invoke-MatrixBatches $query $queries
                if ($request.context_diagnostics -and $kind -ceq 'matrix' -and $views[$kind].errors.Count) {
                    $diagnostic = Resolve-ContextFailure $query $request.context_diagnostics
                    $views[$kind].diagnostic = $diagnostic
                    $batchCount += $diagnostic.rows.Count + $diagnostic.failures.Count
                }
                $batchCount += $queries.Count
            }
            $axes[$axis.Name] = $views
        }
        if (-not $batchCount) { throw 'Each native request requires a query.' }
        $result = @{engine='Microsoft Power BI Desktop Tabular (msmdsrv)'; version=$version;
                    definition_error=$live.issue; axes=$axes}
        Send-Message @{request_id=$packet.request_id; result=$result; catalog_opened=$opened; query_batches=$batchCount}
    }
} catch {
    [Console]::Error.WriteLine($_.Exception.GetBaseException().Message)
    exit 1
} finally {
    if ($query) { $query.Dispose() }
    if ($admin) { $admin.Dispose() }
    if ($process) {
        try { if (-not $process.HasExited) { $process.Kill(); $process.WaitForExit() } }
        finally { $process.Dispose() }
    }
}
