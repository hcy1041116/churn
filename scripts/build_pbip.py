"""產生 Power BI 專案（.pbip）到 powerbi/：語意模型用 TMDL，報表用 PBIR（頁面在 pbip_pages.py）。

資料讀 export_for_tableau.py 輸出的 tableau/churn_dashboard.csv，和 Tableau 用同一份。
powerbi/ 由這支程式產生，要改報表就改程式再重跑；--force 會整個覆蓋 powerbi/。

用法：uv run scripts/build_pbip.py --force
"""
import argparse
import hashlib
import json
import shutil
import uuid
from pathlib import Path

from pbip_pages import THEME, pages

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "powerbi"
NAME = "ChurnReport"
# 公開的 repo 放範例路徑；打開後到「編輯參數」改成自己電腦上 tableau/ 的路徑
DATA_FOLDER = "C:\\path\\to\\churn\\tableau\\"
NS = uuid.UUID("0c2d7c55-3f0e-4b52-9a53-6f3f1d1f7a10")   # 固定命名空間：重跑時 lineageTag 不變
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"

TEXT, INT, NUM = ("type text", "string"), ("Int64.Type", "int64"), ("type number", "double")
COLUMNS = {
    "客戶編號": TEXT, "合約類型": TEXT, "付款方式": TEXT, "網路服務": TEXT, "使用月數分組": TEXT, "客群": TEXT, "狀態": TEXT,
    "風險等級": TEXT, "挽留名單": TEXT, "風險因子數": TEXT, "線上安全": TEXT, "技術支援": TEXT, "流失人數": INT, "使用月數": INT,
    "月營收": NUM, "預測流失機率": NUM}
# 原始資料是英文，報表用中文：來源欄 → (新欄名, 對照)
RENAME = {
    "合約類型": ("合約", {"Month-to-month": "月租", "One year": "一年約", "Two year": "兩年約"}),
    "付款方式": ("付款", {"Electronic check": "電子支票", "Mailed check": "紙本支票",
                      "Bank transfer (automatic)": "銀行自動轉帳", "Credit card (automatic)": "信用卡自動扣款"}),
    "網路服務": ("網路", {"Fiber optic": "光纖", "DSL": "DSL", "No": "無網路服務"}),
}
# 同一張表裡，欄位和量值不能同名，否則 Power BI Desktop 打不開專案（2026-12-24 實測），所以這兩欄改名
FACT_NAME = {"流失人數": "是否流失", "月營收": "月費"}
MONEY, MONEY2, PCT, COUNT = r"\$#,0", r"\$#,0.00", "0.0%", "#,0"


def tone(above, below, same):
    """只剩一類（例如篩選到只有月租）時等於整體，用灰色。"""
    return f'VAR r = [流失率] RETURN IF ( NOT ISBLANK ( r ), SWITCH ( TRUE (), ABS ( r - [整體流失率] ) < 0.000001, "{same}", r > [整體流失率], "{above}", "{below}" ) )'


def by_factor(expr, negate=False):
    """風險因子表的每一列各自對應一個欄位條件。"""
    op = "<>" if negate else "="
    rows = [("電子支票付款", "付款方式", "Electronic check"), ("月租合約", "合約類型", "Month-to-month"),
            ("有網路但沒有線上安全", "線上安全", "No"), ("光纖網路", "網路服務", "Fiber optic"),
            ("使用 12 個月以內", "使用月數分組", "0-12 個月"), ("有網路但沒有技術支援", "技術支援", "No")]
    body = ",\n".join(f"    \"{n}\", CALCULATE ( {expr}, '客戶'[{c}] {op} \"{v}\" )" for n, c, v in rows)
    return f"SWITCH ( SELECTEDVALUE ( '風險因子'[因子] ),\n{body} )"


