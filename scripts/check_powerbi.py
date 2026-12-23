"""用 Power BI Desktop 裡真正的 DAX 量值，和直接從原始資料算的答案比對。

需要：Windows 上的 Power BI Desktop 開著 powerbi/ChurnReport.pbip，而且已經重新整理過資料。
  uv run scripts/check_powerbi.py            # 比對
  uv run scripts/check_powerbi.py --refresh  # 先重新整理再比對
第一次執行會從 NuGet 下載 ADOMD 用戶端到 Windows 的 %TEMP%\\awpbi\\adomd。
"""
import argparse
import io
import subprocess
import sys
import urllib.request
import uuid
import zipfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# Windows 的 PowerShell 要用 Windows 路徑讀這個 repo 裡的 pbi_dax.ps1（\\wsl.localhost\...）
SCRIPT = subprocess.run(["wslpath", "-w", str(ROOT / "scripts" / "pbi_dax.ps1")], capture_output=True,
                        text=True).stdout.strip()
ADOMD = "https://www.nuget.org/api/v2/package/Microsoft.AnalysisServices.AdomdClient.retail.amd64"


def win_temp() -> tuple[str, Path]:
    t = subprocess.run(["powershell.exe", "-NoProfile", "-Command", "$env:TEMP"], capture_output=True,
                       text=True).stdout.strip()
    linux = subprocess.run(["wslpath", t], capture_output=True, text=True).stdout.strip()
    return t, Path(linux) / "awpbi"


def ensure_adomd(work: Path):
    if (work / "adomd" / "lib" / "net45" / "Microsoft.AnalysisServices.AdomdClient.dll").exists():
        return
    work.mkdir(parents=True, exist_ok=True)
    print("下載 ADOMD 用戶端")
    zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(ADOMD).read())).extractall(work / "adomd")


def run(mode: str, text: str) -> str:
    """tmsl：執行指令（重新整理）；dax：查詢，回傳 TSV。查詢文字寫到暫存檔再交給 PowerShell。"""
    wt, work = win_temp()
    ensure_adomd(work)
    name = f"query_{uuid.uuid4().hex[:8]}.txt"
    (work / name).write_text(text, encoding="utf-8")
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", SCRIPT, mode,
                            wt + "\\awpbi\\" + name], capture_output=True)
    finally:
        (work / name).unlink(missing_ok=True)
    out = r.stdout.decode("utf-8", "replace").replace("\r", "")
    if r.returncode or "Exception" in out:
        raise SystemExit(out + r.stderr.decode("utf-8", "replace"))
    return out


def answers() -> pd.DataFrame:
    """答案直接從原始資料 train.csv 和 out-of-fold 機率算，不讀 Power BI 用的匯出檔。"""
    from churn_features import count_risk_factors, engineer, load_artifacts, predict_segment
    df = pd.read_csv(ROOT / "train.csv")
    oof = pd.read_csv(ROOT / "oof_predictions.csv")
    d = df.merge(oof, on="id", validate="one_to_one")
    d["y"] = (d["Churn"] == "Yes").astype(int)
    d["p"] = d["churn_prob"].round(4)   # 匯出檔取到小數 4 位
    d["客群"] = predict_segment(engineer(df), load_artifacts(str(ROOT)))
    d["score"] = count_risk_factors(df)
    d["tenure_group"] = pd.cut(d["tenure"], [-1, 12, 24, 48, 999],
                               labels=["0-12 個月", "13-24 個月", "25-48 個月", "49 個月以上"]).astype(str)
    return d


