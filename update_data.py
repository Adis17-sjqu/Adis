#!/usr/bin/env python3
"""Скачивает свежие ряды FRED и записывает data.js рядом с index.html."""
import csv, io, json, math, statistics, datetime as dt, pathlib, time, urllib.request

def fred(series):
    start = (dt.date.today() - dt.timedelta(days=900)).isoformat()
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}&cosd={start}"
    for attempt in range(3):
        try:
            text = urllib.request.urlopen(url, timeout=30).read().decode()
            break
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5)
    out = {}
    for row in list(csv.reader(io.StringIO(text)))[1:]:
        try:
            out[dt.date.fromisoformat(row[0])] = float(row[1])
        except ValueError:   # пустые значения и "."
            pass
    return out

MONTHS = "январь февраль март апрель май июнь июль август сентябрь октябрь ноябрь декабрь".split()
def month(d): return f"{MONTHS[d.month-1]} {d.year}"
def day(d): return d.strftime("%d.%m.%Y")

def yoy(s):
    """Годовые изменения по датам, а не по номеру строки: пропуски в данных не сбивают расчёт."""
    return {d: round((v / s[d.replace(year=d.year-1)] - 1) * 100, 1)
            for d, v in s.items() if d.replace(year=d.year-1) in s}

def pick(s, label, digits=2):
    d = sorted(s)
    return {"v": round(s[d[-1]], digits), "prev": round(s[d[-2]], digits), "period": label(d[-1])}

def build():
    jobs = fred("PAYEMS"); dates = sorted(jobs)
    nfp = {b: round(jobs[b] - jobs[a]) for a, b in zip(dates, dates[1:])}
    m2 = fred("M2SL")
    top, low = fred("DFEDTARU"), fred("DFEDTARL")
    last = max(top)
    prev_top = next((top[d] for d in sorted(top, reverse=True) if top[d] != top[last]), top[last])
    m = {
        "gdp": pick(fred("A191RL1Q225SBEA"), lambda d: f"{(d.month-1)//3+1} кв. {d.year}", 1),
        "cpi": pick(yoy(fred("CPIAUCNS")), lambda d: month(d) + ", г/г", 1),
        "pce": pick(yoy(fred("PCEPI")), lambda d: month(d) + ", г/г", 1),
        "unrate": pick(fred("UNRATE"), month, 1),
        "nfp": pick(nfp, month, 0),
        "wages": pick(yoy(fred("CES0500000003")), lambda d: month(d) + ", г/г", 1),
        "y10": pick(fred("DGS10"), day),
        "fed": {"v": top[last], "low": low[max(low)], "prev": prev_top, "period": "на " + day(last)},
        "m2": pick({d: v / 1000 for d, v in m2.items()}, month),
    }
    m["m2"]["yoy"] = yoy(m2)[max(yoy(m2))]
    for k in ("nfp",):
        m[k]["v"], m[k]["prev"] = int(m[k]["v"]), int(m[k]["prev"])
    return m

def volatility():
    out = {}
    for key, vix, index in (("es", "VIXCLS", "SP500"), ("nq", "VXNCLS", "NASDAQ100")):
        v, px = fred(vix), fred(index)
        closes = [px[d] for d in sorted(px)][-21:]
        r = [math.log(b / a) for a, b in zip(closes, closes[1:])]
        out[key] = {"v": v[max(v)], "date": day(max(v)),
                    "drift": round(statistics.mean(r) * 252 * 100, 1),
                    "rv": round(statistics.stdev(r) * math.sqrt(252) * 100, 1)}
    return out

if __name__ == "__main__":
    data = {"updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "note": "авто из FRED", "m": build(), "vol": volatility()}
    path = pathlib.Path(__file__).with_name("data.js")
    path.write_text("window.ADIS_DATA=" + json.dumps(data, ensure_ascii=False) + ";\n", encoding="utf-8")
    print("Готово:", path)
