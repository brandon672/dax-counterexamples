"""两份独立编写的留出账本，以及基准账本和一次合法编辑。

业务表每行省略其首列流水号。展开时按输入顺序从 1 编号；订单外键显式填写。
"""

from calendar import monthrange
from datetime import date, timedelta


def _date(value):
    return f"2025-{value}" if len(value) == 5 else value


def _days(start, end):
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    return [(first + timedelta(days=i)).isoformat() for i in range((last-first).days+1)]


def _month(number):
    return _days(f"2025-{number:02}-01", f"2025-{number:02}-{monthrange(2025, number)[1]}")


def _filter(table, column, values):
    return {"table": table, "column": column, "values": values}


def _scope(key, months=(), days=(), store=None, cutoff=None):
    filters = []
    if months or days:
        selected = [d for m in months for d in _month(m)] + [_date(d) for d in days]
        filters.append(_filter("D", "Date", selected))
    if store:
        table, value = store
        filters.append(_filter(table, "Store", [value]))
    if cutoff:
        filters.append(_filter("Cutoff", "Date", [_date(cutoff)]))
    return {"id": key, "filters": filters}


def _scopes(task):
    if task == "01":
        return [_scope("all"), *[_scope(f"store-{s}", store=("Sales", s)) for s in ("A","B","C")]]
    if task == "06":
        dates = ("01-31","03-05")
        return [_scope("jan-end", days=("01-31",)), _scope("feb-end", days=("02-28",)),
                _scope("gap", days=dates), _scope("gap-A", days=dates, store=("P","A")),
                _scope("gap-B", days=dates, store=("P","B")), _scope("before", days=("2024-12-01",)),
                _scope("mar-end", days=("03-31",))]
    if task == "09":
        return [_scope("jan", (1,)), _scope("jan-A", (1,), store=("Sales","A")),
                _scope("jan-B", (1,), store=("Sales","B")), _scope("feb", (2,)),
                _scope("mar", (3,)), _scope("apr", (4,))]
    if task == "12":
        return [_scope("jan-30", (1,), cutoff="01-30"), _scope("jan-31", (1,), cutoff="01-31"),
                _scope("jan-feb1", (1,), cutoff="02-01"), _scope("jan-mar31", (1,), cutoff="03-31"),
                _scope("feb-mar1", (2,), cutoff="03-01"), _scope("feb-mar3", (2,), cutoff="03-03"),
                _scope("feb-apr30", (2,), cutoff="04-30"), _scope("mar-apr30", (3,), cutoff="04-30")]
    standard = [_scope("jan", (1,)), _scope("feb", (2,)), _scope("mar", (3,)),
                _scope("jan-feb", (1,2)), _scope("apr", (4,))]
    if task in ("03","07"):
        standard.extend([_scope("feb-A", (2,), store=("Sales","A")), _scope("feb-B", (2,), store=("Sales","B")),
                         _scope("jan-A", (1,), store=("Sales","A"))])
    return standard


