"""把客戶明細彙總成儀表板用的小檔案（放在 dashboard/）。

明細和 export_for_tableau.py 用同一套邏輯（build_mart → build_dashboard），
所以流失率、風險等級、挽留名單的定義完全一樣。要先跑過 train_and_save.py。

輸出（JSON，{"rows": [...], "meta": [...]}，meta 附上這支程式的原始碼，方便核對數字怎麼來）：
- cube.json：依 9 個維度（合約類型、付款方式、網路服務、使用月數分組、客群、風險等級、
  月費區間、加值服務數、風險十分位）彙總的人數與金額。儀表板上的篩選和每張圖都從這裡加總，
  所以任何篩選組合下的數字都對得回明細。比率（流失率、占比）不放進檔案，由儀表板用加總相除。
- retention_list.json：挽留名單（每種合約取預測流失機率最高、尚未流失的 100 位），附上篩選用的維度
- feature_importance.json、data_quality.json：模型特徵重要度、明細欄位檢核（不隨篩選改變）
- model.json：模型評估（train_and_save.py 寫在 meta.json 的交叉驗證 AUC、Brier、筆數）

用法：
    uv run export_for_dashboard.py
"""
import json
import os

import pandas as pd

from churn_features import load_artifacts
from export_for_tableau import (
    DATA_PATH,
    build_dashboard,
    build_mart,
    data_quality,
    feature_importance,
)

OUT_DIR = "dashboard"

# 儀表板上可以篩選的維度（dashboard 明細的欄名）
DIMS = ["合約類型", "付款方式", "網路服務", "使用月數分組", "客群", "風險等級",
        "月費區間", "加值服務數", "風險十分位"]
# 跟著維度走、只用來排序的欄（一個維度值只對到一個排序值）
SORT_COLS = ["區間排序", "等級排序"]


def cube(dash: pd.DataFrame) -> pd.DataFrame:
    """每個維度組合一列：人數、流失人數、月營收、流失月營收、預測流失機率合計、預期流失月營收、高風險人數、使用月數合計。"""
    out = (dash.groupby(DIMS + SORT_COLS, observed=True)
               .agg(客戶數=("客戶數", "sum"), 流失人數=("流失人數", "sum"),
                    月營收=("月營收", "sum"), 流失月營收=("流失月營收", "sum"),
                    預測流失機率合計=("預測流失機率", "sum"), 預期流失月營收=("預期流失月營收", "sum"),
                    高風險人數=("高風險人數", "sum"), 使用月數合計=("使用月數", "sum"))
               .reset_index())
    for col in ["月營收", "流失月營收", "預測流失機率合計", "預期流失月營收"]:
        out[col] = out[col].round(4)
    return out


def retention_list(dash: pd.DataFrame) -> pd.DataFrame:
    keep = dash[dash["挽留名單"] == "是"]
    cols = ["客戶編號", "合約類型", "客群", "付款方式", "網路服務", "使用月數分組", "風險等級",
            "月費區間", "加值服務數", "風險十分位", "使用月數", "月營收", "預測流失機率"]
    out = keep[cols].rename(columns={"月營收": "月費"})
    return out.sort_values(["合約類型", "預測流失機率", "客戶編號"],
                           ascending=[True, False, True]).reset_index(drop=True)


def model_summary(art: dict) -> pd.DataFrame:
    m = art["meta"]
    return pd.DataFrame([{"cv_auc": m["cv_auc"], "cv_std": m["cv_std"], "oof_auc": m["oof_auc"],
                          "oof_brier": m["oof_brier"], "n_rows": m["n_rows"]}])


def _records(df: pd.DataFrame) -> list:
    """DataFrame → JSON 可用的 list of dict。缺值寫成 null（JSON 沒有 NaN）。"""
    df = df.astype(object).where(df.notna(), None)
    rows = df.to_dict(orient="records")
    for r in rows:
        for k, v in r.items():
            if hasattr(v, "item"):        # numpy 的數字轉成 Python 的
                r[k] = v.item()
            if isinstance(r[k], float):
                r[k] = round(r[k], 6)
    return rows


def write(name: str, df: pd.DataFrame, source_code: str) -> None:
    meta = [
        {"label": "export_for_dashboard.py", "value": source_code, "type": "code", "lang": "python"},
        {"label": "Input", "value": f"{DATA_PATH}、oof_predictions.csv、模型檔（train_and_save.py 產生）"},
    ]
    path = os.path.join(OUT_DIR, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"rows": _records(df), "meta": meta}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{path}：{len(df):,} 列")


def main():
    print(f"讀取 {DATA_PATH} ...")
    df = pd.read_csv(DATA_PATH)
    art = load_artifacts()
    mart = build_mart(df, art)
    dash = build_dashboard(mart)
    with open(__file__, encoding="utf-8") as f:
        code = f.read()

    os.makedirs(OUT_DIR, exist_ok=True)
    tables = {
        "cube.json": cube(dash),
        "retention_list.json": retention_list(dash),
        "feature_importance.json": feature_importance(art),
        "data_quality.json": data_quality(mart),
        "model.json": model_summary(art),
    }
    for name, table in tables.items():
        write(name, table, code)


if __name__ == "__main__":
    main()
