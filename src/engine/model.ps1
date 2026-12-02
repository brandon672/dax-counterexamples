# A calculated import partition materializes each fixture in VertiPaq. All strings are
# data literals; only the separately supplied, trusted candidate is treated as DAX.
function Quote-DaxText([string]$Text) {
    return '"' + $Text.Replace('"', '""') + '"'
}

function Read-IsoDate($Value) {
    return [datetime]::ParseExact([string]$Value, 'yyyy-MM-dd', [cultureinfo]::InvariantCulture)
}

function Format-DaxDate([datetime]$Date) {
    return 'DATE({0},{1},{2})' -f $Date.Year, $Date.Month, $Date.Day
}

function New-ImportTable($Name, $Columns, $Expression) {
    $modelColumns = foreach ($key in $Columns.Keys) {
        @{ name = $key; dataType = $Columns[$key]; type = 'calculatedTableColumn'; sourceColumn = "[$key]" }
    }
    return @{
        name = $Name
        columns = @($modelColumns)
        partitions = @(@{ name = $Name; mode = 'import'; source = @{ type = 'calculated'; expression = $Expression } })
    }
}

function New-ScenarioModel($Case) {
    $dateBounds = New-Object 'System.Collections.Generic.List[datetime]'
    if ($Case.task -eq 'customers') {
        $table = 'Sales'
        $columns = [ordered]@{OrderID = 'string'; Store = 'string'; CustomerID = 'string'}
    } elseif ($Case.task -eq 'receipts') {
        $table = 'Payments'
        $columns = [ordered]@{PaymentID = 'string'; OrderDate = 'dateTime'; ReceiptDate = 'dateTime'; Amount = 'int64'}
    } else {
        throw "Unknown task '$($Case.task)'."
    }
    $daxTypes = @{string = 'STRING'; dateTime = 'DATETIME'; int64 = 'INTEGER'}
    $schema = foreach ($key in $columns.Keys) { (Quote-DaxText $key) + ',' + $daxTypes[$columns[$key]] }
    $records = foreach ($row in $Case.rows) {
        $fields = foreach ($key in $columns.Keys) {
            $value = $row.$key
            if ($null -eq $value) {throw "Missing value for $table[$key]."}
            switch ($columns[$key]) {
                'string' { Quote-DaxText ([string]$value) }
                'int64' { [int64]::Parse([string]$value, [cultureinfo]::InvariantCulture).ToString([cultureinfo]::InvariantCulture) }
                'dateTime' {
                    $day = Read-IsoDate $value
                    $dateBounds.Add($day)
                    'dt"' + $day.ToString('yyyy-MM-dd', [cultureinfo]::InvariantCulture) + '"'
                }
            }
        }
        '{' + ($fields -join ',') + '}'
    }
    if (@($Case.rows).Count -eq 0) {
        $placeholders = foreach ($key in $columns.Keys) { 'BLANK()' }
        $empty = 'DATATABLE(' + ($schema -join ',') + ',{{' + ($placeholders -join ',') + '}})'
        $factExpression = "FILTER($empty,FALSE())"
    } else {
        $factExpression = 'DATATABLE(' + ($schema -join ',') + ',{' + ($records -join ',') + '})'
    }
    $model = @{ culture = 'en-US'; tables = @((New-ImportTable $table $columns $factExpression)) }
    if ($Case.task -eq 'receipts') {
        foreach ($scope in $Case.scopes) {
            if ($null -ne $scope.month) {
                $first = Read-IsoDate $scope.month
                if ($first.Day -ne 1) {throw 'Month scopes must use the first day of the month.'}
                $dateBounds.Add($first)
                $dateBounds.Add($first.AddMonths(1).AddDays(-1))
            }
        }
        if (-not $dateBounds.Count) { $dateBounds.Add([datetime]::new(2026, 1, 1)) }
        $dateBounds.Sort()
        $calendar = 'CALENDAR(' + (Format-DaxDate $dateBounds[0]) + ',' + (Format-DaxDate $dateBounds[$dateBounds.Count - 1]) + ')'
        $model.tables += New-ImportTable 'Calendar' ([ordered]@{Date = 'dateTime'}) $calendar
        $model.relationships = @(
            foreach ($dateKey in 'OrderDate','ReceiptDate') {
                @{
                    name = "Calendar-$dateKey"; fromTable = 'Payments'; fromColumn = $dateKey
                    toTable = 'Calendar'; toColumn = 'Date'; fromCardinality = 'many'; toCardinality = 'one'
                    crossFilteringBehavior = 'oneDirection'; isActive = ($dateKey -eq 'OrderDate')
                }
            }
        )
    }
    return $model
}

function Get-ScopeExpression($Scope, $Task) {
    if ($null -ne $Scope.store) {
        if ($Task -ne 'customers' -or $null -ne $Scope.month) { throw "Invalid store scope '$($Scope.id)'." }
        return "CALCULATE([Candidate],'Sales'[Store]=" + (Quote-DaxText $Scope.store) + ')'
    }
    if ($null -ne $Scope.month) {
        if ($Task -ne 'receipts') { throw "Invalid month scope '$($Scope.id)'." }
        $first = Read-IsoDate $Scope.month
        $last = $first.AddMonths(1).AddDays(-1)
        return "CALCULATE([Candidate],DATESBETWEEN('Calendar'[Date]," + (Format-DaxDate $first) + ',' + (Format-DaxDate $last) + '))'
    }
    return '[Candidate]'
}