MEASURES = [
    ("客戶數", "COUNTROWS ( '客戶' )", COUNT, ""),
    ("流失人數", "SUM ( '客戶'[是否流失] )", COUNT, ""),
    ("流失率", "DIVIDE ( [流失人數], [客戶數] )", PCT, "這批客戶的流失比例；資料沒有時間欄位，不是月流失率"),
    ("整體流失率", "CALCULATE ( [流失率], ALLSELECTED ( '客戶' ) )", PCT, "目前篩選範圍的整體，長條上色的比較基準"),
    ("整體流失率全體", "CALCULATE ( [流失率], ALL ( '客戶' ) )", PCT, "不受篩選影響的全體流失率"),
    ("流失率 長條顏色", tone("#E66C37", "#118DFF", "#8A93A0"), "", "高於整體橘色，低於整體藍色"),
    ("流失率 字色", tone("#B84A12", "#0F6CBD", "#5F6875"), "", "小字用深一點的同色系，對比 4.5:1 以上"),
    ("預測流失率", "AVERAGE ( '客戶'[預測流失機率] )", PCT, "交叉驗證 out-of-fold 機率的平均"),
    ("月營收", "SUM ( '客戶'[月費] )", MONEY, "每位客戶的月費加總"),
    ("流失月營收", "SUMX ( '客戶', '客戶'[月費] * '客戶'[是否流失] )", MONEY, "流失客戶的月費加總"),
    ("流失月營收率", "DIVIDE ( [流失月營收], [月營收] )", PCT, ""),
    ("客戶數占比", "DIVIDE ( [客戶數], CALCULATE ( [客戶數], ALLSELECTED ( '客戶' ) ) )", PCT, ""),
    ("流失月營收占比", "DIVIDE ( [流失月營收], CALCULATE ( [流失月營收], ALLSELECTED ( '客戶' ) ) )", PCT, ""),
    ("客戶數占比全體", "DIVIDE ( [客戶數], CALCULATE ( [客戶數], ALL ( '客戶' ) ) )", PCT, ""),
    ("流失月營收占比全體", "DIVIDE ( [流失月營收], CALCULATE ( [流失月營收], ALL ( '客戶' ) ) )", PCT, ""),
    ("平均使用月數", "AVERAGE ( '客戶'[使用月數] )", "0.0", ""),
    ("使用月數（名單）", "MAX ( '客戶'[使用月數] )", "0", "名單上單一客戶的使用月數"),
    ("平均月費", "AVERAGE ( '客戶'[月費] )", MONEY2, ""),
    ("高風險人數", "COUNTROWS ( FILTER ( '客戶', '客戶'[預測流失機率] >= 0.5 ) ) + 0", COUNT, "預測流失機率 50% 以上"),
    ("高風險人數率", "DIVIDE ( [高風險人數], [客戶數] )", PCT, ""),
    ("風險加權月營收", "SUMX ( '客戶', '客戶'[月費] * '客戶'[預測流失機率] )", MONEY, "預測流失機率 × 月費，加總。用來排優先順序，不是未來會損失的金額"),
    ("風險加權月費", "[風險加權月營收]", MONEY2, "名單上單一客戶的金額，顯示到分"),
    ("風險加權月營收率", "DIVIDE ( [風險加權月營收], [月營收] )", PCT, ""),
    ("因子 客戶占比", "DIVIDE ( " + by_factor("[客戶數]") + ",\n[客戶數] )", PCT, ""),
    ("因子 流失率", by_factor("[流失率]"), PCT, ""),
    ("因子 沒有時流失率", by_factor("[流失率]", negate=True), PCT, ""),
]


def tag(*parts):
    return str(uuid.uuid5(NS, "/".join(parts)))


def q(name):
    return "'" + name.replace("'", "''") + "'"


def indent(text, n):
    return "\n".join("\t" * n + line if line.strip() else "" for line in text.splitlines())


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.rstrip("\n") + "\n", encoding="utf-8")


def write_json(path, obj):
    write(path, json.dumps(obj, ensure_ascii=False, indent=2))


def customers_m():
    names = ", ".join(f'"{c}"' for c in COLUMNS)
    types = ", ".join(f'{{"{c}", {t[0]}}}' for c, t in COLUMNS.items())
    ren = ", ".join(f'{{"{a}", "{b}"}}' for a, b in FACT_NAME.items())
    steps, prev = [f"    Renamed = Table.RenameColumns(Typed, {{{ren}}})"], "Renamed"
    for i, (src, (new, mapping)) in enumerate(RENAME.items()):
        rec = ", ".join(f'#"{k}" = "{v}"' for k, v in mapping.items())
        steps.append(f'    Zh{i} = Table.AddColumn({prev}, "{new}", each Record.Field([{rec}], [{src}]), type text)')
        prev = f"Zh{i}"
    return f'''let
    Source = Csv.Document(File.Contents(DataFolder & "churn_dashboard.csv"),
                          [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Picked = Table.SelectColumns(Promoted, {{{names}}}),
    Typed = Table.TransformColumnTypes(Picked, {{{types}}}, "en-US"),
''' + ",\n".join(steps) + f"\nin\n    {prev}"


def column(table, name, dtype, source=None, extra=()):
    fmt = {"double": MONEY2 if name == "月費" else "0.0000", "int64": "0"}.get(dtype)
    return "\n".join([f"\tcolumn {q(name)}", f"\t\tdataType: {dtype}"] + ([f"\t\tformatString: {fmt}"] if fmt else [])
                     + [f"\t\tlineageTag: {tag(table, name)}", "\t\tsummarizeBy: none", *extra, f"\t\tsourceColumn: {source or name}", ""])


