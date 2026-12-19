"""export_for_dashboard.py 的回歸測試：cube 加總要對得回明細，任何篩選組合都一樣。

執行（在專案根目錄）：uv run --with pytest python -m pytest -q
"""
import json

import numpy as np
import pandas as pd
import pytest
from test_churn_features import ART, random_customers

import export_for_dashboard as ed
import export_for_tableau as ex


@pytest.fixture(scope="module")
def dash():
    """模擬 build_mart 的輸出，再做成 dashboard 明細。"""
    n = 4000
    rng = np.random.default_rng(7)
    m = random_customers(n, seed=7)
    m.insert(0, "id", np.arange(n))
    m["是否流失"] = rng.integers(0, 2, n)
    m["預測流失機率"] = rng.uniform(0, 1, n)
    m["客群"] = rng.choice(["高風險客", "一般客", "高價值客", "超穩定低風險客"], n)
    m["使用月數分組"] = pd.cut(m["tenure"], ex.TENURE_BINS, labels=ex.TENURE_LABELS)
    return ex.build_dashboard(m)


@pytest.fixture(scope="module")
def cube(dash):
    return ed.cube(dash)


def test_cube_totals_match_detail(dash, cube):
    assert cube["客戶數"].sum() == len(dash)
    assert cube["流失人數"].sum() == dash["流失人數"].sum()
    assert cube["高風險人數"].sum() == dash["高風險人數"].sum()
    assert cube["使用月數合計"].sum() == dash["使用月數"].sum()
    for col in ["月營收", "流失月營收", "預期流失月營收"]:
        assert cube[col].sum() == pytest.approx(dash[col].sum())
    assert cube["預測流失機率合計"].sum() == pytest.approx(dash["預測流失機率"].sum(), rel=1e-6)


def test_cube_has_one_row_per_combination(cube):
    assert not cube.duplicated(ed.DIMS).any()


def test_sort_columns_follow_their_dimension(cube):
    """一個月費區間只對到一個區間排序、一個風險等級只對到一個等級排序，加進分組鍵不會拆出多餘的列。"""
    assert (cube.groupby("月費區間")["區間排序"].nunique() == 1).all()
    assert (cube.groupby("風險等級")["等級排序"].nunique() == 1).all()


@pytest.mark.parametrize("dim", ed.DIMS)
def test_any_slice_matches_detail(dash, cube, dim):
    """挑一個維度值篩選，從 cube 加總算的流失率要等於直接從明細算的。"""
    value = dash[dim].astype(str).iloc[0]
    detail = dash[dash[dim].astype(str) == value]
    part = cube[cube[dim].astype(str) == value]
    assert part["客戶數"].sum() == len(detail)
    assert part["流失人數"].sum() / part["客戶數"].sum() == pytest.approx(detail["流失率"].mean())


def test_two_filters_together(dash, cube):
    d = dash[(dash["合約類型"] == "Month-to-month") & (dash["客群"] == "高風險客")]
    c = cube[(cube["合約類型"] == "Month-to-month") & (cube["客群"] == "高風險客")]
    assert c["客戶數"].sum() == len(d)
    assert c["預期流失月營收"].sum() == pytest.approx(d["預期流失月營收"].sum())


def test_retention_list_matches_flag_and_carries_filter_columns(dash):
    r = ed.retention_list(dash)
    assert len(r) == (dash["挽留名單"] == "是").sum()
    assert set(ed.DIMS) <= set(r.columns)
    for _, g in r.groupby("合約類型"):
        assert g["預測流失機率"].is_monotonic_decreasing


def test_model_summary_reads_meta():
    m = ed.model_summary(ART).iloc[0]
    assert m["cv_auc"] == ART["meta"]["cv_auc"]
    assert m["n_rows"] == ART["meta"]["n_rows"]


def test_written_json_has_no_nan(tmp_path, monkeypatch):
    monkeypatch.setattr(ed, "OUT_DIR", str(tmp_path))
    dq = pd.DataFrame({"欄位名稱": ["a", "總筆數"], "缺值數": pd.array([0, None], dtype="Int64")})
    ed.write("dq.json", dq, "code")
    text = (tmp_path / "dq.json").read_text(encoding="utf-8")
    assert "NaN" not in text
    assert json.loads(text)["rows"][1]["缺值數"] is None
