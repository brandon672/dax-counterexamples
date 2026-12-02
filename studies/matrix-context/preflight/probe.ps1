[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Repository,
      [Parameter(Mandatory=$true)][string]$ResultPath,
      [ValidateSet('fact','dimension')][string]$DateAxis='fact')
$ErrorActionPreference = 'Stop'
if ($PSVersionTable.PSEdition -ne 'Desktop' -or -not [Environment]::Is64BitProcess) {
    throw 'Use 64-bit Windows PowerShell 5.1.'
}
$destination = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ResultPath)
if ([IO.File]::Exists($destination)) { throw 'Choose a new result file.' }
$root = (Resolve-Path -LiteralPath $Repository).Path
. (Join-Path $root 'src/engine/model.ps1')
. (Join-Path $root 'src/engine/protocol2.ps1')
# Import only the existing named helpers, without running the CLI or writing to the repository.
$parseErrors = $null
$tokens = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile((Join-Path $root 'src/engine/run.ps1'), [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count) { throw 'Cannot read the v1.5 engine helpers.' }
foreach ($name in @('Find-DesktopBin','Open-TabularConnection','Invoke-Tmsl')) {
    $functionAst = $ast.Find({param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq $name},$false)
    if ($null -eq $functionAst) { throw "Cannot find the helper $name." }
    . ([scriptblock]::Create($functionAst.Extent.Text))
}
function Read-Rowset($Connection, [string]$QueryText) {
    $cmd = $Connection.CreateCommand()
    $reader = $null
    try {
        $cmd.CommandText = $QueryText
        $cmd.CommandTimeout = 30
        $reader = $cmd.ExecuteReader()
        while ($reader.Read()) {
            $row = [ordered]@{}
            for ($i = 0; $i -lt $reader.FieldCount; $i++) {
                $col = $reader.GetName($i).Trim([char[]]'[]')
                $value = $reader.GetValue($i)
                $row[$col] = if ($value -is [DBNull]) { $null } else { $value }
            }
            $row
        }
    } finally {
        if ($null -ne $reader) { $reader.Dispose() }
        $cmd.Dispose()
    }
}
$utf8 = New-Object System.Text.UTF8Encoding($false)
$DateAxis = $DateAxis.ToLowerInvariant()
$matrixFile = "matrix-$DateAxis.dax"
$scalarFile = "scalar-$DateAxis.dax"
$inputTexts = @{}
$digests = [ordered]@{}
$lf = [string][char]10
$cr = [string][char]13
foreach ($file in @('fixture.json', $matrixFile, $scalarFile)) {
    $content = [IO.File]::ReadAllText((Join-Path $PSScriptRoot $file), $utf8)
    # The canonical text is UTF-8 without BOM with Windows and classic-Mac newlines folded to LF.
    $inputTexts[$file] = $content.Replace(($cr + $lf),$lf).Replace($cr,$lf)
    $sha = [Security.Cryptography.SHA256]::Create()
    try { $digests[$file] = [BitConverter]::ToString($sha.ComputeHash($utf8.GetBytes($inputTexts[$file]))).Replace('-','').ToLowerInvariant() }
    finally { $sha.Dispose() }
}
$fixture = $inputTexts['fixture.json'] | ConvertFrom-Json
$measures = @($fixture.measures)
$axisColumn = if ($DateAxis -eq 'dimension') { "'D'[Date]" } else { "'Sales'[SaleDate]" }
$sentinel = $measures | Where-Object name -eq 'ScopeCode'
$sentinel.expression = "IF(ISINSCOPE('Sales'[Store]), 10, 0) + IF(ISINSCOPE($axisColumn), 1, 0)"
$models = @()
$cohort = [IO.File]::ReadAllText((Join-Path $root 'studies/external-pilot/cohort.json'),$utf8) | ConvertFrom-Json
$modelNames = @{'qwen-coder-7b'='QwenDraft';'phi4-mini'='PhiDraft'}
foreach ($entry in ($cohort.entries | Where-Object task -eq '07')) {
    $name = $modelNames[$entry.model]
    $original = $cohort.formulas.PSObject.Properties[[string]$entry.original].Value
    if (!$name -or !$original) { throw 'Missing a registered task 07 candidate.' }
    $sha = [Security.Cryptography.SHA256]::Create()
    try { $hash = [BitConverter]::ToString($sha.ComputeHash($utf8.GetBytes($original.expression))).Replace('-','').ToLowerInvariant() }
    finally { $sha.Dispose() }
    if ($hash -ne $original.utf8_text_sha256) { throw 'Archived expression checksum mismatch.' }
    $measures += @{name=$name;expression=$original.expression}
    $models += [ordered]@{sample=$entry.sample;measure=$name;expressionSha256=$hash;rawSha256=$entry.raw_response_sha256}
}
if ($models.Count -ne 2) { throw 'Expected two frozen originals.' }
$bin = Find-DesktopBin $env:PBI_DESKTOP_BIN
[void][Reflection.Assembly]::LoadFrom((Join-Path $bin 'Microsoft.PowerBI.AdomdClient.dll'))
$binary = Get-Item -LiteralPath (Join-Path $bin 'msmdsrv.exe')
$name = '.matrix-run-' + [guid]::NewGuid().ToString('N')
$data = (New-Item -ItemType Directory -Path (Join-Path $PSScriptRoot $name)).FullName
$escaped = [System.Security.SecurityElement]::Escape($data)
$settings = "<ConfigurationSettings><DeploymentMode>1</DeploymentMode><Port>0</Port><PrivateProcess>$PID</PrivateProcess><InstanceVisible>0</InstanceVisible><Network><ListenOnlyOnLocalConnections>1</ListenOnlyOnLocalConnections></Network><DataDir>$escaped</DataDir><TempDir>$escaped</TempDir><LogDir>$escaped</LogDir><BackupDir>$escaped</BackupDir></ConfigurationSettings>"
$process = $null
$admin = $null
$session = $null
try {
    [IO.File]::WriteAllText((Join-Path $data 'msmdsrv.ini'),$settings,$utf8)
    $arguments = @('-c','-n',[guid]::NewGuid().ToString(),'-s',('"' + $data + '"'))
    $process = Start-Process -FilePath $binary.FullName -ArgumentList $arguments -WorkingDirectory $data -WindowStyle Hidden -PassThru
    $portFile = Join-Path $data 'msmdsrv.port.txt'
    $deadline = [datetime]::UtcNow.AddSeconds(40)
    $port = 0
    while ([datetime]::UtcNow -lt $deadline -and -not $process.HasExited) {
        if ([IO.File]::Exists($portFile)) {
            $candidate = [IO.File]::ReadAllText($portFile,[Text.Encoding]::Unicode).Trim()
            if ([int]::TryParse($candidate,[ref]$port) -and $port -gt 0) { break }
        }
        Start-Sleep -Milliseconds 150
    }
    if ($port -le 0 -or $process.HasExited) { throw 'Private engine failed to start.' }
    $admin = Open-TabularConnection $port ''
    $model = New-ProtocolTwoModel $fixture.task $fixture.case
    $sales = $model.tables | Where-Object name -eq 'Sales'
    $sales.measures = $measures
    $catalog = 'MatrixProbe'
    Invoke-Tmsl $admin @{create=@{database=@{name=$catalog;compatibilityLevel=1500;model=$model}}}
    Invoke-Tmsl $admin @{refresh=@{type='full';objects=@(@{database=$catalog})}}
    $session = Open-TabularConnection $port $catalog
    $result = [ordered]@{
        version=$binary.VersionInfo.ProductVersion
        recordedUtc=[datetime]::UtcNow.ToString('o')
        inputTextSha256=$digests
        matrix=@(Read-Rowset $session $inputTexts[$matrixFile])
        scalar=@(Read-Rowset $session $inputTexts[$scalarFile])
    }
    $result.models = $models
    $result.dateAxis = $DateAxis.ToLowerInvariant()
    $result.scopeExpression = $sentinel.expression
    [IO.File]::WriteAllText($destination,(ConvertTo-Json $result -Depth 8),$utf8)
} finally {
    if ($null -ne $session) { $session.Dispose() }
    if ($null -ne $admin) { $admin.Dispose() }
    if ($null -ne $process) {
        try { if (-not $process.HasExited) { $process.Kill(); $process.WaitForExit() } }
        finally { $process.Dispose() }
    }
    $owned = Get-Item -LiteralPath $data
    if ($owned.Parent.FullName -eq [IO.Path]::GetFullPath($PSScriptRoot) -and $owned.Name -eq $name) {
        Remove-Item -LiteralPath $owned.FullName -Recurse -Force
    }
}
