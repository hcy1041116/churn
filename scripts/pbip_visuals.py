"""PBIR 報表的共用零件：主題、篩選器、KPI 卡片、表格、長條圖、頁首頁尾（pbip_pages.py 用）。

寫法沿用 aw-finance-sales 專案（https://github.com/hcy1041116/aw-finance-sales）的 scripts/pbip_pages.py，版面 1280×720、12 欄網格。
"""
import json

INK, INK2, LINE, PAGE_BG = "#252423", "#605E5C", "#E6E8EB", "#F4F5F7"
BLUE, GRAY = "#257DE0", "#8A93A0"   # BLUE 只用在頁籤、表頭底線（介面元素），不用在資料上
# 本年的折線用深灰，對照用中灰：彩色只留給差異（藍有利、橘不利），
# 否則藍色的線會被讀成「有利」
ACT = "#3A4250"
# 差異的顏色照微軟 Corporate Spend 和 Tableau 損益表範本：藍＝低於整體（好）、橘＝高於整體（不好），藍橘色盲也分得清楚。
# 哪些數字、長條上色由模型裡的「… 字色」「… 長條顏色」量值決定
FAV, UNFAV = "#118DFF", "#E66C37"   # 長條用；小字用深一點的同色系
FONT, FONT_SB = "Segoe UI", "Segoe UI Semibold"
W, M, G = 1280, 24, 16           # 頁寬、邊界、間距
CONTENT = W - 2 * M              # 1232

THEME = {
    "name": "Churn",
    "dataColors": [ACT, GRAY, "#F47230", "#00B894", "#F2A600", "#6A4CE2", "#EE7FAC", "#008A17"],
    "foreground": INK, "foregroundNeutralSecondary": INK2, "background": "#FFFFFF",
    "backgroundLight": "#F3F4F6", "tableAccent": BLUE,
    "good": FAV, "bad": UNFAV, "neutral": INK2,
    "textClasses": {
        "callout": {"fontSize": 24, "fontFace": FONT_SB, "color": INK},
        "title": {"fontSize": 12, "fontFace": FONT_SB, "color": INK},
        "header": {"fontSize": 11, "fontFace": FONT_SB, "color": INK},
        "label": {"fontSize": 10, "fontFace": FONT, "color": INK},
    },
    "visualStyles": {
        "*": {"*": {
            "background": [{"show": True, "color": {"solid": {"color": "#FFFFFF"}}, "transparency": 0}],
            "border": [{"show": True, "color": {"solid": {"color": LINE}}, "radius": 8}],
            "dropShadow": [{"show": False}],
            "visualHeader": [{"show": False}],
            "padding": [{"top": 12, "bottom": 12, "left": 16, "right": 16}],
            "title": [{"show": True, "fontSize": 12, "fontFamily": FONT_SB, "fontColor": {"solid": {"color": INK}},
                       "alignment": "left"}],
            "subTitle": [{"fontSize": 10, "fontFamily": FONT, "fontColor": {"solid": {"color": INK2}}, "alignment": "left"}],
            "categoryAxis": [{"gridlineShow": False, "labelColor": {"solid": {"color": INK2}}, "fontSize": 9,
                              "showAxisTitle": False}],
            "valueAxis": [{"gridlineStyle": "solid", "gridlineColor": {"solid": {"color": "#F0F1F3"}},
                           "labelColor": {"solid": {"color": INK2}}, "fontSize": 9, "showAxisTitle": False}],
            "legend": [{"show": True, "position": "TopLeft", "fontSize": 9, "labelColor": {"solid": {"color": INK2}}}],
        }},
        "page": {"*": {
            "background": [{"color": {"solid": {"color": PAGE_BG}}, "transparency": 0}],
            "outspace": [{"color": {"solid": {"color": PAGE_BG}}, "transparency": 0}],
        }},
        "textbox": {"*": {"background": [{"show": False}], "border": [{"show": False}],
                          "padding": [{"top": 0, "bottom": 0, "left": 0, "right": 0}], "title": [{"show": False}]}},
        # 卡片參考標籤的灰底要在主題關掉（寫在個別視覺效果上沒有生效；寫法照官方 Fluent 2 主題）
        "cardVisual": {"*": {"referenceLabel": [{"$id": "default", "backgroundShow": False}]}},
        "pageNavigator": {"*": {"background": [{"show": False}], "border": [{"show": False}],
                                "padding": [{"top": 0, "bottom": 0, "left": 0, "right": 0}]}},
        "slicer": {"*": {
            "header": [{"fontFamily": FONT_SB, "textSize": 9, "fontColor": {"solid": {"color": INK2}}, "outlineStyle": 0}],
            "items": [{"fontFamily": FONT, "textSize": 10, "fontColor": {"solid": {"color": INK}}}],
            "title": [{"show": False}], "padding": [{"top": 4, "bottom": 4, "left": 8, "right": 8}],
        }},
        "lineChart": {"*": {
            "lineStyles": [{"strokeWidth": 2, "showMarker": False}],
            "categoryAxis": [{"axisType": "Categorical"}],
            "labels": [{"show": False}],
            "valueAxis": [{"show": True}],
        }},
        "clusteredBarChart": {"*": {
            "labels": [{"show": True, "fontSize": 9, "color": {"solid": {"color": INK}}, "labelDisplayUnits": 1000000,
                        "labelPrecision": 2, "labelPosition": "OutsideEnd"}],
            "valueAxis": [{"show": False, "gridlineShow": False}],
            "categoryAxis": [{"show": True, "fontSize": 10, "labelColor": {"solid": {"color": INK}}}],
            "legend": [{"show": False}],
        }},
        "clusteredColumnChart": {"*": {
            "labels": [{"show": False}],
            "valueAxis": [{"show": True}],
        }},
        "tableEx": {"*": {
            "columnHeaders": [{"autoSizeColumnWidth": True, "columnAdjustment": "growToFit",
                               "backColor": {"solid": {"color": "#FFFFFF"}}, "fontColor": {"solid": {"color": INK2}},
                               "fontSize": 9, "bold": True}],
            "values": [{"fontSize": 10, "backColorPrimary": {"solid": {"color": "#FFFFFF"}},
                        "backColorSecondary": {"solid": {"color": "#FFFFFF"}},
                        "fontColorPrimary": {"solid": {"color": INK}}, "fontColorSecondary": {"solid": {"color": INK}}}],
            "grid": [{"gridHorizontal": True, "gridHorizontalColor": {"solid": {"color": "#EEF0F2"}},
                      "gridVertical": False, "rowPadding": 3}],
        }},
    },
}


