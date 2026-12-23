"""PBIR 報表頁面（build_pbip.py 用）：流失總覽、客群分析、風險因子數、挽留名單，共 4 頁。

顏色：長條的橘色是流失率高於整體，藍色是低於整體；灰色是對照（例如客戶數占比）。
"""
from pbip_visuals import (
    BOTTOM, CONTENT, D, FULL, G, GRAY, HALF, INK, INK2, KPI_H, M, P, ROW2, ROW3, ROW_KPI, THEME, UNFAV,
    col, color, cols, fill_by, footer, grid, header, in_filter, kpi, lit, mea, named, ref, slicer, slicer_x,
    table, textbox, visual,
)

__all__ = ["THEME", "pages"]


def C(p):
    return col("客戶", p)


def X(p):
    return mea("客戶", p)


PCT_LABEL = {"labels": [{"properties": {"show": P(True), "labelDisplayUnits": D(1),
                                        "labelPrecision": {"expr": {"Literal": {"Value": "1L"}}}}}]}
RATE_INFO = "流失率＝流失人數 ÷ 客戶數。資料沒有時間欄位，所以是這批客戶的流失比例，不是月流失率。橘色高於所選範圍的整體流失率，藍色低於整體。"


def rate_bars(name, x, y, w, h, field, title, subtitle="流失率；橘色高於整體，藍色低於整體", sort=None, vtype="clusteredBarChart"):
    return visual(name, vtype, x, y, w, h,
                  {"Category": [named(C(field), title)], "Y": [named(X("流失率"), "流失率")],
                   "Tooltips": [named(X("客戶數"), "客戶數"), named(X("流失月營收"), "流失月營收")]},
                  title, None, {"dataPoint": fill_by(X("流失率 長條顏色")), **PCT_LABEL},
                  sort=sort or (X("流失率"), "Descending"), subtitle=subtitle, info=RATE_INFO)


def share_columns(name, x, y, w, h, field, title, subtitle, info, vtype="clusteredColumnChart", sort=None):
    """人數占比（灰）和流失月營收占比（橘）並排：橘色比灰色高，代表這群人造成的損失比人數多。"""
    a, b = X("客戶數占比"), X("流失月營收占比")
    return visual(name, vtype, x, y, w, h, {"Category": [named(C(field), title)], "Y": [named(a, "客戶數占比"), named(b, "流失月營收占比")]},
                  title, None,
                  {"dataPoint": [{"properties": {"fill": color(GRAY)}, "selector": {"metadata": ref(a)[0]}},
                                 {"properties": {"fill": color(UNFAV)}, "selector": {"metadata": ref(b)[0]}}],
                   "legend": [{"properties": {"show": P(True)}}], "valueAxis": [{"properties": {"show": P(False), "gridlineShow": P(False)}}],
                   # 7 組並排時標籤會擠掉，字小一點、允許重疊檢查放寬才會全部顯示
                   "labels": [{"properties": {**PCT_LABEL["labels"][0]["properties"], "fontSize": D(8), "labelOverflow": P(True)}}]},
                  sort=sort or (C(field), "Ascending"), subtitle=subtitle, info=info)


def overview():
    v = header("overview", "流失總覽", "誰在流失、損失多少")
    v += [slicer("ov_seg", slicer_x(0, 3), 56, 184, "客戶", "客群", "客群"),
          slicer("ov_contract", slicer_x(1, 3), 56, 184, "客戶", "合約", "合約類型"),
          slicer("ov_net", slicer_x(2, 3), 56, 184, "客戶", "網路", "網路服務")]
    for i, (m, title, r, money) in enumerate([
            ("客戶數", "客戶數", ("流失人數", X("流失人數")), False),
            ("流失率", "流失率", ("模型預測", X("預測流失率")), False),
            ("月營收", "月營收", ("平均月費", X("平均月費")), True),
            ("流失月營收", "流失月營收", ("占月營收", X("流失月營收率")), True)]):
        x, w = cols(4, i)
        v.append(kpi(f"ov_kpi{i}", x, ROW_KPI, w, KPI_H, X(m), title, [r], millions=money, info=RATE_INFO))
    for i, (f, title) in enumerate([("合約", "合約類型"), ("付款", "付款方式"), ("使用月數分組", "使用月數"), ("網路", "網路服務")]):
        x, w = cols(2, i % 2)
        v.append(rate_bars(f"ov_bar{i}", x, ROW2 if i < 2 else ROW3, w, HALF, f, title,
                           sort=(C(f), "Ascending") if f == "使用月數分組" else None))
    v.append(footer("overview", "流失率是這批客戶的流失比例，資料沒有時間欄位，不能當成月流失率"))
    return {"name": "overview", "displayName": "流失總覽", "visuals": v}


