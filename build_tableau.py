"""產生 Tableau 工作簿 tableau/churn.twbx（工作簿和資料打包在一起，換電腦也能直接開）。

資料是 export_for_tableau.py 輸出的 tableau/churn_dashboard.csv，和 Power BI 用同一份。
四頁儀表板，內容和 powerbi/ 的報表一樣：流失總覽、客群分析、風險因子數、挽留名單。
長條橘色是流失率高於整體，藍色是低於整體；整體跟著右上角的篩選器變。

Tableau Public 只接受擷取檔（.hyper），不能直接讀 CSV（2026-12-24 實測：打開時顯示「必須使用擷取」），
所以先用 Tableau 官方的 tableauhyperapi 把 CSV 轉成擷取檔，再一起打包。

用法：uv run --with tableauhyperapi build_tableau.py [--page 1~4]（--page：打開時停在第幾頁，預覽用）
"""
import argparse
import csv
import re
import uuid
import zipfile
from pathlib import Path
from urllib.parse import quote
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
MILLION, MILLION1 = 'c"$"#,##0,,.00M;-"$"#,##0,,.00M', 'c"$"#,##0,,.0M;-"$"#,##0,,.0M'
DOLLAR = 'c"$"#,##0;-"$"#,##0'
FMT = {"流失率": "p0.0%", "預測流失機率": "p0.0%", "月營收": MILLION, "流失月營收": MILLION, "預期流失月營收": MILLION,
       "客戶數": "n#,##0;-#,##0", "流失人數": "n#,##0;-#,##0", "平均月費": 'c"$"#,##0.00;-"$"#,##0.00', "平均使用月數": "n#,##0.0;-#,##0.0",
       "使用月數": "n#,##0;-#,##0"}
ALIAS = {"合約類型": {"Month-to-month": "月租", "One year": "一年約", "Two year": "兩年約"},
         "付款方式": {"Electronic check": "電子支票", "Mailed check": "紙本支票", "Bank transfer (automatic)": "銀行自動轉帳",
                  "Credit card (automatic)": "信用卡自動扣款"},
         "網路服務": {"Fiber optic": "光纖", "DSL": "DSL", "No": "無網路服務"}}
# 6 個風險因子的條件，和 churn_features.py 的 RISK_FACTORS 一樣。順序照有這個因子時的流失率，由高到低
FACTORS = {"使用 12 個月以內": "[使用月數分組] = '0-12 個月'", "電子支票付款": "[付款方式] = 'Electronic check'",
           "月租合約": "[合約類型] = 'Month-to-month'", "光纖網路": "[網路服務] = 'Fiber optic'",
           "有網路但沒有線上安全": "[線上安全] = 'No'", "有網路但沒有技術支援": "[技術支援] = 'No'"}