# ---------- 欄位與常值 ----------
def col(entity, prop):
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def mea(entity, prop):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def ref(field):
    kind = "Measure" if "Measure" in field else "Column"
    e, p = field[kind]["Expression"]["SourceRef"]["Entity"], field[kind]["Property"]
    return f"{e}.{p}", p


def named(field, display):
    """視覺效果裡顯示的欄位名稱。"""
    return {**field, "displayName": display}


def proj(field):
    f = {k: v for k, v in field.items() if k != "displayName"}
    q, n = ref(f)
    out = {"field": f, "queryRef": q, "nativeQueryRef": n}
    if "displayName" in field:
        out["displayName"] = field["displayName"]
    return out


def lit(v):
    if isinstance(v, bool):
        return {"Literal": {"Value": "true" if v else "false"}}
    if isinstance(v, int):
        return {"Literal": {"Value": f"{v}L"}}
    if isinstance(v, float):
        return {"Literal": {"Value": f"{v:g}D"}}
    return {"Literal": {"Value": "'" + str(v).replace("'", "''") + "'"}}


def P(v):
    return {"expr": lit(v)}


def D(n):
    return {"expr": {"Literal": {"Value": f"{n}D"}}}


def color(c):
    """固定顏色，或量值回傳的顏色（依欄位值設定格式）。"""
    return {"solid": {"color": {"expr": c if isinstance(c, dict) else lit(c)}}}


# ---------- 篩選 ----------
def filter_def(entity, prop_, values):
    return {"Version": 2, "From": [{"Name": "t", "Entity": entity, "Type": 0}],
            "Where": [{"Condition": {"In": {
                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": prop_}}],
                "Values": [[lit(v)] for v in values]}}}]}


def in_filter(name, entity, prop_, values):
    return {"name": name, "field": col(entity, prop_), "type": "Categorical",
            "filter": filter_def(entity, prop_, values)}


