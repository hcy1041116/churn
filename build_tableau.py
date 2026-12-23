"""產生 Tableau 工作簿 tableau/churn.twbx（工作簿和資料打包在一起，換電腦也能直接開）。

資料是 export_for_tableau.py 輸出的 tableau/churn_dashboard.csv，和 Power BI 用同一份。
兩頁儀表板：流失總覽、風險與挽留。長條橘色是流失率高於整體，藍色是低於整體。

Tableau Public 只接受擷取檔（.hyper），不能直接讀 CSV（2026-12-24 實測：打開時顯示「必須使用擷取」），
所以先用 Tableau 官方的 tableauhyperapi 把 CSV 轉成擷取檔，再一起打包。

用法：uv run --with tableauhyperapi build_tableau.py
"""
import csv
import sys
import uuid
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent
CSV = ROOT / "tableau" / "churn_dashboard.csv"
OUT = ROOT / "tableau" / "churn.twbx"
HYPER = ROOT / "tableau" / "churn_dashboard.hyper"
NS = uuid.UUID("6a0f3e0e-5f0c-4c55-8c39-0b8f1b1f2f10")
DS, CONN, OBJ = "federated.churn0dashboard", "textscan.churn0dashboard", "churn_dashboard.csv_0C1D2E3F40515263748596A7B8C9DAEB"
FONT = "Microsoft JhengHei"   # Tableau 的預設字型沒有中文，會換成襯線體
ORANGE, BLUE, GRAY, INK, INK2 = "#e66c37", "#118dff", "#8a93a0", "#252423", "#605e5c"

INT = {"客戶數", "流失人數", "流失率", "高風險人數", "使用月數", "平均使用月數", "區間排序", "等級排序"}
REAL = {"月營收", "流失月營收", "預測流失機率", "預期流失月營收", "平均月費"}
AVG = {"流失率", "預測流失機率", "平均使用月數", "平均月費"}
MILLION = 'c"$"#,##0,,.0M;-"$"#,##0,,.0M'
DOLLAR = 'c"$"#,##0;-"$"#,##0'
FMT = {"流失率": "p0.0%", "預測流失機率": "p0.0%", "月營收": MILLION, "流失月營收": MILLION, "預期流失月營收": MILLION,
       "客戶數": "n#,##0;-#,##0", "流失人數": "n#,##0;-#,##0", "平均月費": 'c"$"#,##0.00;-"$"#,##0.00', "平均使用月數": "n#,##0.0;-#,##0.0"}
ALIAS = {"合約類型": {"Month-to-month": "月租", "One year": "一年約", "Two year": "兩年約"},
         "付款方式": {"Electronic check": "電子支票", "Mailed check": "紙本支票", "Bank transfer (automatic)": "銀行自動轉帳",
                  "Credit card (automatic)": "信用卡自動扣款"},
         "網路服務": {"Fiber optic": "光纖", "DSL": "DSL", "No": "無網路服務"}}
# 整體流失率用 FIXED 算：不受圖上的分組影響
TONE = ("比整體", 'IF AVG([流失率]) > MIN({FIXED : AVG([流失率])}) THEN "高於整體" ELSE "低於整體" END')


def a(text):
    return escape(str(text), {"'": "&apos;", '"': "&quot;"})


def uid(*parts):
    return "{" + str(uuid.uuid5(NS, "/".join(parts))).upper() + "}"


def dtype(c):
    return "integer" if c in INT else "real" if c in REAL else "string"


def inst(c):
    """欄位在工作表裡的實例名稱：文字欄 none，度量 avg 或 sum，計算欄位 usr。"""
    if c == TONE[0]:
        return f"[usr:{c}:nk]"
    if dtype(c) == "string":
        return f"[none:{c}:nk]"
    return f"[{'avg' if c in AVG else 'sum'}:{c}:qk]"


def full(c):
    return f"[{DS}].{inst(c)}"


CAPTION = {"預期流失月營收": "風險加權月營收"}   # CSV 的欄名不改，舊的工作簿才不會壞