# 計算欄位：名稱 → (公式, 格式)。FIXED 不受圖上的分組和點選影響，只受情境篩選（右上角的篩選器）影響，
# 等於 Power BI 的 ALLSELECTED
OVERALL = "MIN({FIXED : AVG([流失率])})"
CALC = {
    "整體流失率": (OVERALL, "p0.0%"),
    "預測流失率": ("AVG([預測流失機率])", "p0.0%"),
    "客戶數占比": ("SUM([客戶數]) / MIN({FIXED : SUM([客戶數])})", "p0.0%"),
    "流失月營收占比": ("SUM([流失月營收]) / MIN({FIXED : SUM([流失月營收])})", "p0.0%"),
    "流失月營收率": ("SUM([流失月營收]) / SUM([月營收])", "p0.0%"),
    "高風險人數率": ("SUM([高風險人數]) / SUM([客戶數])", "p0.0%"),
    "風險加權月營收": ("SUM([月營收] * [預測流失機率])", 'c"$"#,##0,,.00M;-"$"#,##0,,.00M'),
    "風險加權月營收率": ("SUM([月營收] * [預測流失機率]) / SUM([月營收])", "p0.0%"),
    "月費": ("SUM([月營收])", 'c"$"#,##0.00;-"$"#,##0.00'),
    "風險加權月費": ("SUM([月營收] * [預測流失機率])", 'c"$"#,##0.00;-"$"#,##0.00'),
    **{f"{n}｜客戶占比": (f"SUM(IF {c} THEN 1 ELSE 0 END) / SUM([客戶數])", "p0.0%") for n, c in FACTORS.items()},
    **{f"{n}｜有": (f"AVG(IF {c} THEN [流失率] END)", "p0.0%") for n, c in FACTORS.items()},
    **{f"{n}｜沒有": (f"AVG(IF NOT ({c}) THEN [流失率] END)", "p0.0%") for n, c in FACTORS.items()},
}
TONE = ("比整體", f"IF ABS(AVG([流失率]) - {OVERALL}) < 0.000001 THEN '等於整體' ELSEIF AVG([流失率]) > {OVERALL} THEN '高於整體' ELSE '低於整體' END")
CAPTION = {"流失月營收占比": "占流失月營收", **{f"{n}｜客戶占比": n for n in FACTORS}}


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
    if c in CALC:
        return f"[usr:{c}:qk]"
    if dtype(c) == "string":
        return f"[none:{c}:nk]"
    return f"[{'avg' if c in AVG else 'sum'}:{c}:qk]"


def full(c):
    return f"[{DS}].{inst(c)}"