def not_blank(name, entity, prop_):
    """視覺效果層級篩選：這一欄不是空白。"""
    return {"name": name, "field": col(entity, prop_), "type": "Advanced",
            "filter": {"Version": 2, "From": [{"Name": "t", "Entity": entity, "Type": 0}],
                       "Where": [{"Condition": {"Not": {"Expression": {"In": {
                           "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": prop_}}],
                           "Values": [[{"Literal": {"Value": "null"}}]]}}}}}]}}


# ---------- 視覺效果 ----------
_z = [0]


def container(name, x, y, w, h, visual, filters=None):
    _z[0] += 1
    out = {"name": name, "position": {"x": x, "y": y, "z": _z[0] * 1000, "width": w, "height": h,
                                      "tabOrder": _z[0] * 1000}, "visual": visual}
    if filters:
        out["filterConfig"] = {"filters": filters}
    return out


def visual(name, vtype, x, y, w, h, roles, title=None, filters=None, objects=None, sort=None, vco=None,
           subtitle=None, info=None):
    """subtitle：標題下的副標（例如「依科目」）。info：右上角「?」說明鈕的文字，照 Corporate Spend 範例把顏色和口徑寫在這裡。"""
    v = {"visualType": vtype,
         "query": {"queryState": {r: {"projections": [proj(f) for f in fs]} for r, fs in roles.items()}},
         "drillFilterOtherVisuals": True}
    if sort:
        field, direction = sort
        v["query"]["sortDefinition"] = {"sort": [{"field": {k: x for k, x in field.items() if k != "displayName"},
                                                  "direction": direction}], "isDefaultSort": False}
    if objects:
        v["objects"] = objects
    vco = dict(vco or {})
    if title:
        vco["title"] = [{"properties": {"show": P(True), "text": P(title)}}]
    if subtitle:
        vco["subTitle"] = [{"properties": {"show": P(True), "text": P(subtitle)}}]
    if info:
        vco["visualHeader"] = [{"properties": {"show": P(True), "showTooltipButton": P(True)}}]
        vco["visualHeaderTooltip"] = [{"properties": {"text": P(info)}}]
    alt = title or (vco.get("title", [{}])[0].get("properties", {}).get("text", {}).get("expr", {})
                    .get("Literal", {}).get("Value", "").strip("'"))
    if alt:
        vco["general"] = [{"properties": {"altText": P(alt)}}]
    if vco:
        v["visualContainerObjects"] = vco
    return container(name, x, y, w, h, v, filters)


def text_runs(lines):
    """lines：[(文字, 字級 px, 粗體, 顏色)]"""
    return [{"textRuns": [{"value": t, "textStyle": {"fontFamily": FONT_SB if b else FONT, "fontSize": f"{s}px",
                                                       "color": c}}], "horizontalTextAlignment": "left"}
            for t, s, b, c in lines]