def column_xml(c):
    if c == TONE[0]:
        return f"<column caption='{c}' datatype='string' name='[{c}]' role='measure' type='nominal'><calculation class='tableau' formula='{a(TONE[1])}' /></column>"
    if dtype(c) == "string":
        al = "".join(f"<alias key='{a(chr(34) + k + chr(34))}' value='{v}' />" for k, v in ALIAS.get(c, {}).items())
        body = f"<aliases>{al}</aliases>" if al else ""
        return f"<column datatype='string' name='[{c}]' role='dimension' type='nominal'>{body}</column>"
    agg = " aggregation='Avg'" if c in AVG else ""
    fmt = f" default-format='{a(FMT[c])}'" if c in FMT else ""
    cap = f" caption='{CAPTION[c]}'" if c in CAPTION else ""
    return f"<column{agg}{cap} datatype='{dtype(c)}'{fmt} name='[{c}]' role='measure' type='quantitative' />"


def instance_xml(c):
    n = inst(c)
    d = {"usr": "User", "non": "None", "avg": "Avg", "sum": "Sum"}[n[1:4]]
    return f"<column-instance column='[{c}]' derivation='{d}' name='{n}' pivot='key' type='{'quantitative' if n.endswith('qk]') else 'nominal'}' />"


def datasource(cols):
    listing = "".join(f"<column datatype='{dtype(c)}' name='{c}' ordinal='{i}' />" for i, c in enumerate(cols))
    rel = (f"<relation connection='{CONN}' name='churn_dashboard.csv' table='[churn_dashboard#csv]' type='table'>"
           f"<columns character-set='UTF-8' header='yes' locale='zh_TW' separator=','>{listing}</columns></relation>")
    rtype = {"string": 129, "integer": 20, "real": 5}
    agg = {"string": "Count", "integer": "Sum", "real": "Sum"}
    meta = "".join(
        f"<metadata-record class='column'><remote-name>{c}</remote-name><remote-type>{rtype[dtype(c)]}</remote-type>"
        f"<local-name>[{c}]</local-name><parent-name>[churn_dashboard.csv]</parent-name><remote-alias>{c}</remote-alias>"
        f"<ordinal>{i}</ordinal><local-type>{dtype(c)}</local-type><aggregation>{agg[dtype(c)]}</aggregation>"
        f"<contains-null>true</contains-null><object-id>[{OBJ}]</object-id></metadata-record>" for i, c in enumerate(cols))

    def palette(field, pairs):
        maps = "".join(f"<map to='{color}'><bucket>&quot;{v}&quot;</bucket></map>" for v, color in pairs)
        return f"<encoding attr='color' field='{inst(field)}' type='palette'>{maps}</encoding>"
    xmeta = (meta.replace("[churn_dashboard.csv]</parent-name>", "[Extract]</parent-name>")
             .replace(f"<object-id>[{OBJ}]</object-id>", "").replace("</ordinal>", "</ordinal><family>churn_dashboard.csv</family>"))
    extract = (f"<extract count='-1' enabled='true' object-id='' units='records'>"
               f"<connection access_mode='readonly' author-locale='zh_TW' class='hyper' dbname='Data/{HYPER.name}' default-settings='hyper' "
               f"schema='Extract' sslmode='' tablename='Extract' update-time='12/24/2026 04:00:00 AM' username='tableau_internal_user'>"
               f"<relation name='Extract' table='[Extract].[Extract]' type='table' /><metadata-records>{xmeta}</metadata-records></connection></extract>")
    return f"""<datasource caption='churn_dashboard' inline='true' name='{DS}' version='18.1'>
<connection class='federated'><named-connections><named-connection caption='churn_dashboard' name='{CONN}'>
<connection class='textscan' directory='Data' filename='churn_dashboard.csv' password='' server='' workgroup-auth-mode='as-is' />
</named-connection></named-connections>{rel}<metadata-records>{meta}</metadata-records></connection>
<aliases enabled='yes' />
<column caption='churn_dashboard.csv' datatype='table' name='[__tableau_internal_object_id__].[{OBJ}]' role='measure' type='quantitative' />
{"".join(column_xml(c) for c in [*cols, TONE[0]])}
{instance_xml(TONE[0])}{instance_xml("狀態")}
{extract}
<layout dim-ordering='alphabetic' measure-ordering='alphabetic' show-aliased-fields='true' show-structure='true' />
<style><style-rule element='mark'>{palette(TONE[0], [("高於整體", ORANGE), ("低於整體", BLUE)])}{palette("狀態", [("流失", ORANGE), ("留存", GRAY)])}</style-rule></style>
<semantic-values><semantic-value key='[Country].[Name]' value='&quot;Taiwan&quot;' /></semantic-values>
<object-graph><objects><object caption='churn_dashboard.csv' id='{OBJ}'><properties context=''>{rel}</properties><properties context='extract'><relation name='Extract' table='[Extract].[Extract]' type='table' /></properties></object></objects></object-graph>
</datasource>"""