def column_xml(c):
    if c == TONE[0]:
        return f"<column caption='{c}' datatype='string' name='[{c}]' role='measure' type='nominal'><calculation class='tableau' formula='{a(TONE[1])}' /></column>"
    if c in CALC:
        formula, fmt = CALC[c]
        cap = f" caption='{CAPTION[c]}'" if c in CAPTION else ""
        return (f"<column{cap} datatype='real' default-format='{a(fmt)}' name='[{c}]' role='measure' type='quantitative'>"
                f"<calculation class='tableau' formula='{a(formula)}' /></column>")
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
    share_palette = ("<encoding attr='color' field='[:Measure Names]' type='palette'>" + "".join(
        f"<map to='{color}'><bucket>&quot;{full(m)}&quot;</bucket></map>" for m, color in (("客戶數占比", GRAY), ("流失月營收占比", ORANGE)))
        + "</encoding>")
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
{"".join(column_xml(c) for c in [*cols, *CALC, TONE[0]])}
{instance_xml(TONE[0])}{instance_xml("狀態")}{instance_xml("客戶數占比")}{instance_xml("流失月營收占比")}
{extract}
<layout dim-ordering='alphabetic' measure-ordering='alphabetic' show-aliased-fields='true' show-structure='true' />
<style><style-rule element='mark'>{palette(TONE[0], [("高於整體", ORANGE), ("低於整體", BLUE), ("等於整體", GRAY)])}{palette("狀態", [("流失", ORANGE), ("留存", GRAY)])}{share_palette}</style-rule></style>
<semantic-values><semantic-value key='[Country].[Name]' value='&quot;Taiwan&quot;' /></semantic-values>
<object-graph><objects><object caption='churn_dashboard.csv' id='{OBJ}'><properties context=''>{rel}</properties><properties context='extract'><relation name='Extract' table='[Extract].[Extract]' type='table' /></properties></object></objects></object-graph>
</datasource>"""


# 滑鼠停在圖上時顯示的定義，和 Power BI 的「?」說明一樣
RATE_INFO = "流失率＝流失人數 ÷ 客戶數。資料沒有時間欄位，所以是這批客戶的流失比例，不是月流失率。"
TONE_INFO = RATE_INFO + "橘色高於所選範圍的整體流失率，藍色低於整體。"
LOST_INFO = "流失月營收＝流失客戶的月費加總。"
PRED_INFO = "預測流失率是 5 折交叉驗證的 out-of-fold 機率平均。"
SEG_INFO = "客群由 KMeans 分出來，再依流失率和月費取名。" + PRED_INFO
FACTOR_INFO = "用一半客戶挑出和流失關聯最強（Cramér's V 最大）的 6 個特徵，再用另一半客戶檢查：只看風險因子數排序的 AUC 是 0.890，模型是 0.917。"
WEIGHT_INFO = "風險加權月營收＝每位客戶的預測流失機率 × 月費，加總。用來比較哪裡的風險集中、排優先順序；資料沒有預測期間，不能當成未來會損失的金額。"
LIST_INFO = "全體機率最高的客戶幾乎都是月租、光纖、電子支票、剛加入的人，所以分合約取，才看得到長約裡也有人可能離開。"


def member_filter(c, values):
    members = "".join(f"<groupfilter function='member' level='{inst(c)}' member='&quot;{v}&quot;' />" for v in values)
    return (f"<filter class='categorical' column='{full(c)}'><groupfilter function='union' user:ui-domain='database' "
            f"user:ui-enumeration='inclusive' user:ui-marker='enumerate'>{members}</groupfilter></filter>")


def quick_filter(c, group):
    """右上角的下拉篩選器。context：先篩選再算 FIXED；filter-group：同一頁的圖共用。"""
    return (f"<filter class='categorical' column='{full(c)}' context='true' filter-group='{group}'><groupfilter function='level-members' "
            f"level='{inst(c)}' user:ui-enumeration='all' user:ui-marker='enumerate' /></filter>")


def with_sources(fields):
    """計算欄位的公式用到的欄位也要宣告。"""
    out = list(fields)
    for c in fields:
        formula = TONE[1] if c == TONE[0] else CALC[c][0] if c in CALC else ""
        out += re.findall(r"\[([^\]]+)\]", formula)
    return list(dict.fromkeys(out))


def worksheet(name, title, used, rows, cols, color=None, sort=None, only=(), quick=(), measures=None, mark="Bar", text=(), label="",
              style="", fontsize=9, bar=None, row_labels=False, hover=(), info=""):
    """used：用到的欄位。measures：並列的度量（Measure Names）。only：[(欄位, [值])] 固定篩選。quick：[(欄位, 群組編號)] 下拉篩選器。
    sort：(維度, 度量)，由大到小。text：放在文字標記上的度量，label 是它的排版。
    hover：滑鼠提示列出的欄位，info 是提示最下面的定義。"""
    fields = list(dict.fromkeys([*used, *(c for c, _ in only), *(c for c, _ in quick)]))
    deps = "".join(column_xml(c) for c in with_sources(fields)) + "".join(instance_xml(c) for c in fields)
    flt = sorts = ""
    slices = [full(c) for c, _ in (*only, *quick)]
    names = f"[{DS}].[:Measure Names]"
    if measures:
        members = "".join(f"<groupfilter function='member' level='[:Measure Names]' member='&quot;{full(m)}&quot;' />" for m in measures)
        order = "".join(f"<bucket>&quot;{full(m)}&quot;</bucket>" for m in measures)
        flt += f"<filter class='categorical' column='{names}'><groupfilter function='union' user:op='manual'>{members}</groupfilter></filter>"
        sorts += f"<manual-sort column='{names}' direction='ASC'><dictionary>{order}</dictionary></manual-sort>"
        slices.append(names)
    flt += "".join(member_filter(*f) for f in only) + "".join(quick_filter(*f) for f in quick)
    if sort:
        sorts = f"<computed-sort column='{full(sort[0])}' direction='DESC' using='{full(sort[1])}' />" + sorts
    if slices:
        sorts += "<slices>" + "".join(f"<column>{s}</column>" for s in slices) + "</slices>"
    enc = f"<color column='{names if color == ':Measure Names' else full(color)}' />" if color else ""
    enc += f"<text column='[{DS}].[Multiple Values]' />" if measures and mark == "Text" else ""
    enc += "".join(f"<text column='{full(m)}' />" for m in text)
    enc += "".join(f"<tooltip column='{full(m)}' />" for m in hover if full(m) not in rows + cols and m != color)   # 已經在圖上的欄位不能再放，否則整張圖空白
    if hover or info:
        def tip(t, color, bold="false"):
            return f"<run bold='{bold}' fontcolor='{color}' fontname='{FONT}' fontsize='9'>{a(t)}</run>"
        label = ("<customized-tooltip show-buttons='false'><formatted-text>"
                 + "".join(tip(("\n" if i else "") + f"{CAPTION.get(m, m)}　", INK2) + tip(f"<{full(m)}>", INK, "true") for i, m in enumerate(hover))
                 + tip(("\n" if hover and info else "") + info, INK2) + "</formatted-text></customized-tooltip>") + label
    fixed = f"<format attr='mark-color' value='{bar}' />" if bar else ""
    runs = "".join(f"<run bold='{b}' fontcolor='{c}' fontname='{FONT}' fontsize='{s}'>{a(t)}</run>" for t, s, b, c in title)
    return f"""<worksheet name='{name}'><layout-options><title><formatted-text>{runs}</formatted-text></title></layout-options><table>
