"""把 Tableau 工作簿裡的公式和篩選條件，拿到它打包的擷取檔（.hyper）上算，和直接從原始資料算的答案比對。

公式、篩選都從 tableau/churn.twbx 讀出來，不是另外抄一份。另外檢查：長條的顏色（高於整體橘、低於整體藍）、
每張長條圖都能點選連動、下拉篩選器會先套用再算整體、類別的中文名稱。
限制：這裡用 Hyper SQL 執行公式，不是 Tableau 自己算；標題、說明文字和版面也沒有檢查。改過工作簿之後，還要打開 Tableau 看畫面。

用法：uv run --with tableauhyperapi scripts/check_tableau.py
"""
import re
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from check_powerbi import ROOT, answers
from tableauhyperapi import Connection, HyperProcess, Telemetry

T = '"Extract"."Extract"'
FACTOR_HIT = {"電子支票付款": ("PaymentMethod", "Electronic check"), "月租合約": ("Contract", "Month-to-month"),
              "有網路但沒有線上安全": ("OnlineSecurity", "No"), "光纖網路": ("InternetService", "Fiber optic"),
              "使用 12 個月以內": ("tenure_group", "0-12 個月"), "有網路但沒有技術支援": ("TechSupport", "No")}
SOURCE = {"合約類型": "Contract", "付款方式": "PaymentMethod", "網路服務": "InternetService", "使用月數分組": "tenure_group",
          "客群": "客群", "風險因子數": "score", "狀態": "狀態", "挽留名單": "挽留名單", "客戶編號": "客戶編號"}


ALIAS = {"Month-to-month": "月租", "One year": "一年約", "Two year": "兩年約", "Electronic check": "電子支票", "Mailed check": "紙本支票",
         "Bank transfer (automatic)": "銀行自動轉帳", "Credit card (automatic)": "信用卡自動扣款", "Fiber optic": "光纖", "DSL": "DSL", "No": "無網路服務"}
COLORS = {"高於整體": "#e66c37", "低於整體": "#118dff", "等於整體": "#8a93a0", "流失": "#e66c37", "留存": "#8a93a0"}


def settings(root):
    """公式以外的設定：顏色、類別名稱、點選連動、下拉篩選器。回傳有問題的項目。"""
    bad, ds = [], root.find("datasources")
    got = {m.find("bucket").text.strip('"'): m.get("to") for m in ds.iter("map") if not m.find("bucket").text.startswith('"[')}
    if got != COLORS:
        bad.append(f"顏色：{got}")
    for al in ds.iter("alias"):
        if ALIAS.get(al.get("key").strip('"')) != al.get("value"):
            bad.append(f"類別名稱：{al.get('key')} 顯示成 {al.get('value')}")
    clickable = {(act.find("source").get("dashboard"), act.find("source").get("worksheet")) for act in root.iter("action")}
    kind = {ws.get("name"): ws.find("table/panes/pane/mark").get("class") for ws in root.iter("worksheet")}
    for db in root.iter("dashboard"):
        for z in db.iter("zone"):
            if z.get("name") and z.get("type-v2") != "filter" and kind[z.get("name")] == "Bar" and (db.get("name"), z.get("name")) not in clickable:
                bad.append(f"長條圖點了沒反應：{db.get('name')} {z.get('name')}")
    for ws in root.iter("worksheet"):
        for t in ws.iter("tooltip"):
            if t.get("column").endswith(":nk]"):
                bad.append(f"滑鼠提示放了類別欄位，圖會變空白：{ws.get('name')}")
    for db in root.iter("dashboard"):
        want = {z.get("param") for z in db.iter("zone") if z.get("type-v2") == "filter"}
        names = {z.get("name") for z in db.iter("zone") if z.get("name")}
        for ws in root.iter("worksheet"):
            have = {f.get("column") for f in ws.iter("filter") if f.get("context") == "true" and f.get("filter-group")}
            if ws.get("name") in names and have != want:
                bad.append(f"下拉篩選器沒有套用：{db.get('name')} {ws.get('name')}")
    return bad


def to_sql(formula):
    s = re.sub(r"\{FIXED : ([^}]+)\}", rf"(SELECT \1 FROM {T})", formula)
    s = re.sub(r"\bMIN\((\(SELECT .*?FROM \"Extract\"\.\"Extract\"\))\)", r"\1", s)   # FIXED 只有一個值，不用再取最小
    s = re.sub(r"\bIF (.+?) THEN", r"CASE WHEN \1 THEN", s).replace("ELSEIF", "WHEN")
    s = re.sub(r"\b(SUM|AVG)\(\[([^\]]+)\]\)", r'\1(CAST("\2" AS DOUBLE PRECISION))', s)
    s = re.sub(r"THEN \[([^\]]+)\] END", r'THEN CAST("\1" AS DOUBLE PRECISION) END', s)   # 整數取平均時 Hyper 只留 6 位小數
    return re.sub(r"\[([^\]]+)\]", r'"\1"', s)