# 每个元组依次为：公开基准、开发交易改动、新账本甲、新账本乙。
# 开发改动为：表名、替换的零基行下标（None 表示追加）、一笔交易、说明。
LEDGERS = {
    "01": (
        {"Sales":[("A","X"),("A","Y"),("B","X")]},
        ("Sales", None, ("B","Z"), "门店 B 新增一位新客户"),
        {"Sales":[("A","V"),("A","V"),("B","V"),("C","Q")]},
        {"Sales":[("B","M"),("B","N"),("B","M"),("C","N"),("C","P")]},
    ),
    "02": (
        {"Sales":[("01-03","X","Paid"),("01-05","X","Paid"),("01-08","Y","Cancelled"),
                  ("01-10",None,"Paid"),("02-02","X","Paid"),("02-04","Z","Paid")]},
        ("Sales", 2, ("01-08","Y","Paid"), "一笔取消订单更正为已付"),
        {"Sales":[("01-31","C","Paid"),("02-01","C","Cancelled"),("02-12",None,"Paid"),
                  ("03-05","C","Paid"),("03-07","D","Paid")]},
        {"Sales":[("02-13",None,"Paid"),("02-20","Q","Cancelled"),("03-01","Q","Paid"),
                  ("03-01","Q","Paid"),("03-08","R","Paid")]},
    ),
    "03": (
        {"Sales":[("01-05","A","X"),("02-02","B","X"),("02-03","A","Y"),("02-03","B","Y"),("02-04","B","Z")]},
        ("Sales", None, ("02-18","B","X"), "老客户在门店 B 再次购买"),
        {"Sales":[("2024-12-31","B","M"),("01-02","A","M"),("02-28","A","T"),("02-28","B","T"),
                  ("03-01","B","T"),("03-02","A","J")]},
        {"Sales":[("01-10","A","K"),("02-01","A","K"),("02-01","B","K"),("02-03","B","S"),
                  ("02-04","A","S"),("02-05","A","U"),("02-05","A","U")]},
    ),
    "04": (
        {"P":[("01-18","02-28",80),("02-09","02-10",20),("02-27","03-01",50)]},
        ("P", 0, ("01-18","03-01",80), "首笔实际到账推迟到三月"),
        {"P":[("2024-12-30","01-01",7),("01-31","02-01",17),("02-28","02-28",21)]},
        {"P":[("01-04","03-09",14),("03-09","03-09",6),("02-28","03-09",9),("03-31","04-01",11)]},
    ),
    "05": (
        {"Orders":[("01-04",100),("02-01",90),("02-19",60)],
         "P":[(1,"01-12",60),(1,"02-01",40),(2,"03-01",90)]},
        ("P", None, (3,"04-03",15), "二月无回款订单新增四月部分到账"),
        {"Orders":[("01-31",120),("02-01",30),("03-01",12)],
         "P":[(1,"02-03",20),(1,"03-05",40),(2,"02-08",30)]},
        {"Orders":[("02-10",80),("02-28",20),("03-01",72)],
         "P":[(1,"02-10",5),(1,"04-10",7),(3,"03-04",60),(3,"03-14",12)]},
    ),
    "06": (
        {"P":[("01-05","A",10),("02-05","A",20),("03-05","A",30),("02-05","B",100)]},
        ("P", None, ("02-14","A",7), "在两个所选日期之间增加一笔到账"),
        {"P":[("2024-12-31","A",3),("01-31","B",4),("03-04","A",13),("03-06","A",22)]},
        {"P":[("01-07","B",16),("02-28","B",5),("03-05","B",2),("03-05","A",7)]},
    ),
    "07": (
        {"Sales":[("01-09","A",100,20),("01-09","B",900,810)]},
        ("Sales", None, ("01-22","B",0,10), "B 店新增零收入有成本明细"),
        {"Sales":[("02-04","A",8,12),("02-12","B",40,10),("03-02","C",0,6)]},
        {"Sales":[("01-31","A",0,17),("02-01","B",70,0),("02-28","A",30,10),("03-01","A",1,1)]},
    ),
    "08": (
        {"L":[("01-10","Sale",100,60),("02-01","Return",40,24)]},
        ("L", None, ("02-12","Return",60,36), "第二次退货冲至零净收入"),
        {"L":[("01-20","Sale",100,40),("02-01","Return",20,5),("02-11","Sale",50,35),("03-01","Return",15,11)]},
        {"L":[("02-08","Sale",30,12),("02-11","Return",30,8),("03-01","Return",10,4),("03-12","Sale",5,3)]},
    ),
    "09": (
        {"Sales":[("2024-12-20","A",200,150),("01-05","A",100,60),("01-05","B",80,40)]},
        ("Sales", None, ("2024-12-29","B",40,20), "补入上年十二月 B 店记录"),
        {"Sales":[("01-31","A",100,60),("02-01","A",50,50),("02-28","B",150,120),("03-09","A",0,4)]},
        {"Sales":[("2024-12-01","B",100,100),("01-08","B",30,21),("02-05","B",30,9),("03-01","B",30,15)]},
    ),
    "10": (
        {"R":[(1,"01-31","Completed",15),(1,"02-01","Completed",5),
              (2,"02-08","Approved",30),(3,"02-15","Cancelled",20)]},
        ("R", None, (1,"02-16","Completed",5), "同一订单新增第二笔独立完成退款"),
        {"R":[(3,"01-10","Cancelled",4),(3,"01-31","Approved",9),(3,"02-01","Completed",9),(3,"02-01","Completed",9)]},
        {"R":[(1,"02-28","Completed",17),(2,"03-01","Cancelled",2),(2,"03-02","Completed",5),(1,"03-07","Approved",11)]},
    ),
    "11": (
        {"Orders":[("01-04",),("01-05",),("01-08",),("02-03",)],
         "R":[(1,"02-04","Completed",10),(1,"02-10","Completed",5),
              (2,"01-07","Cancelled",20),(3,"01-10","Completed",0)]},
        ("R", None, (2,"03-02","Completed",8), "一月订单新增三月部分退款"),
        {"Orders":[("01-30",),("02-01",),("02-28",)], "R":[(1,"03-07","Completed",10),(2,"02-12","Approved",5),
                  (3,"03-01","Completed",3),(3,"03-15","Completed",3)]},
        {"Orders":[("02-01",),("02-03",),("03-04",),("03-07",)], "R":[(1,"02-18","Completed",0),
                  (2,"02-19","Cancelled",4),(3,"03-04","Completed",1),(4,"04-03","Completed",2)]},
    ),
    "12": (
        {"Orders":[("01-01",),("01-01",),("01-02",)], "R":[(1,"01-31","Completed",5),(1,"01-31","Completed",5),
                  (2,"02-01","Completed",6),(3,"01-02","Completed",4)]},
        ("R", 2, (2,"01-31","Completed",6), "把第二单退款从第31天更正到第30天"),
        {"Orders":[("02-01",),("02-01",),("02-02",),("03-01",)],
         "R":[(1,"03-03","Completed",3),(2,"03-04","Completed",2),(3,"02-02","Approved",8),(4,"03-01","Completed",9)]},
        {"Orders":[("01-30",),("02-01",),("02-01",),("02-03",)],
         "R":[(1,"03-01","Completed",2),(2,"02-01","Completed",0),(3,"02-01","Cancelled",8),
              (3,"03-01","Completed",6),(4,"03-05","Completed",3)]},
    ),
}