def segments():
    v = header("segments", "客群分析", "依使用月數、月費、累計費用、加值服務數分成 4 群")
    risky = [in_filter("seg_kpi_f", "客戶", "客群", ["高風險客"])]
    for i, (m, title, r) in enumerate([
            ("客戶數占比全體", "高風險客占客戶數", ("客戶數", X("客戶數"))),
            ("流失率", "高風險客流失率", ("模型預測", X("預測流失率"))),
            ("流失月營收占比全體", "高風險客占流失月營收", ("流失月營收", X("流失月營收"), 1000000))]):
        x, w = cols(3, i)
        f = [{**risky[0], "name": f"seg_kpi_f{i}"}]
        v.append(kpi(f"seg_kpi{i}", x, ROW_KPI, w, KPI_H, X(m), title, [r], filters=f, millions=False))
    xl, wl = grid(0, 6)
    xr, wr = grid(6, 6)
    v.append(share_columns("seg_share", xl, ROW2, wl, HALF, "客群", "客戶數和流失月營收",
                           "占全部的比例；橘色比灰色高，代表損失比人數多",
                           "流失月營收＝流失客戶的月費加總。", sort=(X("流失月營收占比"), "Descending")))
    v.append(visual("seg_rev", "barChart", xr, ROW2, wr, HALF,
                    {"Category": [named(C("合約"), "合約類型")], "Y": [named(X("月營收"), "月營收")], "Series": [C("狀態")]},
                    "月營收", None,
                    {"dataPoint": [{"properties": {"fill": color(c)}, "selector": {"data": [{"scopeId": {"Comparison": {
                        "ComparisonKind": 0, "Left": C("狀態"), "Right": lit(s)}}}]}} for s, c in (("留存", GRAY), ("流失", UNFAV))],
                     "legend": [{"properties": {"show": P(True)}}], "valueAxis": [{"properties": {"show": P(False), "gridlineShow": P(False)}}],
                     "labels": [{"properties": {"show": P(True), "labelDisplayUnits": D(1000000),
                                                "labelPrecision": {"expr": {"Literal": {"Value": "1L"}}}}}]},
                    sort=(X("月營收"), "Descending"), subtitle="依合約類型；橘色是已流失的部分"))
    v.append(table("seg_table", M, ROW3, CONTENT, HALF,
                   [named(C("客群"), "客群"), named(X("客戶數"), "客戶數"), named(X("平均使用月數"), "平均使用月數"),
                    named(X("平均月費"), "平均月費"), named(X("流失率"), "流失率"), named(X("預測流失率"), "預測流失率"),
                    named(X("流失月營收"), "流失月營收"), named(X("流失月營收占比"), "占流失月營收")],
                   "各客群的特徵和流失（流失率：橘色高於整體，藍色低於整體）", sort=(X("流失月營收"), "Descending"), font_colors=[(X("流失率"), X("流失率 字色"))],
                   info="客群由 KMeans 分出來，再依流失率和月費取名。預測流失率是 5 折交叉驗證的 out-of-fold 機率平均。"))
    v.append(footer("segments", "客群名稱是分群之後依流失率和月費取的，所以高風險客的流失率一定偏高"))
    return {"name": "segments", "displayName": "客群分析", "visuals": v}


def factors():
    TABLE_H = 296
    v = header("factors", "風險因子數", "每位客戶中了幾個高風險特徵，0 到 6 個")
    hi = in_filter("f", "客戶", "風險因子數", ["5 個", "6 個"])
    for i, (m, title, r) in enumerate([
            ("客戶數占比全體", "中 5 個以上的客戶", ("客戶數", X("客戶數"))),
            ("流失率", "中 5 個以上的流失率", ("整體", X("整體流失率全體"))),
            ("流失月營收占比全體", "中 5 個以上占流失月營收", ("流失月營收", X("流失月營收"), 1000000))]):
        x, w = cols(3, i)
        v.append(kpi(f"rf_kpi{i}", x, ROW_KPI, w, KPI_H, X(m), title, [r], filters=[{**hi, "name": f"rf_kpi_f{i}"}], millions=False))
    xl, wl = grid(0, 6)
    xr, wr = grid(6, 6)
    v.append(rate_bars("rf_rate", xl, ROW2, wl, HALF, "風險因子數", "流失率", "依風險因子數；橘色高於整體，藍色低於整體",
                       sort=(C("風險因子數"), "Ascending"), vtype="clusteredColumnChart"))
    v.append(share_columns("rf_share", xl, ROW3, wl, HALF, "風險因子數", "客戶數和流失月營收",
                           "依風險因子數，占全部的比例", "流失月營收＝流失客戶的月費加總。"))
    v.append(table("rf_table", xr, ROW2, wr, TABLE_H,
                   [named(col("風險因子", "因子"), "風險因子"), named(X("因子 客戶占比"), "客戶占比"),
                    named(X("因子 流失率"), "有這個因子的流失率"), named(X("因子 沒有時流失率"), "沒有的流失率")],
                   "6 個風險因子", sort=(X("因子 流失率"), "Descending"), subtitle="有和沒有這個因子的客戶，流失率差多少",
                   info="用一半客戶挑出和流失關聯最強（Cramér's V 最大）的 6 個特徵，再用另一半客戶檢查：只看風險因子數排序的 AUC 是 0.890，模型是 0.917。"))
    y = ROW2 + TABLE_H + G
    v.append(textbox("rf_how", xr, y, wr, BOTTOM - y, [
        ("這 6 個因子怎麼挑的、準不準", 16, True, INK),
        ("用一半客戶，挑出和流失關聯最強（Cramér's V 最大）的 6 個特徵。", 13, False, INK2),
        ("拿另一半沒看過的客戶檢查：只看因子數排序，AUC 0.890；模型 0.917。", 13, False, INK2),
        ("同樣找出 15.5 萬人，因子數抓到 71.6% 的流失者，模型抓到 75.5%。", 13, False, INK2)], boxed=True))
    v.append(footer("factors", "因子和流失有關，不代表是原因；要確認挽留方案有沒有用，得做隨機分組實驗"))
    return {"name": "factors", "displayName": "風險因子數", "visuals": v}