def answer(d, total):
    """每個度量的答案，d 是這一格的客戶，total 是全部客戶。"""
    m = d["MonthlyCharges"]
    lost = (m * d["y"]).sum()
    out = {"客戶數": len(d), "流失人數": d["y"].sum(), "流失率": d["y"].mean(), "整體流失率": total["y"].mean(), "預測流失機率": d["p"].mean(), "預測流失率": d["p"].mean(),
           "比整體": "等於整體" if abs(d["y"].mean() - total["y"].mean()) < 1e-6 else "高於整體" if d["y"].mean() > total["y"].mean() else "低於整體",
           "月營收": m.sum(), "月費": m.sum(), "平均月費": m.mean(), "流失月營收": lost, "流失月營收率": lost / m.sum(), "平均使用月數": d["tenure"].mean(),
           "使用月數": d["tenure"].sum(), "客戶數占比": len(d) / len(total), "流失月營收占比": lost / (total["MonthlyCharges"] * total["y"]).sum(),
           "高風險人數": (d["p"] >= .5).sum(), "高風險人數率": (d["p"] >= .5).mean(), "風險加權月營收": (m * d["p"]).sum(),
           "風險加權月費": (m * d["p"]).sum(), "風險加權月營收率": (m * d["p"]).sum() / m.sum()}
    for n, (c, v) in FACTOR_HIT.items():
        hit = d[c] == v
        out |= {f"{n}｜客戶占比": hit.mean(), f"{n}｜有": d.loc[hit, "y"].mean(), f"{n}｜沒有": d.loc[~hit, "y"].mean()}
    return out


def main():
    d = answers()
    d["score"] = d["score"].astype(str) + " 個"
    d["狀態"] = d["y"].map({1: "流失", 0: "留存"})
    d["客戶編號"] = "C" + d["id"].astype(str)
    top = d[d["y"] == 0].sort_values(["p", "id"], ascending=[False, True]).groupby("Contract").head(100).index
    d["挽留名單"] = "否"
    d.loc[top, "挽留名單"] = "是"
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(ROOT / "tableau" / "churn.twbx") as z:
            z.extractall(tmp)
        root = ET.parse(Path(tmp) / "churn.twb").getroot()
        calc = {c.get("name")[1:-1]: c.find("calculation").get("formula") for c in root.find("datasources").iter("column")
                if c.find("calculation") is not None}
        used = {ws.get("name") for db in root.iter("dashboard") for ws in db.iter("zone") if ws.get("name")}
        n = bad = 0
        with HyperProcess(Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU, parameters={"log_config": ""}) as hyper, \
                Connection(hyper.endpoint, next(Path(tmp).rglob("*.hyper"))) as con:
            for ws in root.iter("worksheet"):
                assert ws.get("name") in used, f"沒有放進儀表板：{ws.get('name')}"
                inst = [re.fullmatch(r"\[(none|usr|sum|avg):(.+):(nk|qk)\]", c.get("name")).groups() for c in ws.iter("column-instance")]
                shelves = ws.find("table/rows").text or "", ws.find("table/cols").text or ""
                dims = [c for k, c, _ in inst if k == "none" and (f"[none:{c}:nk]" in "".join(shelves) or
                        any(f"[none:{c}:nk]" in e.get("column") for e in ws.iter("color")))]
                measures = [(k, c) for k, c, t in inst if t == "qk" or c == "比整體"]
                where = {}
                for f in ws.iter("filter"):
                    vals = [g.get("member").strip('"') for g in f.iter("groupfilter") if g.get("function") == "member"]
                    if vals and "Measure Names" not in f.get("column"):
                        where[re.search(r"none:(.+):nk", f.get("column")).group(1)] = vals
                exprs = [to_sql(calc[c]) if k == "usr" else f'{k.upper()}(CAST("{c}" AS DOUBLE PRECISION))' for k, c in measures]
                cond = " AND ".join(f'"{c}" IN (' + ", ".join(f"'{v}'" for v in vs) + ")" for c, vs in where.items()) or "TRUE"
                keys = [f'"{c}"' for c in dims]
                rows = con.execute_list_query(f"SELECT {', '.join(keys + exprs)} FROM {T} WHERE {cond}" + (f" GROUP BY {', '.join(keys)}" if keys else ""))
                part = d
                for c, vs in where.items():
                    part = part[part[SOURCE[c]].isin(vs)]
                want = {k if isinstance(k, tuple) else (k,): g for k, g in part.groupby([SOURCE[c] for c in dims])} if dims else {(): part}
                miss = 0
                if {tuple(r[:len(dims)]) for r in rows} != set(want):
                    miss += 1
                    print(f"NG  {ws.get('name')}：分組不一樣")
                for r in rows:
                    exp = answer(want[tuple(r[:len(dims)])], d)
                    for (_, c), v in zip(measures, r[len(dims):]):
                        n += 1
                        if isinstance(exp[c], str):
                            wrong = v != exp[c]
                        else:
                            wrong = v is None or abs(float(v) - exp[c]) > (0.01 if abs(exp[c]) > 10 else 1e-9)
                        if wrong:
                            miss += 1
                            print(f"NG  {ws.get('name')} {r[:len(dims)]} {c}：{v}，答案 {exp[c]}")
                bad += miss
                print(f"{'NG' if miss else 'OK'}  {ws.get('name')}：{len(rows)} 列 × {len(measures)} 個度量")
    problems = settings(root)
    for p in problems:
        print(f"NG  {p}")
    print(f"\n{n} 個數字和顏色，{bad} 項不一致；設定 {len(problems)} 個問題")
    bad += len(problems)
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