<view><datasources><datasource caption='churn_dashboard' name='{DS}' /></datasources>
<datasource-dependencies datasource='{DS}'>{deps}</datasource-dependencies>{flt}{sorts}<aggregation value='true' /></view>
<style>{style}<style-rule element='worksheet'><format attr='display-field-labels' scope='rows' value='{str(row_labels).lower()}' /><format attr='display-field-labels' scope='cols' value='false' /></style-rule></style>
<panes><pane selection-relaxation-option='selection-relaxation-allow'><view><breakdown value='auto' /></view>
<mark class='{mark}' />{f"<encodings>{enc}</encodings>" if enc else ""}{label}
<style><style-rule element='mark'><format attr='mark-labels-show' value='true' /><format attr='mark-labels-cull' value='true' />{fixed}</style-rule>
<style-rule element='datalabel'><format attr='font-size' value='{fontsize}' /></style-rule></style></pane></panes>
<rows>{rows}</rows><cols>{cols}</cols></table><simple-id uuid='{uid("ws", name)}' /></worksheet>"""


def head(title, sub):
    return [(title + "\n", 12, "true", INK), (sub, 9, "false", INK2)]


NO_LINES = ("<style-rule element='gridline'><format attr='line-visibility' value='off' /></style-rule>"
            "<style-rule element='table-div'><format attr='line-visibility' scope='rows' value='off' /><format attr='line-visibility' scope='cols' value='off' /></style-rule>")


def hide_axis(field, scope):
    return f"<style-rule element='axis'><format attr='display' class='0' field='{field}' scope='{scope}' value='false' /></style-rule>" + NO_LINES


def bars(name, title, dim, m, vertical=False, sort=True, color=None, style="", hover=(), **kw):
    r, c = (full(m), full(dim)) if vertical else (full(dim), full(m))
    return worksheet(name, title, [dim, m, *([color] if color else []), *hover], r, c, color=color, hover=[dim, *([color] if color == "狀態" else []), m, *hover], **kw,
                     bar=None if color else ORANGE, sort=(dim, m) if sort else None, style=hide_axis(full(m), "rows" if vertical else "cols") + style)


def rate(name, dim, title=None, sub="流失率；橘色高於整體，藍色低於整體", **kw):
    return bars(name, head(title or name, sub), dim, "流失率", color=TONE[0], hover=["客戶數", "流失月營收"], info=TONE_INFO, **kw)


def share(name, dim, sort=False):
    """人數占比（灰）和流失月營收占比（橘）並排：橘色比灰色高，代表這群人造成的損失比人數多。"""
    ms = ["客戶數占比", "流失月營收占比"]
    names = f"[{DS}].[:Measure Names]"
    title = [("客戶數和流失月營收\n", 12, "true", INK), ("占全部的比例：", 9, "false", INK2), ("客戶數", 9, "true", "#5f6875"),
             ("、", 9, "false", INK2), ("流失月營收", 9, "true", "#b84a12")]
    hide = f"<style-rule element='label'><format attr='display' field='{names}' value='false' /></style-rule>"
    return worksheet(name, title, [dim, *ms, *(["流失月營收"] if sort else [])], f"[{DS}].[Multiple Values]", f"({full(dim)} / {names})", color=":Measure Names",
                     measures=ms, sort=(dim, "流失月營收") if sort else None, fontsize=8, info=LOST_INFO,
                     style=hide_axis(f"[{DS}].[Multiple Values]", "rows") + hide)


def kpi(name, title, m, ref_label, ref, info=RATE_INFO, **kw):
    """指標卡：名稱、大數字，下面一行對照。高度放不下兩行時 Tableau 會整格顯示 ####，不會只截掉一行。"""
    def run(t, size, color, bold="false"):
        return f"<run bold='{bold}' fontcolor='{color}' fontname='{FONT}' fontsize='{size}'>{a(t)}</run>"
    label = ("<customized-label><formatted-text>" + run(f"<{full(m)}>", 17, INK, "true") + run("\n" + ref_label + " ", 9, INK2)
             + run(f"<{full(ref)}>", 9, INK) + "</formatted-text></customized-label>")
    return worksheet(name, [(title, 10, "false", INK2)], [m, ref], "", "", info=info, **kw, mark="Text", text=(m, ref), label=label,
                     style="<style-rule element='cell'><format attr='text-align' value='left' /></style-rule>" + NO_LINES)