def member_filter(c, value):
    return (f"<filter class='categorical' column='{full(c)}'><groupfilter function='member' level='{inst(c)}' "
            f"member='&quot;{value}&quot;' user:ui-domain='database' user:ui-enumeration='inclusive' user:ui-marker='enumerate' /></filter>")


def worksheet(name, title, used, rows, cols, color=None, sort=None, only=None, measures=None, style="", fontsize=9, bar=None):
    """used：用到的欄位。measures：文字表並列的度量。only：(欄位, 值) 篩選。sort：(維度, 度量, 列或欄)。"""
    fields = list(dict.fromkeys([*used, *([only[0]] if only else [])]))
    deps = "".join(column_xml(c) for c in fields) + "".join(instance_xml(c) for c in fields)
    flt, slices = "", []
    if measures:
        members = "".join(f"<groupfilter function='member' level='[:Measure Names]' member='&quot;{full(m)}&quot;' />" for m in measures)
        order = "".join(f"<bucket>&quot;{full(m)}&quot;</bucket>" for m in measures)
        flt += f"<filter class='categorical' column='[{DS}].[:Measure Names]'><groupfilter function='union' user:op='manual'>{members}</groupfilter></filter>"
        flt += f"<manual-sort column='[{DS}].[:Measure Names]' direction='ASC'><dictionary>{order}</dictionary></manual-sort>"
        slices.append(f"[{DS}].[:Measure Names]")
    if only:
        flt += member_filter(*only)
        slices.append(full(only[0]))
    if sort:
        dim, by, shelf = sort
        flt += (f"<shelf-sorts><shelf-sort-v2 dimension-to-sort='{full(dim)}' direction='DESC' is-on-innermost-dimension='true' "
                f"measure-to-sort-by='{full(by)}' shelf='{shelf}' /></shelf-sorts>")
    if slices:
        flt += "<slices>" + "".join(f"<column>{s}</column>" for s in slices) + "</slices>"
    enc = (f"<color column='{full(color)}' />" if color else "") + (f"<text column='[{DS}].[Multiple Values]' />" if measures else "")
    fixed = f"<format attr='mark-color' value='{bar}' />" if bar else ""
    runs = "".join(f"<run bold='{b}' fontcolor='{c}' fontname='{FONT}' fontsize='{s}'>{a(t)}</run>" for t, s, b, c in title)
    r_ = f"<run bold='true' fontcolor='{INK}' fontname='{FONT}' fontsize='{fontsize}'>"
    big = (f"<customized-label><formatted-text>{r_}&lt;</run>{r_}[{DS}].[Multiple Values]</run>{r_}&gt;</run></formatted-text></customized-label>"
           if measures and fontsize > 12 else "")
    return f"""<worksheet name='{name}'><layout-options><title><formatted-text>{runs}</formatted-text></title></layout-options><table>
<view><datasources><datasource caption='churn_dashboard' name='{DS}' /></datasources>
<datasource-dependencies datasource='{DS}'>{deps}</datasource-dependencies>{flt}<aggregation value='true' /></view>
<style>{style}<style-rule element='worksheet'><format attr='display-field-labels' scope='rows' value='false' /><format attr='display-field-labels' scope='cols' value='false' /></style-rule></style>
<panes><pane selection-relaxation-option='selection-relaxation-allow'><view><breakdown value='auto' /></view>
<mark class='{"Text" if measures else "Bar"}' />{f"<encodings>{enc}</encodings>" if enc else ""}{big}
<style><style-rule element='mark'><format attr='mark-labels-show' value='true' /><format attr='mark-labels-cull' value='true' />{fixed}</style-rule>
<style-rule element='datalabel'><format attr='font-size' value='{fontsize}' /></style-rule></style></pane></panes>
<rows>{rows}</rows><cols>{cols}</cols></table><simple-id uuid='{uid("ws", name)}' /></worksheet>"""


