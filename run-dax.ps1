[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RequestPath,
    [Parameter(Mandatory = $true)][string]$ResultPath
)

$ErrorActionPreference = 'Stop'
$utf8 = New-Object System.Text.UTF8Encoding($false)

function Get-DaxText([string]$Value) {
    return '"' + $Value.Replace('"', '""') + '"'
}

function Invoke-ModelCase($Excel, $Scenario, [string]$Formula) {
    $modelPath = Join-Path ([IO.Path]::GetTempPath()) ('dax-pilot-' + [guid]::NewGuid() + '.xlsx')
    $book = $null
    $recordset = $null
    $stage = 'create the worksheet table'
    try {
        $book = $Excel.Workbooks.Add()
        $sheet = $book.Worksheets.Item(1)
        $columns = @('OrderID', 'Store', 'CustomerID')
        $rows = @($Scenario.rows)
        $stores = @($Scenario.stores)
        $height = $rows.Count + 1
        $data = New-Object 'object[,]' $height, $columns.Count
        for ($column = 0; $column -lt $columns.Count; $column++) {
            $key = $columns[$column]
            $data[0, $column] = $key
            for ($i = 0; $i -lt $rows.Count; $i++) {
                $property = $rows[$i].PSObject.Properties[$key]
                if ($null -eq $property) { throw "Row $($i + 1) is missing $key." }
                if ($null -ne $property.Value) {
                    $data[($i + 1), $column] = [string]$property.Value
                }
            }
        }
        $source = $sheet.Range("A1:C$height")
        $source.NumberFormat = '@'
        $source.Value2 = $data
        # xlSrcRange = 1, xlYes = 1, xlOpenXMLWorkbook = 51
        $table = $sheet.ListObjects.Add(1, $source, [Type]::Missing, 1)
        $table.Name = 'Sales'
        $book.SaveAs($modelPath, 51)
        $stage = 'import the Sales table into the Excel Data Model'
        $null = $book.Connections.Add2('WorksheetConnection_Sales', '', "WORKSHEET;$modelPath", 'Sales', 7, $true, $false)
        $model = $book.Model
        $model.Initialize()
        $Excel.CalculateUntilAsyncQueriesDone()
        $connection = $model.DataModelConnection.ModelConnection.ADOConnection
        $stage = 'execute the measure'

        $fields = @('"v0", [PilotCandidate]')
        for ($i = 0; $i -lt $stores.Count; $i++) {
            $literal = Get-DaxText $stores[$i]
            $fields += ('"v{0}", CALCULATE([PilotCandidate], ''Sales''[Store] = {1})' -f ($i + 1), $literal)
        }
        $query = "DEFINE MEASURE 'Sales'[PilotCandidate] = $Formula`nEVALUATE ROW(" + ($fields -join ",`n") + ')'
        $recordset = $connection.Execute($query)
        $stage = 'read the result'
        $values = foreach ($i in 0..$stores.Count) {
            $scope = if ($i -eq 0) { 'total' } else { [string]$stores[$i - 1] }
            $raw = $recordset.Fields.Item($i).Value
            if ($null -eq $raw -or $raw -is [DBNull]) {
                $value = $null
            }
            elseif ($raw -is [ValueType] -and $raw -isnot [bool] -and $raw -isnot [datetime]) {
                $value = $raw
            }
            else {
                throw "Scope '$scope' returned a nonnumeric value. Supply a numeric DAX measure."
            }
            [pscustomobject]@{ scope = $scope; value = $value }
        }
        return [pscustomobject]@{ id = [string]$Scenario.id; values = @($values) }
    }
    catch {
        $messages = @($_.Exception.Message)
        if ($null -ne $connection) {
            foreach ($adoError in $connection.Errors) {
                if ($adoError.Description) { $messages += $adoError.Description }
            }
        }
        throw "Failed to $stage. $($messages -join ' ')"
    }
    finally {
        try {
            if ($null -ne $recordset -and $recordset.State -ne 0) { $recordset.Close() }
        }
        finally {
            try {
                if ($null -ne $book) { $book.Close($false) }
            }
            finally {
                if ([IO.File]::Exists($modelPath)) { [IO.File]::Delete($modelPath) }
            }
        }
    }
}

$excel = $null
$errorMessage = $null
try {
    $inputFile = (Get-Item -LiteralPath $RequestPath).FullName
    $outputFile = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ResultPath)
    if ($inputFile -eq $outputFile) { throw 'RequestPath and ResultPath must be distinct.' }
    $request = [IO.File]::ReadAllText($inputFile, $utf8) | ConvertFrom-Json
    if ([string]::IsNullOrWhiteSpace($request.formula) -or $null -eq $request.cases -or @($request.cases).Count -eq 0) {
        throw 'Request requires a numeric measure expression in formula and at least one test case.'
    }
    # COM activation creates a separate automation instance. Never attach to an active workbook.
    $excel = New-Object -ComObject Excel.Application
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $results = foreach ($scenario in $request.cases) {
        try {
            if ($null -eq $scenario.id -or $null -eq $scenario.rows -or $null -eq $scenario.stores) {
                throw 'Each case must specify id, rows and stores.'
            }
            if (@($scenario.rows).Count -eq 0) {
                throw 'At least one sales row is required. Excel imports an empty linked table as one blank row.'
            }
            Invoke-ModelCase $excel $scenario $request.formula
        }
        catch {
            throw "Case '$($scenario.id)': $($_.Exception.Message)"
        }
    }
    $result = [ordered]@{
        engine = 'Microsoft Excel Data Model (Tabular)'
        version = "$($excel.Version) (build $($excel.Build))"
        cases = @($results)
    }
    [IO.File]::WriteAllText($outputFile, (ConvertTo-Json $result -Depth 8), $utf8)
}
catch {
    $errorMessage = $_.Exception.Message
}
finally {
    if ($null -ne $excel) {
        try {
            $excel.Quit()
        }
        finally {
            [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($excel)
            $excel = $null
            [GC]::Collect()
            [GC]::WaitForPendingFinalizers()
        }
    }
}
if ($null -ne $errorMessage) {
    [Console]::Error.WriteLine("run-dax: $errorMessage")
    exit 1
}