def actions(boards):
    """點長條就篩選同一頁的其他圖。"""
    out = ""
    for board, sheets in boards.items():
        for s in sheets:
            if s.startswith(("指標 ", "因子 ")) or s in (LIST, "各客群"):   # 「因子數的占比」是長條圖，要能點
                continue
            n = uuid.uuid5(NS, board + s).hex.upper()
            link, fields = "", "<param name='special-fields' value='all' />"
            if s == "月營收":
                # 這張圖依狀態分色：只傳合約類型，否則點「留存」那段會讓整頁的流失率變成 0%
                f = f"[{DS}].[合約類型]"
                expr = f"tsl:{quote(board)}?{quote(f, safe='.')}~s0=<{f}~na>"
                link = (f"<link caption='{board}：點{s}篩選' delimiter=',' escape='\\' expression='{a(expr)}' include-null='true' "
                        "multi-select='true' url-escape='true' />")
                fields = ""
            out += (f"<action caption='{board}：點{s}篩選' name='[Action_{n}]'><activation auto-clear='true' type='on-select' />"
                    f"<source dashboard='{board}' type='sheet' worksheet='{s}' />{link}<command command='tsc:tsl-filter'>"
                    f"{fields}<param name='target' value='{board}' /></command></action>")
    return f"<actions>{out}</actions>"


def text_table(name, title, dims, measures, style="", **kw):
    rows = "(" + " / ".join(full(d) for d in dims) + ")" if len(dims) > 1 else full(dims[0])
    return worksheet(name, title, [*dims, *measures], rows, f"[{DS}].[:Measure Names]", measures=measures, mark="Text", style=style, **kw)


def factor_column(kind, title):
    """風險因子表的一欄：6 個因子各是一個計算欄位，直的排。三欄並排成一張表，點其他圖時會一起篩選。"""
    ms = [f"{n}｜{kind}" for n in FACTORS]
    names = f"[{DS}].[:Measure Names]"
    style = "" if kind == "客戶占比" else f"<style-rule element='label'><format attr='display' field='{names}' value='false' /></style-rule>"
    return worksheet(f"因子 {kind}", [(title, 9, "true", INK2)], ms, names, "", measures=ms, mark="Text", style=style, fontsize=10, info=FACTOR_INFO)


W, H = 1200, 800
LIST = "各合約機率最高的客戶"


