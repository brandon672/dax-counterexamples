# Keep the original cross-model loader byte-for-byte reproducible. The
# external model path alone admits four-place currency fixture columns.
function Get-CurrencyLiteral($Value) {
    if ($null -eq $Value) { return 'BLANK()' }
    $culture = [cultureinfo]::InvariantCulture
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

function New-FixedPointTable($Name, $Columns, $Rows) {
    $typeNames = @{string = 'STRING'; int64 = 'INTEGER'; double = 'DOUBLE'; decimal = 'CURRENCY'; dateTime = 'DATETIME'}
    $schema = foreach ($key in $Columns.Keys) { (Quote-DaxText $key) + ',' + $typeNames[$Columns[$key]] }
    $records = foreach ($row in $Rows) {
        $fields = foreach ($key in $Columns.Keys) {
            $property = $row.PSObject.Properties[$key]
            if ($null -eq $property) { throw 'Fixture row is missing a declared column; use JSON null for BLANK().' }
            if ($Columns[$key] -ceq 'decimal') { Get-CurrencyLiteral $property.Value }
            else { Get-DaxLiteral $property.Value $Columns[$key] }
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

function New-ExternalModel($Task, $Case) {
    $tables = foreach ($property in $Task.schema.PSObject.Properties) {
        $name = $property.Name
        $data = $Case.tables.PSObject.Properties[$name]
        if ($null -eq $data -or $null -eq $data.Value) { throw 'Missing external table fixture.' }
        $columns = [ordered]@{}
        foreach ($field in $property.Value.PSObject.Properties) {
            if ($field.Value -cnotin @('string','int64','double','dateTime','decimal')) {
                throw 'Unsupported external column type.'
            }
            $columns[$field.Name] = $field.Value
        }
        if ($columns.Values -ccontains 'decimal') { New-FixedPointTable $name $columns $data.Value }
        else { New-FixtureTable $name $columns $data.Value }
    }
    $relationships = foreach ($link in $Task.relationships) {
        if ($link.crossFilteringBehavior -cnotin @('oneDirection','bothDirections')) {
            throw 'Invalid filter direction.'
        }
        @{
            name = "$($link.fromTable).$($link.fromColumn)-$($link.toTable).$($link.toColumn)"
            fromTable = $link.fromTable; fromColumn = $link.fromColumn; fromCardinality = 'many'
            toTable = $link.toTable; toColumn = $link.toColumn; toCardinality = 'one'
            crossFilteringBehavior = $link.crossFilteringBehavior; isActive = $link.active
        }
    }
    return @{ culture = 'en-US'; tables = @($tables); relationships = @($relationships) }
}
