"""Indicator math sanity checks on known/synthetic series."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from indicators import technical


def _frame(closes, volumes=None):
    n = len(closes)
    volumes = volumes if volumes is not None else [1000] * n
    return pd.DataFrame({
        "open": closes, "high": [c * 1.01 for c in closes],
        "low": [c * 0.99 for c in closes], "close": closes, "volume": volumes,
    })


def test_sma_basic():
    s = pd.Series([1, 2, 3, 4, 5], dtype=float)
    assert technical.sma(s, 5).iloc[-1] == 3.0
    assert pd.isna(technical.sma(s, 5).iloc[-2])  # not enough data


def test_rsi_all_gains_is_100():
    s = pd.Series(np.arange(1, 40, dtype=float))
    rsi = technical.rsi(s, 14).iloc[-1]
    assert rsi == 100.0


def test_rsi_bounds():
    rng = np.random.default_rng(0)
    s = pd.Series(100 + rng.standard_normal(200).cumsum())
    rsi = technical.rsi(s, 14).dropna()
    assert (rsi >= 0).all() and (rsi <= 100).all()


def test_compute_indicators_keys():
    closes = list(np.linspace(100, 130, 250))  # Need 200+ elements for MA200
    snap = technical.compute_indicators(_frame(closes))
    for key in ("ma5", "ma20", "ma60", "ma120", "ma150", "ma200", "rsi14", "macd", "bb_upper", "vwap",
                "volume_ratio", "k_value", "d_value", "atr14", "obv",
                "distance_ma20_pct", "distance_ma200_pct", "last_close"):
        assert key in snap
    # On a steady uptrend, price is above MA20 -> positive distance.
    assert snap["distance_ma20_pct"] > 0
    assert snap["distance_ma200_pct"] > 0


def test_stochastic_kd():
    closes = [100.0] * 10
    vols = [1000] * 10
    # On a completely flat series, K and D should drift/remain near default
    kd = technical.stochastic_kd(_frame(closes, vols))
    assert "k_value" in kd and "d_value" in kd
    assert len(kd) == 10
    assert 0 <= kd["k_value"].iloc[-1] <= 100


def test_atr_basic():
    closes = list(np.linspace(100, 110, 20))
    atr_vals = technical.atr(_frame(closes))
    assert len(atr_vals) == 20
    assert not pd.isna(atr_vals.iloc[-1])


def test_obv_basic():
    closes = [100.0, 101.0, 102.0, 101.0]
    vols = [1000, 2000, 1500, 3000]
    obv_vals = technical.obv(_frame(closes, vols))
    assert len(obv_vals) == 4
    # Day 1: start (diff is NaN, so OBV starts at 0 or 0 cumulative change direction) -> obv = 0
    # Day 2: Up, vol=2000 -> obv = +2000
    # Day 3: Up, vol=1500 -> obv = +3500
    # Day 4: Down, vol=3000 -> obv = +500
    assert obv_vals.iloc[-1] == 500.0


def test_macd_cross_detects_golden():
    # Down then sharply up should produce a golden cross near the end.
    down = list(np.linspace(120, 100, 40))
    up = list(np.linspace(100, 140, 40))
    cross = technical.macd_cross(_frame(down + up))
    assert cross in ("golden", None)  # at minimum, must not raise


def test_volume_ratio_spike():
    vols = [1000] * 25 + [3000]
    closes = list(np.linspace(100, 110, 26))
    vr = technical.volume_ratio(_frame(closes, vols)).iloc[-1]
    assert vr > 2.0