def zone(i, x, y, w, h, name=None, text=None, bg="#ffffff", extra=""):
    pos = f"h='{round(h / H * 1e5)}' id='{i}' w='{round(w / W * 1e5)}' x='{round(x / W * 1e5)}' y='{round(y / H * 1e5)}'"
    style = (f"<zone-style><format attr='border-style' value='none' /><format attr='margin' value='0' />"
             f"<format attr='padding' value='8' /><format attr='background-color' value='{bg}' /></zone-style>")
    if text:
        runs = "".join(f"<run bold='{b}' fontcolor='{c}' fontname='{FONT}' fontsize='{s}'>{a(t)}</run>" for t, s, b, c in text)
        return f"<zone {pos} type-v2='text'><formatted-text>{runs}</formatted-text>{style}</zone>"
    return f"<zone {pos}  name='{name}' {extra}>{style}</zone>"


def dashboard(name, sub, note, zones, quick=(), texts=()):
    left = 1168 - 168 * len(quick)
    body = zone(3, 16, 8, left, 56, text=[(name + "　", 18, "true", INK), (sub, 10, "false", INK2)], bg="#f4f5f7")
    body += "".join(zone(50 + i, 24 + left + 168 * i, 4, 160, 64, zones[0][4], extra=f"mode='checkdropdown' param='{full(c)}' type-v2='filter'")
                    for i, (c, _) in enumerate(quick))
    body += "".join(zone(10 + i, *z) for i, z in enumerate(zones))
    body += "".join(zone(70 + i, *z[:4], text=z[4]) for i, z in enumerate(texts))
    body += zone(4, 16, 762, 1168, 32, text=[("資料來源：Kaggle Playground Series S6E3（合成資料）　金額單位：美元　｜　滑鼠停在圖上可看定義　｜　" + note, 8, "false", INK2)], bg="#f4f5f7")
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
        vp = "".join(f"<viewpoint name='{s}'><zoom type='{'fit-width' if s == LIST else 'entire-view'}' /></viewpoint>" for s in used)
        out += (f"<window class='dashboard' {'maximized=' + chr(39) + 'true' + chr(39) if i == first else ''} name='{n}'><viewpoints>{vp}</viewpoints>"
                f"<active id='-1' /><simple-id uuid='{uid('win', n)}' /></window>")
    return f"<windows source-height='30'>{out}</windows>"


def row(n, y, h, names):
    """n 個一樣寬的區塊排成一列。"""
    w = (1168 - 16 * (n - 1)) / n
    return [(round(16 + i * (w + 16)), y, round(w), h, s) for i, s in enumerate(names)]


