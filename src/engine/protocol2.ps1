# Protocol 2 describes SQL-free synthetic tables. Stored DAX measures are sent as
# JSON expression properties, so the candidate never becomes a DAX query envelope.
function Get-ColumnDefinitions($Schema, [string]$Table) {
    $found = $Schema.PSObject.Properties[$Table]
    if ($null -eq $found) { throw 'Unknown table in fixture.' }
    $columns = [ordered]@{}
    foreach ($field in $found.Value.PSObject.Properties) {
        if ($field.Value -notin @('string', 'int64', 'double', 'decimal', 'dateTime')) { throw 'Unsupported fixture column type.' }
        $columns[$field.Name] = $field.Value
    }
    if (-not $columns.Count) { throw 'Fixture table requires at least one column.' }
    return $columns
}

function Get-DaxLiteral($Value, [string]$Kind) {
    if ($null -eq $Value) { return 'BLANK()' }
    $culture = [cultureinfo]::InvariantCulture
    switch ($Kind) {
        'string'   { return Quote-DaxText ([string]$Value) }
        'int64'    { return [long]::Parse([string]$Value, $culture).ToString($culture) }
        'double'   {
            $number = [Convert]::ToDouble($Value, $culture)
            if ([double]::IsNaN($number) -or [double]::IsInfinity($number)) { throw 'Fixture numbers must be finite.' }
            return $number.ToString('R', $culture)
        }
        'decimal' {
            # ConvertFrom-Json reads fractional numbers as doubles. Use the
            # round-trip spelling, then reject values that CURRENCY would round.
            if ($Value -is [double]) {
                $number = [decimal]::Parse($Value.ToString('R', $culture), [Globalization.NumberStyles]::Float, $culture)
            } elseif ($Value -is [int] -or $Value -is [long] -or $Value -is [decimal]) {
                $number = [decimal]$Value
            } else { throw 'Expected a numeric fixed-point value.' }
            if ($number -lt -922337203685477.5807d -or $number -gt 922337203685477.5807d -or
                [decimal]::Round($number, 4) -ne $number -or [double]$number -ne [double]$Value) {
                throw 'Fixture value is outside the four-place currency domain.'
            }
            return $number.ToString('0.0000', $culture)
        }
        'dateTime' {
            $day = Read-IsoDate $Value
            return 'dt"' + $day.ToString('yyyy-MM-dd', $culture) + '"'
        }
        default { throw 'Invalid fixture type.' }
    }
}

function New-FixtureTable($Name, $Columns, $Rows) {
    $typeNames = @{string = 'STRING'; int64 = 'INTEGER'; double = 'DOUBLE'; decimal = 'CURRENCY'; dateTime = 'DATETIME'}
    $schema = foreach ($key in $Columns.Keys) { (Quote-DaxText $key) + ',' + $typeNames[$Columns[$key]] }
    $records = foreach ($row in $Rows) {
        $fields = foreach ($key in $Columns.Keys) {
            $property = $row.PSObject.Properties[$key]
            if ($null -eq $property) { throw 'Fixture row is missing a declared column; use JSON null for BLANK().' }
            Get-DaxLiteral $property.Value $Columns[$key]
        }
        '{' + ($fields -join ',') + '}'
    }
    if ($Rows.Count) {
        $expression = 'DATATABLE(' + ($schema -join ',') + ',{' + ($records -join ',') + '})'
    } else {
        $blanks = foreach ($key in $Columns.Keys) { 'BLANK()' }
        $expression = 'FILTER(DATATABLE(' + ($schema -join ',') + ',{{' + ($blanks -join ',') + '}}),FALSE())'
    }
    return New-ImportTable $Name $Columns $expression
}

function New-ProtocolTwoModel($Task, $Case) {
    $tables = foreach ($property in $Task.schema.PSObject.Properties) {
        $name = $property.Name
        $data = $Case.tables.PSObject.Properties[$name]
        if ($null -eq $data -or $null -eq $data.Value) { throw 'Missing table fixture; use an empty array for a zero-row table.' }
        New-FixtureTable $name (Get-ColumnDefinitions $Task.schema $name) $data.Value
    }
    $relationships = foreach ($link in $Task.relationships) {
        @{
            name = "$($link.fromTable).$($link.fromColumn)-$($link.toTable).$($link.toColumn)"
            fromTable = $link.fromTable; fromColumn = $link.fromColumn; fromCardinality = 'many'
            toTable = $link.toTable; toColumn = $link.toColumn; toCardinality = 'one'
            crossFilteringBehavior = 'oneDirection'; isActive = $link.active
        }
    }
    return @{ culture = 'en-US'; tables = @($tables); relationships = @($relationships) }
}

function Get-ProtocolTwoScope($Task, $Scope) {
    if (-not $Scope.filters.Count) { return '[Candidate]' }
    $filters = foreach ($filter in $Scope.filters) {
        $columns = Get-ColumnDefinitions $Task.schema $filter.table
        if (-not $columns.Contains($filter.column)) { throw 'Unknown scope column.' }
        $target = "'" + $filter.table.Replace("'", "''") + "'[" + $filter.column.Replace(']', ']]') + ']'
        if ($null -eq $filter.values) { throw 'Scope filter values must be an array.' }
        if ($filter.values.Count) {
            $allowed = foreach ($item in $filter.values) { Get-DaxLiteral $item $columns[$filter.column] }
            # IN is strict for BLANK versus numeric zero. KEEPFILTERS also
            # intersects separate predicates if the same field occurs twice.
            'KEEPFILTERS(' + $target + ' IN {' + ($allowed -join ',') + '})'
        } else {
            'KEEPFILTERS(FILTER(ALL(' + $target + '),FALSE()))'
        }
    }
    return 'CALCULATE([Candidate],' + ($filters -join ',') + ')'
}

function Get-PublicDaxError($Exception) {
    $message = $Exception.GetBaseException().Message
    # Provider diagnostics can embed host details and pieces of untrusted text.
    # Publish only fixed descriptions; a benchmark archive is safe to distribute.
    if ($message -match 'timeout|timed out|超时|逾時') { return 'DAX command timed out.' }
    if ($message -match 'must return a finite number') { return 'The measure must return a finite number or BLANK().' }
    if ($message -match 'length is invalid') { return 'The measure expression is empty or exceeds 65536 characters.' }
    return 'The Tabular engine could not compile or evaluate the supplied DAX measure.'
}

function Test-CandidateDefinitionError($Connection) {
    # Tabular can accept the table update but leave an invalid measure in the model.
    # MS-SSAS-T Measure.State: 5 semantic, 7 dependency, 9 syntax error.
    $command = $Connection.CreateCommand()
    $reader = $null
    try {
        $command.CommandTimeout = 30
        $command.CommandText = 'SELECT [State] FROM $SYSTEM.TMSCHEMA_MEASURES WHERE [Name] = ''Candidate'''
        $reader = $command.ExecuteReader()
        if (-not $reader.Read()) { throw 'The installed measure was not found in the model.' }
        return [int]$reader.GetValue(0) -in @(5, 7, 9)
    } finally {
        if ($null -ne $reader) { $reader.Dispose() }
        $command.Dispose()
    }
}
