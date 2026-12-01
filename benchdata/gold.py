"""人工参考 DAX；在模型生成时保持隔离。"""

GOLD = {
    "01": "COALESCE(DISTINCTCOUNT('Sales'[CustomerID]), 0)",
    "02": """COALESCE(CALCULATE(DISTINCTCOUNT('Sales'[CustomerID]),
        'Sales'[Status] = "Paid", NOT ISBLANK('Sales'[CustomerID])), 0)""",
    "03": """VAR HistoryRows = CALCULATETABLE('Sales', REMOVEFILTERS('Sales'), REMOVEFILTERS('D'))
        VAR FirstPurchases = FILTER('Sales',
            VAR Who = 'Sales'[CustomerID]
            VAR FirstDay = MINX(FILTER(HistoryRows, 'Sales'[CustomerID] = Who), 'Sales'[OrderDate])
            RETURN 'Sales'[OrderDate] = FirstDay)
        RETURN COALESCE(COUNTROWS(SUMMARIZE(FirstPurchases, 'Sales'[CustomerID])), 0)""",
    "04": """COALESCE(CALCULATE(SUM('P'[Amount]),
        USERELATIONSHIP('P'[ReceiptDate], 'D'[Date])), 0)""",
    "05": "COALESCE(SUM('P'[Amount]), 0)",
    "06": """VAR LastDay = MAX('D'[Date])
        RETURN COALESCE(CALCULATE(SUM('P'[Amount]), FILTER(ALL('D'), 'D'[Date] <= LastDay)), 0)""",
    "07": "DIVIDE(SUM('Sales'[Revenue]) - SUM('Sales'[Cost]), SUM('Sales'[Revenue]))",
    "08": """VAR NetRevenue = SUMX('L', IF('L'[Kind]="Return", -'L'[RevenueAbs], 'L'[RevenueAbs]))
        VAR NetCost = SUMX('L', IF('L'[Kind]="Return", -'L'[CostAbs], 'L'[CostAbs]))
        RETURN DIVIDE(NetRevenue - NetCost, NetRevenue)""",
    "09": """VAR MonthStart = MIN('D'[Date])
        VAR CurrentRate = DIVIDE(SUM('Sales'[Revenue])-SUM('Sales'[Cost]), SUM('Sales'[Revenue]))
        VAR PreviousRate = CALCULATE(
            DIVIDE(SUM('Sales'[Revenue])-SUM('Sales'[Cost]), SUM('Sales'[Revenue])),
            FILTER(ALL('D'), 'D'[Date] >= EOMONTH(MonthStart,-2)+1 && 'D'[Date] < MonthStart))
        RETURN IF(ISBLANK(CurrentRate) || ISBLANK(PreviousRate), BLANK(), 100*(CurrentRate-PreviousRate))""",
    "10": """COALESCE(CALCULATE(SUM('R'[Amount]), 'R'[Status] = "Completed"), 0)""",
    "11": """VAR RefundOrderCount = CALCULATE(DISTINCTCOUNT('R'[OrderID]),
        'R'[Status] = "Completed", 'R'[Amount] > 0)
        RETURN DIVIDE(COALESCE(RefundOrderCount, 0), COUNTROWS('Orders'))""",
    "12": """VAR EndDay = SELECTEDVALUE('Cutoff'[Date])
        VAR Mature = FILTER('Orders', 'Orders'[OrderDate]+30 <= EndDay)
        VAR Refunded = FILTER(Mature,
            VAR Who = 'Orders'[OrderID]
            VAR Placed = 'Orders'[OrderDate]
            RETURN COUNTROWS(FILTER('R', 'R'[OrderID] = Who && 'R'[Status] = "Completed"
                && 'R'[Amount] > 0 && 'R'[RefundDate] >= Placed && 'R'[RefundDate] <= Placed + 30)) > 0)
        RETURN DIVIDE(COALESCE(COUNTROWS(Refunded), 0), COUNTROWS(Mature))""",
}