def head(title, sub):
    return [(title + "\n", 12, "true", INK), (sub, 9, "false", INK2)]


def hide_axis(measure, scope):
    return (f"<style-rule element='axis'><format attr='display' class='0' field='{full(measure)}' scope='{scope}' value='false' /></style-rule>"
            "<style-rule element='gridline'><format attr='line-visibility' value='off' /></style-rule>"
            "<style-rule element='table-div'><format attr='line-visibility' scope='rows' value='off' /><format attr='line-visibility' scope='cols' value='off' /></style-rule>")


def rate(name, dim, vertical=False, sort=True):
    m = "流失率"
    r, c = (full(m), full(dim)) if vertical else (full(dim), full(m))
    return worksheet(name, head(name, "流失率；橘色高於全體客戶，藍色低於全體客戶"), [dim, m, TONE[0]], r, c, color=TONE[0],
                     sort=(dim, m, "rows") if sort else None, style=hide_axis(m, "rows" if vertical else "cols"))


def amount(name, sub, dim, m, only=None, vertical=False, sort=True, color=None):
    r, c = (full(m), full(dim)) if vertical else (full(dim), full(m))
    return worksheet(name, head(name, sub), [dim, m, *([color] if color else [])], r, c, color=color, only=only, bar=None if color else ORANGE,
                     sort=(dim, m, "rows") if sort else None, style=hide_axis(m, "rows" if vertical else "cols"))


def actions(boards):
    """點長條就篩選同一頁的其他圖。"""
    out = ""
    for board, sheets in boards.items():
        for s in sheets:
            if s in ("指標", "各合約機率最高的客戶"):
                continue
            n = uuid.uuid5(NS, board + s).hex.upper()
            out += (f"<action caption='{board}：點{s}篩選' name='[Action_{n}]'><activation auto-clear='true' type='on-select' />"
                    f"<source dashboard='{board}' type='sheet' worksheet='{s}' /><command command='tsc:tsl-filter'>"
                    f"<param name='special-fields' value='all' /><param name='target' value='{board}' /></command></action>")
    return f"<actions>{out}</actions>"


def text_table(name, title, dims, measures, only=None, sort=None, fontsize=9, style=""):
    rows = "(" + " / ".join(full(d) for d in dims) + ")" if len(dims) > 1 else full(dims[0]) if dims else ""
    return worksheet(name, title, [*dims, *measures], rows, f"[{DS}].[:Measure Names]", measures=measures, only=only, sort=sort, fontsize=fontsize, style=style)


W, H = 1200, 800


def zone(i, x, y, w, h, name=None, text=None, bg="#ffffff", title=True, extra=""):
    pos = f"h='{round(h / H * 1e5)}' id='{i}' w='{round(w / W * 1e5)}' x='{round(x / W * 1e5)}' y='{round(y / H * 1e5)}'"
    style = (f"<zone-style><format attr='border-style' value='none' /><format attr='margin' value='0' />"
             f"<format attr='padding' value='8' /><format attr='background-color' value='{bg}' /></zone-style>")
    if text:
        runs = "".join(f"<run bold='{b}' fontcolor='{c}' fontname='{FONT}' fontsize='{s}'>{a(t)}</run>" for t, s, b, c in text)
        return f"<zone {pos} type-v2='text'><formatted-text>{runs}</formatted-text>{style}</zone>"
    return f"<zone {pos} name='{name}'{'' if title else chr(32) + 'show-title=' + chr(39) + 'false' + chr(39)} {extra}>{style}</zone>"


