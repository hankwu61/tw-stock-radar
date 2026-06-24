"""Tests for Taiwan stock transaction fee and tax calculations."""
from __future__ import annotations

import pandas as pd
import pytest

from app.components import data
from app.components.data import get_taiwan_tax_rate
from db import database as db


def test_get_taiwan_tax_rate():
    # Common Stock: 0.3%
    assert get_taiwan_tax_rate("2330.TW") == 0.003
    assert get_taiwan_tax_rate("2303.TW") == 0.003
    assert get_taiwan_tax_rate("2454.TW") == 0.003
    
    # ETF: 0.1%
    assert get_taiwan_tax_rate("0050.TW") == 0.001
    assert get_taiwan_tax_rate("0056.TW") == 0.001
    assert get_taiwan_tax_rate("006208.TW") == 0.001
    assert get_taiwan_tax_rate("00878.TW") == 0.001
    
    # ETN: 0.1%
    assert get_taiwan_tax_rate("02001T.TW") == 0.001
    
    # Bond ETF: 0%
    assert get_taiwan_tax_rate("00679B.TW") == 0.0
    assert get_taiwan_tax_rate("00720B.TW") == 0.0


def test_portfolio_table_and_totals(temp_db, monkeypatch):
    # Ensure st.cache_data is bypassed or cleared for this test
    # streamlit cache can be cleared by using the __wrapped__ or calling clear()
    data._cached_rows.clear()
    
    # Insert test data
    # 1. 2330.TW (Stock) - 1,000 shares at 1,000 avg cost. Price = 1,100.
    db.insert("holdings", {
        "symbol": "2330.TW", "name": "台積電", "shares": 1000, "avg_cost": 1000.0,
        "category": "long_term", "active": 1, "group_name": "Tech"
    })
    # 2. 0050.TW (ETF) - 2,000 shares at 150 avg cost. Price = 160.
    db.insert("holdings", {
        "symbol": "0050.TW", "name": "元大台灣50", "shares": 2000, "avg_cost": 150.0,
        "category": "long_term", "active": 1, "group_name": "ETF"
    })
    
    # Record current prices in price_ticks
    db.insert("price_ticks", {"symbol": "2330.TW", "price": 1100.0, "source": "test", "timestamp": "2026-06-24T12:00:00Z"})
    db.insert("price_ticks", {"symbol": "0050.TW", "price": 160.0, "source": "test", "timestamp": "2026-06-24T12:00:00Z"})

    # Call portfolio_table
    df = data.portfolio_table()
    assert not df.empty
    
    # Check 2330.TW row:
    # Buy Value = 1000 * 1000 = 1,000,000
    # Buy Fee = 1,000,000 * 0.001425 * 0.2 = 285.0
    # Buy Cost = 1,000,285.0
    # Sell Value = 1100 * 1000 = 1,100,000
    # Sell Fee = 1,100,000 * 0.001425 * 0.2 = 313.5
    # Sell Tax (Stock) = 1,100,000 * 0.003 = 3300.0
    # Unrealized PnL = (1,100,000 - 313.5 - 3300) - 1,000,285 = 1,096,386.5 - 1,000,285 = 96,101.5
    # PnL% = 96,101.5 / 1,000,285 * 100 = 9.60741%
    row_tsmc = df[df["代號"] == "2330.TW"].iloc[0]
    assert row_tsmc["市值"] == 1100000.00
    assert row_tsmc["未實現損益"] == 96101.50
    assert pytest.approx(row_tsmc["損益%"], abs=1e-2) == 9.61

    # Check 0050.TW row:
    # Buy Value = 150 * 2000 = 300,000
    # Buy Fee = 300,000 * 0.001425 * 0.2 = 85.5
    # Buy Cost = 300,085.5
    # Sell Value = 160 * 2000 = 320,000
    # Sell Fee = 320,000 * 0.001425 * 0.2 = 91.2
    # Sell Tax (ETF) = 320,000 * 0.001 = 320.0
    # Unrealized PnL = (320,000 - 91.2 - 320.0) - 300,085.5 = 319,588.8 - 300,085.5 = 19,503.3
    # PnL% = 19503.3 / 300085.5 * 100 = 6.4992%
    row_0050 = df[df["代號"] == "0050.TW"].iloc[0]
    assert row_0050["市值"] == 320000.00
    assert row_0050["未實現損益"] == 19503.30
    assert pytest.approx(row_0050["損益%"], abs=1e-2) == 6.50

    # Test portfolio_totals
    totals = data.portfolio_totals(df)
    # Total Market Value = 1,100,000 + 320,000 = 1,420,000
    assert totals["market_value"] == 1420000.00
    # Total Unrealized PnL = 96101.5 + 19503.3 = 115604.8
    assert totals["unrealized_pnl"] == 115604.80
    # Total Buy Cost = 1,000,285.0 + 300,085.5 = 1,300,370.5
    # Total PnL% = 115604.8 / 1,300,370.5 * 100 = 8.89014% -> 8.89%
    assert pytest.approx(totals["unrealized_pnl_pct"], abs=1e-2) == 8.89