def textbox(name, x, y, w, h, lines, boxed=False):
    v = {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": text_runs(lines)}}]}}
    if boxed:  # 放在白色圓角卡片裡
        v["visualContainerObjects"] = {
            "background": [{"properties": {"show": P(True), "color": color("#FFFFFF"), "transparency": D(0)}}],
            "border": [{"properties": {"show": P(True), "color": color(LINE), "radius": D(8)}}],
            "padding": [{"properties": {"top": D(16), "bottom": D(16), "left": D(20), "right": D(20)}}]}
    return container(name, x, y, w, h, v)


def slicer(name, x, y, w, entity, prop_, label, default=None, single=False, only=None):
    objects = {"data": [{"properties": {"mode": P("Dropdown")}}]}
    if single:
        objects["selection"] = [{"properties": {"strictSingleSelect": P(True)}}]
    if default:
        objects["general"] = [{"properties": {"filter": {"filter": filter_def(entity, prop_, default)}}}]
    # 維度表有對不到事實表的列（例如區域空白的上層組織），篩選器會多出「(空白)」：一律排除空白
    filters = [in_filter(f"{name}_only", entity, prop_, only)] if only else [not_blank(f"{name}_nb", entity, prop_)]
    return visual(name, "slicer", x, y, w, 56, {"Values": [named(col(entity, prop_), label)]}, None, filters, objects)


def kpi(name, x, y, w, h, value, title, refs=(), filters=None, millions=True, info=None):
    """KPI 卡片：指標名稱、大數字（金額顯示成 $39.96M），下面是參考標籤（例如「模型預測 22.5%」）。
    refs：[(標籤, 量值)]、[(標籤, 量值, 顯示單位)] 或 [(標籤, 量值, 顯示單位, 顏色量值)]；
    金額的參考標籤用和大數字一樣的單位（百萬、小數 2 位）。大數字黑色；有顏色量值的參考標籤（年增率、有利(不利)）
    依量值上色。"""
    import uuid
    units = {"displayUnits": D(1000000), "labelPrecision": {"expr": {"Literal": {"Value": "2L"}}}} if millions else {}
    qref = ref(value)[0]
    objects = {
        "value": [{"properties": {"fontSize": D(24), "fontColor": color(INK), **units}, "selector": {"id": "default"}}],
        "label": [{"properties": {"show": P(False)}, "selector": {"id": "default"}}],
        "outline": [{"properties": {"show": P(False)}, "selector": {"id": "default"}}],
        "layout": [{"properties": {"paddingUniform": D(0)}, "selector": {"id": "default"}}],
        "padding": [{"properties": {"paddingUniform": D(0)}, "selector": {"id": "default"}}],
    }
    if refs:
        ids = [f"field-{uuid.uuid5(uuid.NAMESPACE_URL, name + str(i))}" for i in range(len(refs))]
        objects["referenceLabel"] = [
            {"properties": {"value": {"expr": m}, "backgroundShow": P(False)},
             "selector": {"data": [{"dataViewWildcard": {"matchingOption": 0}}], "metadata": qref, "id": i, "order": n}}
            for n, ((_, m, *_u), i) in enumerate(zip(refs, ids))]
        # 屬性名稱照官方範例的主題：title*／value* 前綴（titleFontSize、valueFontColor…）
        objects["referenceLabelTitle"] = [
            {"properties": {"titleContentType": P("custom"), "titleText": P(label), "titleFontColor": color(INK2),
                            "titleFontSize": D(10)},
             "selector": {"metadata": qref, "id": i}} for (label, *_r), i in zip(refs, ids)]
        def ref_units(r):
            u = r[2] if len(r) > 2 else 1
            out = {"valueDisplayUnits": D(u)}
            if u > 1:
                out["valuePrecision"] = {"expr": {"Literal": {"Value": "2L" if u >= 1000000 else "1L"}}}
            return out
        objects["referenceLabelValue"] = [
            {"properties": {**ref_units(r), "valueFontColor": color(r[3] if len(r) > 3 else INK), "valueFontSize": D(10)},
             "selector": {"metadata": qref, "id": i}} for r, i in zip(refs, ids)]
        objects["divider"] = [{"properties": {"show": P(False)}, "selector": {"id": "default"}}]
        # 屬性名稱和可用值查自 Power BI 的主題 schema（reportThemeSchema 2.160 的 visual-cardVisual）：
        # 自訂標題要 titleContentType=custom；sentence＝標題和數值排同一行；關掉參考標籤的灰底
        objects["referenceLabel"].append({"properties": {"backgroundShow": P(False)}})
        # 一個參考標籤放在大數字下面；兩個的話放在大數字右邊、上下排（卡片高度只放得下一行）。
        # position 的寫法照官方範例；橫排（arrangement=columns）會把標題和數值拆成兩行，實測放不下
        layout = {"style": P("sentence"), "arrangement": P("rows")}
        if len(refs) > 1:
            layout.update(position=P("right"), verticalAlignment=P("bottom"), horizontalAlignment=P("left"))
            objects["referenceLabelLayout"] = [{"properties": layout, "selector": {"id": "default"}}]
        else:
            objects["referenceLabelLayout"] = [{"properties": layout}]
    vco = {"title": [{"properties": {"show": P(True), "text": P(title), "fontSize": D(11),
                                     "fontFamily": P(FONT), "fontColor": color(INK2)}}],
           "padding": [{"properties": {"top": D(12), "bottom": D(12), "left": D(16), "right": D(16)}}]}
    return visual(name, "cardVisual", x, y, w, h, {"Data": [value]}, None, filters, objects, vco=vco, info=info)


def fill_by(measure):
    """長條依量值回傳的顏色上色（例如有利藍、不利橘）。只有一個直條數列時才有作用。"""
    return [{"properties": {"fill": color(measure)},
             "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]


def table(name, x, y, w, h, columns, title, sort=None, filters=None, cell_colors=(), font_colors=(),
          subtitle=None, info=None):
    """表格。cell_colors／font_colors：[(欄位, 顏色量值)]，依欄位值設定底色／字色（差異的數字直接上藍橘色）。"""
    values = []
    for f, c in cell_colors:
        values.append({"properties": {"backColor": color(c)},
                       "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": ref(f)[0]}})
    for f, c in font_colors:
        values.append({"properties": {"fontColor": color(c)},
                       "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": ref(f)[0]}})
    objects = {"total": [{"properties": {"totals": P(False)}}],
               "columnHeaders": [{"properties": {"autoSizeColumnWidth": P(True), "columnAdjustment": P("growToFit"),
                                                 "fontSize": D(10)}}],
               "values": []}
    objects["values"] = [{"properties": {"fontSize": D(11)}}]
    if values:
        objects["values"] += values
    return visual(name, "tableEx", x, y, w, h, {"Values": columns}, title, filters, objects, sort,
                  subtitle=subtitle, info=info)


SOURCE = "資料來源：Kaggle Playground Series S6E3（合成資料）　金額單位：美元"


def header(page, title, purpose):
    def states(prop, default, selected):
        return [{"properties": {"show": P(True)}},
                {"properties": {prop: color(default)}, "selector": {"id": "default"}},
                {"properties": {prop: color(selected)}, "selector": {"id": "selected"}}]
    nav = container(f"{page}_nav", 600, 16, W - 600 - M, 32, {
        "visualType": "pageNavigator",
        "objects": {"fill": states("fillColor", "#FFFFFF", BLUE),
                    "outline": states("lineColor", LINE, BLUE),
                    "text": states("fontColor", INK2, "#FFFFFF")}})
    title_box = container(f"{page}_title", M, 56, 600, 40, {
        "visualType": "textbox",
        "objects": {"general": [{"properties": {"paragraphs": [{"textRuns": [
            {"value": title + "　", "textStyle": {"fontFamily": FONT_SB, "fontSize": "24px", "color": INK}},
            {"value": purpose, "textStyle": {"fontFamily": FONT, "fontSize": "13px", "color": INK2}}],
            "horizontalTextAlignment": "left"}]}}]}})
    return [textbox(f"{page}_brand", M, 16, 560, 24, [("電信客戶流失報表", 13, True, INK2)]), nav, title_box]


def footer(page, note=""):
    """頁尾：資料來源，加上這一頁最重要的資料說明（靜態截圖、PDF 也看得到，不只放在「?」說明鈕）。"""
    text = SOURCE + ("　｜　" + note if note else "")
    return textbox(f"{page}_source", M, 692, CONTENT, 24, [(text, 10, False, INK2)])  # 太矮會出現捲軸


def slicer_x(i, n, w=184):
    """標題列右側由右往左排的交叉分析篩選器。"""
    return W - M - (n - i) * w - (n - i - 1) * G


# 每一頁都是 1280×720（16:9），一個畫面看完；長的表格在表格裡捲動
ROW_KPI, KPI_H = 120, 112        # 篩選器 56–112，KPI 120–232（再矮，大數字會被參考標籤蓋住）
ROW2 = ROW_KPI + KPI_H + G        # 248
BOTTOM = 680                      # 內容到 680，頁尾在 692
FULL = BOTTOM - ROW2              # 432
HALF = (FULL - G) // 2            # 兩層各 208：248–456、472–680
ROW3 = ROW2 + HALF + G            # 472
COL = (CONTENT - 11 * G) / 12     # 12 欄網格，每欄 88


def grid(start, span):
    return round(M + start * (COL + G)), round(span * COL + (span - 1) * G)


def cols(n, i, span=1):
    w = (CONTENT - (n - 1) * G) / n
    return round(M + i * (w + G)), round(w * span + G * (span - 1))


