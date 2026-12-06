# Protocol 3 compares a native grouped rowset with scalar evaluations at the same members.
function Read-MatrixRows($Connection, [string]$Query) {
    $command = $Connection.CreateCommand()
    $reader = $null
    try {
        $command.CommandText = $Query
        $command.CommandTimeout = 30
        $reader = $command.ExecuteReader()
        $columns = @(for ($i = 0; $i -lt $reader.FieldCount; $i++) {
            $reader.GetName($i).Trim([char[]]'[]')
        })
        while ($reader.Read()) {
            $row = [ordered]@{}
            $invalidValue = $false
            for ($i = 0; $i -lt $columns.Count; $i++) {
                $column = $columns[$i]
                try { $value = $reader.GetValue($i) }
                catch {
                    if ($column -cne 'CandidateValue') { throw }
                    $invalidValue = $true
                    $value = $null
                }
                $row[$column] = if ($value -is [DBNull]) { $null } else { $value }
            }
            if ($row.CandidateError -isnot [bool] -or -not $row.Contains('CandidateValue')) {
                throw 'Unexpected native matrix row schema.'
            }
            $value = $row.CandidateValue
            if ($null -ne $value) {
                $kind = [Type]::GetTypeCode($value.GetType())
                # Numeric TypeCodes span SByte through Decimal; dates, flags and text are not margin values.
                $invalidValue = $kind -lt [TypeCode]::SByte -or $kind -gt [TypeCode]::Decimal -or
                    [double]::IsNaN([double]$value) -or [double]::IsInfinity([double]$value)
            }
            if ($invalidValue -or $row.CandidateError) {
                $row.CandidateError = $true
                $row.CandidateValue = $null
            }
            $row
        }
    } finally {
        if ($null -ne $reader) { $reader.Dispose() }
        $command.Dispose()
    }
}

function Confirm-MatrixConnection($Connection) {
    # Check infrastructure after an exception before attributing a failure to a query or definition.
    $ping = $Connection.CreateCommand()
    $reader = $null
    try {
        $ping.CommandText = 'EVALUATE ROW("Alive", 1)'
        $ping.CommandTimeout = 10
        $reader = $ping.ExecuteReader()
        if (-not $reader.Read() -or [int]$reader.GetValue(0) -ne 1) { throw 'Private engine connection failed.' }
    } finally {
        if ($null -ne $reader) { $reader.Dispose() }
        $ping.Dispose()
    }
}

function Invoke-MatrixBatches($Connection, [object[]]$Queries) {
    $rows = New-Object 'System.Collections.Generic.List[object]'
    $errors = New-Object 'System.Collections.Generic.List[object]'
    for ($i = 0; $i -lt $Queries.Count; $i++) {
        try {
            # Buffer a complete reader. A provider failure halfway through invalidates that batch.
            $batch = @(Read-MatrixRows $Connection $Queries[$i])
            foreach ($row in $batch) { $rows.Add($row) }
        } catch {
            Confirm-MatrixConnection $Connection
            $errors.Add([ordered]@{ batch = $i; message = 'The Tabular engine could not return this query batch.' })
        }
    }
    return [ordered]@{ rows = $rows.ToArray(); errors = $errors.ToArray() }
}

function Invoke-MatrixRun($Request, $Admin, [int]$Port, [string]$Version) {
    $model = New-ProtocolTwoModel $Request.task $Request.case
    $homeTable = $Request.task.measure_table
    $homeDefinition = $model.tables | Where-Object name -eq $homeTable
    if (-not $homeDefinition) { throw 'Expected a measure table in the matrix model.' }
    $referenceName = switch ($Request.protocol) {
        3 { 'Margin' }
        4 { 'BalanceReference' }
        5 { 'StudyReference' }
    }
    $catalog = 'Matrix' + [guid]::NewGuid().ToString('N')
    $session = $null
    Invoke-Tmsl $Admin @{create = @{database = @{name = $catalog; compatibilityLevel = 1500; model = $model}}}
    try {
        Invoke-Tmsl $Admin @{refresh = @{type = 'full'; objects = @(@{database = $catalog})}}
        $session = Open-TabularConnection $Port $catalog
        $definitionError = $null
        $candidate = @{name = 'Candidate'; expression = [string]$Request.formula}
        $tableObject = @{database = $catalog; table = $homeTable}
        try {
            if ([string]::IsNullOrWhiteSpace($candidate.expression) -or $candidate.expression.Length -gt 65536) {
                throw 'The measure expression length is invalid.'
            }
            # Check the submitted formula before adding the internal reference measure to its model.
            $homeDefinition.measures = @($candidate)
            Invoke-Tmsl $Admin @{createOrReplace = @{object = $tableObject; table = $homeDefinition}}
        } catch {
            $definitionError = Get-PublicDaxError $_.Exception
            Confirm-MatrixConnection $session
        }
        if ($null -eq $definitionError -and (Test-CandidateDefinitionError $session)) {
            $definitionError = 'The Tabular engine could not compile the supplied DAX measure.'
        }
        if ($null -ne $definitionError) {
            # Keep the row inventory and reference evidence, even when the candidate cannot compile.
            $candidate = @{name = 'Candidate'; expression = 'BLANK()'}
        }
        $homeDefinition.measures = @(@{name = $referenceName; expression = [string]$Request.reference}, $candidate)
        Invoke-Tmsl $Admin @{createOrReplace = @{object = $tableObject; table = $homeDefinition}}
        $axes = [ordered]@{}
        foreach ($axis in $Request.queries.PSObject.Properties) {
            if ($axis.Name -cnotin @('fact', 'dimension')) { throw 'Unknown date axis.' }
            $views = [ordered]@{}
            foreach ($view in @('matrix','scalar')) {
                $queries = $axis.Value.$view
                if ($queries -isnot [array]) { throw 'Expected a list of native queries for each view.' }
                $views[$view] = Invoke-MatrixBatches $session $queries
            }
            $axes[$axis.Name] = $views
        }
        if (-not $axes.Count) { throw 'Expected at least one date axis.' }
        return [ordered]@{
            engine = 'Microsoft Power BI Desktop Tabular (msmdsrv)'; version = $Version
            definition_error = $definitionError; axes = $axes
        }
    } finally {
        if ($null -ne $session) { $session.Dispose() }
        Invoke-Tmsl $Admin @{delete = @{object = @{database = $catalog}}}
    }
}