def retention():
    v = header("retention", "挽留名單", "還沒流失的客戶，風險集中在哪裡、可以先聯絡誰")
    v += [slicer("rt_contract", slicer_x(0, 2), 56, 184, "客戶", "合約", "合約類型"),
          slicer("rt_seg", slicer_x(1, 2), 56, 184, "客戶", "客群", "客群")]
    for i, (m, title, r, money) in enumerate([
            ("客戶數", "還沒流失的客戶", ("月營收", X("月營收"), 1000000), False),
            ("高風險人數", "預測機率 50% 以上的客戶", ("占留存客戶", X("高風險人數率")), False),
            ("風險加權月營收", "風險加權月營收", ("占留存客戶月營收", X("風險加權月營收率")), True)]):
        x, w = cols(3, i)
        v.append(kpi(f"rt_kpi{i}", x, ROW_KPI, w, KPI_H, X(m), title, [r], millions=money,
                     info="風險加權月營收＝每位客戶的預測流失機率 × 月費，加總。用來比較哪裡的風險集中、排優先順序；資料沒有預測期間，不能當成未來會損失的金額。"))
    xl, wl = grid(0, 4)
    xr, wr = grid(4, 8)
    lab = {"labels": [{"properties": {"show": P(True), "labelDisplayUnits": D(1000000),
                                      "labelPrecision": {"expr": {"Literal": {"Value": "2L"}}}}}]}
    for i, (f, title) in enumerate([("合約", "依合約類型"), ("客群", "依客群")]):
        v.append(visual(f"rt_bar{i}", "clusteredBarChart", xl, ROW2 if i == 0 else ROW3, wl, HALF,
                        {"Category": [named(C(f), title)], "Y": [named(X("風險加權月營收"), "風險加權月營收")]},
                        "風險加權月營收", None, {"dataPoint": [{"properties": {"fill": color(UNFAV)}}], **lab,
                         "categoryAxis": [{"properties": {"maxMarginFactor": {"expr": {"Literal": {"Value": "45L"}}}}}]},
                        sort=(X("風險加權月營收"), "Descending"), subtitle=title))
    v.append(table("rt_list", xr, ROW2, wr, FULL,
                   [named(C("客戶編號"), "客戶編號"), named(C("合約"), "合約"), named(C("客群"), "客群"),
                    named(C("風險因子數"), "風險因子數"), named(X("使用月數（名單）"), "使用月數"), named(X("平均月費"), "月費"),
                    named(X("預測流失率"), "預測流失機率"), named(X("風險加權月費"), "風險加權月費")],
                   "各合約機率最高的客戶", sort=(X("風險加權月費"), "Descending"),
                   filters=[in_filter("rt_list_f", "客戶", "挽留名單", ["是"])],
                   subtitle="每種合約取預測流失機率最高的 100 位，共 300 位；依風險加權月費排序",
                   info="全體機率最高的客戶幾乎都是月租、光纖、電子支票、剛加入的人，所以分合約取，才看得到長約裡也有人可能離開。"))
    v.append(footer("retention", "風險加權月營收＝預測流失機率 × 月費，用來排順序，不是未來會損失的金額；資料是合成的，客戶編號不是真人"))
    return {"name": "retention", "displayName": "挽留名單", "visuals": v,
            "filters": [in_filter("rt_active", "客戶", "狀態", ["留存"])]}


def pages():
    return [overview(), segments(), factors(), retention()]