def pages():
    """四頁的工作表和版面，內容對應 scripts/pbip_pages.py。"""
    q1 = [("客群", 1), ("合約類型", 2), ("網路服務", 3)]
    q4 = [("合約類型", 4), ("客群", 5)]
    risky, high, active = [("客群", ["高風險客"])], [("風險因子數", ["5 個", "6 個"])], [("狀態", ["留存"])]
    x2, half = 608, 576
    overview = [
        kpi("指標 客戶數", "客戶數", "客戶數", "流失人數", "流失人數", quick=q1),
        kpi("指標 流失率", "流失率", "流失率", "模型預測", "預測流失率", info=RATE_INFO + PRED_INFO, quick=q1),
        kpi("指標 月營收", "月營收", "月營收", "平均月費", "平均月費", quick=q1),
        kpi("指標 流失月營收", "流失月營收", "流失月營收", "占月營收", "流失月營收率", info=LOST_INFO, quick=q1),
        rate("合約類型", "合約類型", quick=q1), rate("付款方式", "付款方式", quick=q1),
        rate("使用月數", "使用月數分組", sort=False, quick=q1), rate("網路服務", "網路服務", quick=q1)]
    segments = [
        kpi("指標 高風險客占比", "高風險客占客戶數", "客戶數占比", "客戶數", "客戶數", only=risky),
        kpi("指標 高風險客流失率", "高風險客流失率", "流失率", "模型預測", "預測流失率", info=RATE_INFO + PRED_INFO, only=risky),
        kpi("指標 高風險客損失", "高風險客占流失月營收", "流失月營收占比", "流失月營收", "流失月營收", info=LOST_INFO, only=risky),
        share("客群的占比", "客群", sort=True),
        bars("月營收", [("月營收\n", 12, "true", INK), ("依合約類型；", 9, "false", INK2), ("留存", 9, "true", "#5f6875"), ("、", 9, "false", INK2),
                     ("已流失", 9, "true", "#b84a12")], "合約類型", "月營收", color="狀態", info="流失的部分＝流失客戶的月費加總。",
             style=f"<style-rule element='cell'><format attr='text-format' field='{full('月營收')}' value='{a(MILLION1)}' /></style-rule>"),
        text_table("各客群", head("各客群的特徵和流失", "依流失月營收排序；流失率和右邊的整體流失率比，看高低"), ["客群"],
                   ["客戶數", "平均使用月數", "平均月費", "流失率", "整體流失率", "預測流失率", "流失月營收", "流失月營收占比"], info=SEG_INFO, sort=("客群", "流失月營收"),
                   style=f"<style-rule element='cell'><format attr='text-format' field='{full('流失月營收')}' value='{a(DOLLAR)}' /></style-rule>")]
    factors = [
        kpi("指標 多因子占比", "中 5 個以上的客戶", "客戶數占比", "客戶數", "客戶數", only=high),
        kpi("指標 多因子流失率", "中 5 個以上的流失率", "流失率", "整體", "整體流失率", only=high),
        kpi("指標 多因子損失", "中 5 個以上占流失月營收", "流失月營收占比", "流失月營收", "流失月營收", info=LOST_INFO, only=high),
        rate("流失率依因子數", "風險因子數", "流失率", "依風險因子數；橘色高於整體，藍色低於整體", vertical=True, sort=False),
        share("因子數的占比", "風險因子數"),
        factor_column("客戶占比", "風險因子" + "　" * 9 + "客戶占比"), factor_column("有", "有的流失率"), factor_column("沒有", "沒有的流失率")]
    retention = [
        kpi("指標 留存客戶", "還沒流失的客戶", "客戶數", "月營收", "月營收", info="月營收＝每位客戶的月費加總。", only=active, quick=q4),
        kpi("指標 高機率客戶", "預測機率 50% 以上的客戶", "高風險人數", "占留存客戶", "高風險人數率", info="依預測流失機率（5 折交叉驗證的 out-of-fold 機率）計算。", only=active, quick=q4),
        kpi("指標 風險加權", "風險加權月營收", "風險加權月營收", "占留存客戶月營收", "風險加權月營收率", info=WEIGHT_INFO, only=active, quick=q4),
        bars("風險加權依合約", head("風險加權月營收", "依合約類型"), "合約類型", "風險加權月營收", info=WEIGHT_INFO, only=active, quick=q4),
        bars("風險加權依客群", head("風險加權月營收", "依客群"), "客群", "風險加權月營收", info=WEIGHT_INFO, only=active, quick=q4),
        text_table(LIST, head(LIST, "還沒流失的客戶，每種合約取預測流失機率最高的 100 位；依風險加權月費排序"),
                   ["客戶編號", "合約類型", "客群", "風險因子數"], ["使用月數", "月費", "預測流失機率", "風險加權月費"],
                   only=[*active, ("挽留名單", ["是"])], quick=q4, sort=("客戶編號", "風險加權月費"), row_labels=True, info=LIST_INFO,
                   style=f"<style-rule element='header'><format attr='width' field='{full('風險因子數')}' value='84' /></style-rule>")]

    def names(sheets):
        return [re.search(r"<worksheet name='([^']+)'", s).group(1) for s in sheets]
    n1, n2, n3, n4 = map(names, (overview, segments, factors, retention))
    how = [("這 6 個因子怎麼挑的、準不準\n", 12, "true", INK),
           ("用一半客戶，挑出和流失關聯最強（Cramér's V 最大）的 6 個特徵。\n"
            "拿另一半沒看過的客戶檢查：只看因子數排序，AUC 0.890；模型 0.917。\n"
            "同樣找出 15.5 萬人，因子數抓到 71.6% 的流失者，模型抓到 75.5%。", 10, "false", INK2)]
    title = [("6 個風險因子　", 12, "true", INK), ("有和沒有這個因子的客戶，流失率差多少", 9, "false", INK2)]
    return [
        ("流失總覽", "誰在流失、損失多少", "流失率是這批客戶的流失比例，資料沒有時間欄位，不能當成月流失率", overview,
         row(4, 72, 124, n1[:4]) + row(2, 204, 270, n1[4:6]) + row(2, 482, 274, n1[6:]), q1, []),
        ("客群分析", "依使用月數、月費、累計費用、加值服務數分成 4 群", "客群名稱是分群之後依流失率和月費取的，所以高風險客的流失率一定偏高", segments,
         row(3, 72, 124, n2[:3]) + row(2, 204, 308, n2[3:5]) + [(16, 520, 1168, 236, n2[5])], [], []),
        ("風險因子數", "每位客戶中了幾個高風險特徵，0 到 6 個", "因子和流失有關，不代表是原因；要確認挽留方案有沒有用，得做隨機分組實驗", factors,
         row(3, 72, 124, n3[:3]) + [(16, 204, half, 270, n3[3]), (16, 482, half, 274, n3[4]),
                                    (x2, 244, 300, 344, n3[5]), (x2 + 300, 244, 144, 344, n3[6]), (x2 + 444, 244, 132, 344, n3[7])], [],
         [(x2, 204, half, 40, title), (x2, 596, half, 160, how)]),
        ("挽留名單", "還沒流失的客戶，風險集中在哪裡、可以先聯絡誰", "風險加權月營收用來排順序，不是未來會損失的金額；客戶編號不是真人", retention,
         row(3, 72, 124, n4[:3]) + [(16, 204, 380, 270, n4[3]), (16, 482, 380, 274, n4[4]), (412, 204, 772, 552, n4[5])], q4, []),
    ]