def dashboard(name, sub, note, zones):
    body = zone(3, 16, 8, 1168, 56, text=[(name + "　", 18, "true", INK), (sub, 10, "false", INK2)], bg="#f4f5f7")
    body += "".join(zone(10 + i, *z[:4], name=z[4], title=len(z) < 6) for i, z in enumerate(zones))
    body += zone(4, 16, 762, 1168, 32, text=[("資料來源：Kaggle Playground Series S6E3（合成資料）　金額單位：美元　｜　" + note, 8, "false", INK2)], bg="#f4f5f7")
    return (f"<dashboard name='{name}'><style><style-rule element='table'><format attr='background-color' value='#f4f5f7' /></style-rule></style>"
            f"<size maxheight='{H}' maxwidth='{W}' minheight='{H}' minwidth='{W}' sizing-mode='fixed' />"
            f"<zones><zone h='100000' id='2' type-v2='layout-basic' w='100000' x='0' y='0'>{body}</zone></zones>"
            f"<simple-id uuid='{uid('db', name)}' /></dashboard>")


def windows(sheets, boards, first=0):
    cards = ("<cards><edge name='left'><strip size='160'><card type='pages' /><card type='filters' /><card type='marks' /></strip></edge>"
             "<edge name='top'><strip size='2147483647'><card type='columns' /></strip><strip size='2147483647'><card type='rows' /></strip>"
             "<strip size='2147483647'><card type='title' /></strip></edge></cards>")
    out = "".join(f"<window class='worksheet' name='{n}'>{cards}<viewpoint><zoom type='entire-view' /></viewpoint><simple-id uuid='{uid('win', n)}' /></window>" for n in sheets)
    for i, (n, used) in enumerate(boards.items()):
        vp = "".join(f"<viewpoint name='{s}'>{'' if s == '各合約機率最高的客戶' else '<zoom type=' + chr(39) + 'entire-view' + chr(39) + ' />'}</viewpoint>" for s in used)
        out += (f"<window class='dashboard' {'maximized=' + chr(39) + 'true' + chr(39) if i == first else ''} name='{n}'><viewpoints>{vp}</viewpoints>"
                f"<active id='-1' /><simple-id uuid='{uid('win', n)}' /></window>")
    return f"<windows source-height='30'>{out}</windows>"