def checks() -> list[tuple[str, str, float]]:
    d = answers()
    n, lost = len(d), (d["MonthlyCharges"] * d["y"]).sum()
    out = []

    def add(name, measure, want, *filters):
        out.append((name, f"CALCULATE ( {measure}, {', '.join(filters)} )" if filters else measure, float(want)))

    def group(name, g, f):
        m = g["MonthlyCharges"]
        add(f"{name} 客戶數", "[客戶數]", len(g), f)
        add(f"{name} 流失率", "[流失率]", g["y"].mean(), f)
        add(f"{name} 流失月營收", "[流失月營收]", (m * g["y"]).sum(), f)
        add(f"{name} 占流失月營收", "[流失月營收占比全體]", (m * g["y"]).sum() / lost, f)

    add("全體 客戶數", "[客戶數]", n)
    add("全體 流失率", "[流失率]", d["y"].mean())
    add("全體 預測流失率", "[預測流失率]", d["p"].mean())
    add("全體 月營收", "[月營收]", d["MonthlyCharges"].sum())
    add("全體 流失月營收", "[流失月營收]", lost)
    zh = {"合約": ("Contract", {"月租": "Month-to-month", "一年約": "One year", "兩年約": "Two year"}),
          "付款": ("PaymentMethod", {"電子支票": "Electronic check", "紙本支票": "Mailed check",
                                   "銀行自動轉帳": "Bank transfer (automatic)", "信用卡自動扣款": "Credit card (automatic)"}),
          "網路": ("InternetService", {"光纖": "Fiber optic", "DSL": "DSL", "無網路服務": "No"})}
    for c, (src, names) in zh.items():
        for new, old in names.items():
            group(new, d[d[src] == old], f"'客戶'[{c}] = \"{new}\"")
    for c, src in (("使用月數分組", "tenure_group"), ("客群", "客群")):
        for v, g in d.groupby(src):
            group(v, g, f"'客戶'[{c}] = \"{v}\"")
    for v, g in d.groupby("客群"):
        f = f"'客戶'[客群] = \"{v}\""
        add(f"{v} 平均使用月數", "[平均使用月數]", g["tenure"].mean(), f)
        add(f"{v} 平均月費", "[平均月費]", g["MonthlyCharges"].mean(), f)
        add(f"{v} 預測流失率", "[預測流失率]", g["p"].mean(), f)
    for v, g in d.groupby("score"):
        group(f"風險因子 {v} 個", g, f"'客戶'[風險因子數] = \"{v} 個\"")
    for name, hit in {"電子支票付款": d["PaymentMethod"] == "Electronic check", "月租合約": d["Contract"] == "Month-to-month",
                      "有網路但沒有線上安全": d["OnlineSecurity"] == "No", "光纖網路": d["InternetService"] == "Fiber optic",
                      "使用 12 個月以內": d["tenure"] <= 12, "有網路但沒有技術支援": d["TechSupport"] == "No"}.items():
        f = f"'風險因子'[因子] = \"{name}\""
        add(f"{name} 客戶占比", "[因子 客戶占比]", hit.mean(), f)
        add(f"{name} 有", "[因子 流失率]", d.loc[hit, "y"].mean(), f)
        add(f"{name} 沒有", "[因子 沒有時流失率]", d.loc[~hit, "y"].mean(), f)
    active, f = d[d["y"] == 0], "'客戶'[狀態] = \"留存\""
    add("在網 客戶數", "[客戶數]", len(active), f)
    add("在網 高風險人數", "[高風險人數]", (active["p"] >= 0.5).sum(), f)
    add("在網 風險加權月營收", "[風險加權月營收]", (active["p"] * active["MonthlyCharges"]).sum(), f)
    top = active.sort_values(["p", "id"], ascending=[False, True]).groupby("Contract").head(100)
    add("挽留名單 人數", "[客戶數]", len(top), "'客戶'[挽留名單] = \"是\"")
    add("挽留名單 風險加權月營收", "[風險加權月營收]", (top["p"] * top["MonthlyCharges"]).sum(), "'客戶'[挽留名單] = \"是\"")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    if ap.parse_args().refresh:
        print(run("tmsl", '{"refresh":{"type":"full","objects":[{"database":"__DB__"}]}}').strip())
    cs = checks()
    rows = ",\n".join(f'ROW ( "i", {i}, "v", 0.0 + ( {expr} ) )' for i, (_, expr, _) in enumerate(cs))
    got = {}
    for line in run("dax", f"EVALUATE UNION (\n{rows}\n)").strip().splitlines()[1:]:
        i, v = line.split("\t")
        got[int(i)] = float(v) if v else None
    bad = 0
    for i, (name, _, want) in enumerate(cs):
        v = got.get(i)
        ok = v is not None and abs(v - want) <= (0.01 if abs(want) > 10 else 1e-9)
        bad += not ok
        print(f"{'OK ' if ok else 'NG '} {name}: Power BI {v}  答案 {want}")
    print(f"\n{len(cs)} 項，{len(cs) - bad} 項一致，{bad} 項不一致")
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