def workbook(first=0):
    with open(CSV, encoding="utf-8-sig") as f:
        cols = next(csv.reader(f))
    ps = pages()
    boards = {p[0]: [z[4] for z in p[4]] for p in ps}
    return f"""<?xml version='1.0' encoding='utf-8' ?>
<workbook original-version='18.1' source-build='2026.3.0 (20263.26.1022.1645)' source-platform='win' version='18.1' xmlns:user='http://www.tableausoftware.com/xml/user'>
<document-format-change-manifest><IntuitiveSorting /><IntuitiveSorting_SP2 /><ObjectModelEncapsulateLegacy /><ObjectModelExtractV2 /><ObjectModelTableType /><SchemaViewerObjectModel /><SheetIdentifierTracking /><SortTagCleanup /><WindowsPersistSimpleIdentifiers /></document-format-change-manifest>
<preferences><preference name='ui.encoding.shelf.height' value='24' /><preference name='ui.shelf.height' value='26' /></preferences>
<style><style-rule element='all'><format attr='font-family' value='{FONT}' /></style-rule></style>
<datasources>{datasource(cols)}</datasources>
{actions(boards)}
<worksheets>{"".join(s for p in ps for s in p[3])}</worksheets>
<dashboards>{"".join(dashboard(n, sub, note, zones, quick, texts) for n, sub, note, _, zones, quick, texts in ps)}</dashboards>
{windows([s for b in boards.values() for s in b], boards, first)}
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
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", type=int, default=1, choices=range(1, 5))
    page = ap.parse_args().page
    write_hyper()
    xml = workbook(first=page - 1)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr("churn.twb", xml)
        z.write(HYPER, f"Data/{HYPER.name}")
    print(f"寫好 {OUT}（{OUT.stat().st_size / 1e6:.1f} MB）")


if __name__ == "__main__":
    main()
