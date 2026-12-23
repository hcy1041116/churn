"""驗證「風險因子數」：用一半客戶挑因子，在另一半沒看過的客戶上檢查排序能力。

挑法：每個類別欄（使用月數分 4 組、月費分 4 等分）算和流失的 Cramér's V，取最大的 6 個，各取流失率最高的那個值。
挑出來的 6 個要和 churn_features.py 的 RISK_FACTORS 一樣，不一樣就報錯。

用法：
    uv run validate_risk_factors.py
"""
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from churn_features import OOF_PATH, RISK_FACTORS, count_risk_factors
from export_for_tableau import TENURE_BINS, TENURE_LABELS

SEED = 42
N_FACTORS = 6


def cramers_v(x: pd.Series, y: pd.Series) -> float:
    """兩個類別欄的關聯強度，0 到 1（y 只有兩類，所以分母不用再乘自由度）。"""
    obs = pd.crosstab(x, y).to_numpy()
    n = obs.sum()
    exp = obs.sum(axis=1, keepdims=True) * obs.sum(axis=0) / n
    return float(np.sqrt(((obs - exp) ** 2 / exp).sum() / n))


def rank_factors(cats: pd.DataFrame, y: pd.Series) -> pd.DataFrame:
    rows = []
    for c in cats:
        rate = y.groupby(cats[c]).mean()
        rows.append({"欄位": c, "Cramér's V": cramers_v(cats[c], y), "流失率最高的值": rate.idxmax(), "流失率": rate.max()})
    return pd.DataFrame(rows).sort_values("Cramér's V", ascending=False, ignore_index=True)


def main():
    df = pd.read_csv("train.csv")
    y = (df["Churn"] == "Yes").astype(int)
    cats = df.drop(columns=["id", "Churn", "tenure", "MonthlyCharges", "TotalCharges"]).astype(str)
    cats["使用月數分組"] = pd.cut(df["tenure"], TENURE_BINS, labels=TENURE_LABELS).astype(str)
    cats["月費四等分"] = pd.qcut(df["MonthlyCharges"], 4, labels=["Q1", "Q2", "Q3", "Q4"]).astype(str)

    pick = pd.Series(np.random.default_rng(SEED).random(len(df)) < 0.5)   # 挑因子的一半
    ranked = rank_factors(cats[pick], y[pick])
    print(f"用 {pick.sum():,} 位客戶挑因子：\n{ranked.head(8).round(3).to_string()}")
    top = ranked.head(N_FACTORS)
    chosen = dict(zip(top["欄位"], top["流失率最高的值"]))
    if chosen != {**RISK_FACTORS, "使用月數分組": TENURE_LABELS[0]}:
        raise SystemExit(f"挑出來的因子和 RISK_FACTORS 不一樣：{chosen}")

    score = count_risk_factors(df)
    model = df[["id"]].merge(pd.read_csv(OOF_PATH), on="id", validate="one_to_one")["churn_prob"]
    test = ~pick
    print(f"\n在另一半 {test.sum():,} 位客戶上：風險因子數 AUC {roc_auc_score(y[test], score[test]):.3f}"
          f"，模型 AUC {roc_auc_score(y[test], model[test]):.3f}")
    print(y[test].groupby(score[test]).agg(客戶數="size", 流失率="mean").round(4).to_string())


if __name__ == "__main__":
    main()