def workbook(first=0):
    with open(CSV, encoding="utf-8-sig") as f:
        cols = next(csv.reader(f))
    active = ("狀態", "留存")
    sheets = {
        "指標": text_table("指標", head("指標", ""), [], ["客戶數", "流失人數", "流失率", "月營收", "流失月營收"], fontsize=20),
        "合約類型": rate("合約類型", "合約類型"),
        "付款方式": rate("付款方式", "付款方式"),
        "使用月數": rate("使用月數", "使用月數分組", sort=False),
        "網路服務": rate("網路服務", "網路服務"),
        "各客群": text_table("各客群", head("各客群", "依流失月營收排序"), ["客群"],
                          ["客戶數", "平均使用月數", "平均月費", "流失率", "預測流失機率", "流失月營收"], sort=("客群", "流失月營收", "rows"),
                          style=f"<style-rule element='cell'><format attr='text-format' field='{full('流失月營收')}' value='{a(DOLLAR)}' /></style-rule>"),
        "風險因子數": rate("風險因子數", "風險因子數", vertical=True, sort=False),
        "流失月營收": amount("流失月營收", "依風險因子數；流失客戶的月費加總", "風險因子數", "流失月營收", vertical=True, sort=False),
        "風險加權月營收": amount("風險加權月營收", "還沒流失的客戶；預測流失機率 × 月費", "合約類型", "預期流失月營收", only=active),
        "各合約機率最高的客戶": text_table("各合約機率最高的客戶", head("各合約機率最高的客戶", "還沒流失的客戶，每種合約取 100 位，依預測流失機率排序"),
                             ["合約類型", "客戶編號", "客群", "風險因子數"], ["平均月費", "預測流失機率"], only=("挽留名單", "是"),
                             sort=("客戶編號", "預測流失機率", "rows")),
    }
    x2 = 608
    b1 = [(16, 72, 1168, 104, "指標", 0), (16, 184, 576, 186, "合約類型"), (x2, 184, 576, 186, "付款方式"),
          (16, 378, 576, 186, "使用月數"), (x2, 378, 576, 186, "網路服務"), (16, 572, 1168, 186, "各客群")]
    b2 = [(16, 72, 576, 224, "風險因子數"), (16, 304, 576, 224, "流失月營收"), (16, 536, 576, 222, "風險加權月營收"), (x2, 72, 576, 686, "各合約機率最高的客戶")]
    boards = {"流失總覽": [z[4] for z in b1], "風險與挽留": [z[4] for z in b2]}
    return f"""<?xml version='1.0' encoding='utf-8' ?>
<workbook original-version='18.1' source-build='2026.3.0 (20263.26.1022.1645)' source-platform='win' version='18.1' xmlns:user='http://www.tableausoftware.com/xml/user'>
<document-format-change-manifest><IntuitiveSorting /><IntuitiveSorting_SP2 /><ObjectModelEncapsulateLegacy /><ObjectModelExtractV2 /><ObjectModelTableType /><SchemaViewerObjectModel /><SheetIdentifierTracking /><SortTagCleanup /><WindowsPersistSimpleIdentifiers /></document-format-change-manifest>
<preferences><preference name='ui.encoding.shelf.height' value='24' /><preference name='ui.shelf.height' value='26' /></preferences>
<style><style-rule element='all'><format attr='font-family' value='{FONT}' /></style-rule></style>
<datasources>{datasource(cols)}</datasources>
{actions(boards)}
<worksheets>{"".join(sheets.values())}</worksheets>
<dashboards>{dashboard("流失總覽", "誰在流失、損失多少", "流失率是這批客戶的流失比例，資料沒有時間欄位，不能當成月流失率", b1)}{dashboard("風險與挽留", "中了幾個風險因子、先聯絡誰", "風險因子和流失有關，不代表是原因；風險加權月營收用來排順序，不是未來會損失的金額", b2)}</dashboards>
{windows(sheets, boards, first)}
</workbook>
"""


def write_hyper():
    """CSV → Tableau 擷取檔，欄位型態和工作簿裡寫的一樣。"""
    from tableauhyperapi import Connection, CreateMode, HyperProcess, SqlType, TableDefinition, TableName, Telemetry, escape_string_literal
    with open(CSV, encoding="utf-8-sig") as f:
        cols = next(csv.reader(f))
    sql = {"string": SqlType.text(), "integer": SqlType.big_int(), "real": SqlType.double()}
    table = TableDefinition(TableName("Extract", "Extract"), [TableDefinition.Column(c, sql[dtype(c)]) for c in cols])
    with HyperProcess(Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU, parameters={"log_config": ""}) as hyper:
        with Connection(hyper.endpoint, HYPER, CreateMode.CREATE_AND_REPLACE) as con:
            con.catalog.create_schema("Extract")
            con.catalog.create_table(table)
            n = con.execute_command(f"COPY {table.table_name} FROM {escape_string_literal(str(CSV))} "
                                    "WITH (FORMAT CSV, DELIMITER ',', HEADER, ENCODING 'utf-8')")
    print(f"擷取檔 {n:,} 列")


def main():
    write_hyper()
    xml = workbook(first=1 if "--page2" in sys.argv else 0)   # --page2：打開時停在第 2 頁（預覽用）
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr("churn.twb", xml)
        z.write(HYPER, f"Data/{HYPER.name}")
    print(f"寫好 {OUT}（{OUT.stat().st_size / 1e6:.1f} MB）")


if __name__ == "__main__":
    main()