def build_model():
    sm = OUT / f"{NAME}.SemanticModel"
    write_json(sm / "definition.pbism", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
        "version": "4.2", "settings": {}})
    d = sm / "definition"
    write(d / "database.tmdl", "database\n\tcompatibilityLevel: 1600\n")
    write(d / "model.tmdl", "\n".join([
        "model Model", "\tculture: zh-TW", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", "\tsourceQueryCulture: zh-TW",
        "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
        'annotation PBI_QueryOrder = ["客戶","DataFolder"]', "", "annotation __PBI_TimeIntelligenceEnabled = 0", "",
        "ref table '客戶'", "ref table '風險因子'", ""]))
    write(d / "expressions.tmdl", "\n".join([
        f'expression DataFolder = "{DATA_FOLDER}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]',
        f"\tlineageTag: {tag('expr', 'DataFolder')}", "", "\tannotation PBI_ResultType = Text", ""]))
    out = ["table '客戶'", f"\tlineageTag: {tag('客戶')}", ""]
    for name, dax, fmt, desc in MEASURES:
        out.append((f"\t/// {desc}\n" if desc else "") + f"\tmeasure {q(name)} ="
                   + (f"\n{indent(dax, 3)}" if "\n" in dax else f" {dax}"))
        out += ([f"\t\tformatString: {fmt}"] if fmt else []) + [f"\t\tlineageTag: {tag('measure', name)}", ""]
    out += [column("客戶", FACT_NAME.get(c, c), t[1]) for c, t in COLUMNS.items()]
    out += [column("客戶", new, "string") for new, _ in RENAME.values()]
    out += ["\tpartition '客戶' = m", "\t\tmode: import", "\t\tsource =", indent(customers_m(), 3), "",
            "\tannotation PBI_ResultType = Table", ""]
    write(d / "tables" / "客戶.tmdl", "\n".join(out))
    names = [line.split('"')[1] for line in by_factor("x").splitlines()[1:]]
    src = 'DATATABLE ( "因子", STRING, { ' + ", ".join(f'{{ "{n}" }}' for n in names) + " } )"
    write(d / "tables" / "風險因子.tmdl", "\n".join([
        "table '風險因子'", f"\tlineageTag: {tag('風險因子')}", "",
        column("風險因子", "因子", "string", "[因子]", ("\t\tisNameInferred",)),
        "\tpartition '風險因子' = calculated", "\t\tmode: import", "\t\tsource =", indent(src, 3), ""]))


def build_report():
    rp = OUT / f"{NAME}.Report"
    write_json(rp / "definition.pbir", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
        "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    d = rp / "definition"
    write_json(d / "version.json", {"$schema": f"{SCHEMA}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    # 主題檔名加內容雜湊：Power BI 依檔名快取主題，內容改了檔名就跟著換
    tname = f"Churn-{hashlib.sha1(json.dumps(THEME, ensure_ascii=False).encode()).hexdigest()[:8]}.json"
    write_json(rp / "StaticResources" / "RegisteredResources" / tname, {**THEME, "name": tname})
    write_json(d / "report.json", {
        "$schema": f"{SCHEMA}/report/2.0.0/schema.json",
        "themeCollection": {"customTheme": {"name": tname, "reportVersionAtImport": "5.55", "type": "RegisteredResources"}},
        "objects": {"outspacePane": [{"properties": {"expanded": {"expr": {"Literal": {"Value": "false"}}}}}]},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": tname, "path": tname, "type": "CustomTheme"}]}]})
    ps = pages()
    write_json(d / "pages" / "pages.json", {"$schema": f"{SCHEMA}/pagesMetadata/1.0.0/schema.json",
                                            "pageOrder": [p["name"] for p in ps], "activePageName": ps[0]["name"]})
    for p in ps:
        page = {"$schema": f"{SCHEMA}/page/2.0.0/schema.json", "name": p["name"], "displayName": p["displayName"],
                "displayOption": "FitToPage", "height": 720, "width": 1280}
        if p.get("filters"):
            page["filterConfig"] = {"filters": p["filters"]}
        write_json(d / "pages" / p["name"] / "page.json", page)
        for v in p["visuals"]:
            write_json(d / "pages" / p["name"] / "visuals" / v["name"] / "visual.json",
                       {"$schema": f"{SCHEMA}/visualContainer/2.0.0/schema.json", **v})
    write_json(OUT / f"{NAME}.pbip", {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json",
        "version": "1.0", "artifacts": [{"report": {"path": f"{NAME}.Report"}}], "settings": {"enableAutoRecovery": True}})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="powerbi/ 已經存在時照樣覆蓋")
    if OUT.exists():
        if not ap.parse_args().force:
            raise SystemExit("powerbi/ 已經存在。確定要覆蓋（Power BI 裡手動改的會不見）就加 --force")
        shutil.rmtree(OUT)
    build_model()
    build_report()
    print(f"寫好 {OUT}")


if __name__ == "__main__":
    main()