def materialize(spec):
    task = spec["id"]
    base, (table, idx, row, change), first_holdout, second_holdout = LEDGERS[task]
    dev = {key:list(rows) for key,rows in base.items()}
    if idx is None:
        dev[table].append(row)
    else:
        dev[table][idx] = row
    scenarios = [
        ("base", "base", "公开基准账本", base),
        ("dev", "dev", change, dev),
        ("hold-a", "heldout", "独立留出账本甲，重新编写的交易和分布", first_holdout),
        ("hold-b", "heldout", "独立留出账本乙，重新编写的交易和分布", second_holdout),
    ]
    cases = []
    for key, split, note, raw_tables in scenarios:
        tables = {}
        scopes = _scopes(task)
        for name, rows in raw_tables.items():
            schema = spec["schema"][name]
            tables[name] = []
            for i, values in enumerate(rows, start=1):
                record = dict(zip(schema, (i,*values), strict=True))
                tables[name].append({k: _date(v) if schema[k]=="dateTime" else v for k,v in record.items()})
        if "D" in spec["schema"]:
            tables["D"] = [{"Date":d} for d in _days("2024-12-01","2025-04-30")]
        if "Cutoff" in spec["schema"]:
            cutoffs = {v for s in scopes for f in s["filters"] if f["table"]=="Cutoff" for v in f["values"]}
            tables["Cutoff"] = [{"Date":d} for d in sorted(cutoffs)]
        cases.append({"id":f"{task}-{key}", "split":split, "change":note, "tables":tables, "scopes":scopes})
    return cases
