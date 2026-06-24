"""Market Monitor — orchestrates all market-data ingestion.

Fast polling: every tracked symbol (holdings + watchlist) is polled every
WATCHLIST_POLL_SECONDS, with a hard floor of 5 seconds, through TWSE MIS API
with a fallback to yfinance.

All quotes land in price_ticks with an explicit source tag.
"""
from __future__ import annotations

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import time
from typing import Optional

from config.settings import settings
from data_adapters.base import Quote
from data_adapters.twse_mis import TwseMisAdapter
from data_adapters.yfinance_history import YFinanceAdapter
from db import database as db
from services._logsetup import setup

logger = setup("market_monitor")


class QuoteRouter:
    """Tries quote providers in order until one returns a price.

    TWSE MIS API is primary for Taiwan stocks. yfinance is fallback.
    """

    def __init__(self) -> None:
        self.twse = TwseMisAdapter()
        self.yf = YFinanceAdapter()

    def quote(self, symbol: str) -> Optional[Quote]:
        try:
            q = self.twse.get_quote(symbol)
            if q and q.price:
                return q
        except Exception as exc:
            logger.debug("TWSE MIS quote failed for %s: %s", symbol, exc)

        try:
            q = self.yf.get_quote(symbol)
            if q and q.price:
                return q
        except Exception as exc:
            logger.debug("yfinance quote failed for %s: %s", symbol, exc)
        return None

    def quotes(self, symbols: list[str]) -> dict[str, Quote]:
        """Fetch quotes for many symbols while minimizing API requests."""
        symbols = list(dict.fromkeys(symbols))
        out: dict[str, Quote] = {}
        if not symbols:
            return out

        try:
            out.update(self.twse.get_quotes(symbols))
        except Exception as exc:
            logger.debug("TWSE MIS batch quotes failed: %s", exc)

        # Fall back per missing symbol only
        missing = [s for s in symbols if s not in out]
        for sym in missing:
            try:
                q = self.yf.get_quote(sym)
                if q and q.price:
                    out[sym] = q
            except Exception as exc:
                logger.debug("yfinance fallback failed for %s: %s", sym, exc)
        return out


def poll_symbols(router: QuoteRouter, symbols: list[str]) -> int:
    written = 0
    for sym, q in router.quotes(symbols).items():
        if q and q.price:
            db.record_tick(sym, price=q.price, bid=q.bid, ask=q.ask,
                           volume=q.volume, source=q.source)
            written += 1
    return written


def poll_interval_seconds() -> int:
    """Fast quote polling floor for holdings + watchlist."""
    return max(settings.watchlist_poll_seconds, 5)


def run_forever() -> None:
    db.init_db()

    router = QuoteRouter()
    interval = poll_interval_seconds()
    last_prune = 0.0
    last_bar_refresh = 0.0
    logger.info("Market monitor running. interval=%ss", interval)

    while True:
        try:
            tracked = db.all_tracked_symbols()
            n = poll_symbols(router, tracked)

            now = time.time()
            # Periodically refresh daily bars for every tracked symbol.
            if now - last_bar_refresh >= 3600:
                logger.info("Refreshing daily bars via yfinance...")
                _refresh_bars(router.yf, tracked)
                last_bar_refresh = now

            if now - last_prune >= 300:
                pruned = db.prune_price_ticks(older_than_hours=72)
                last_prune = now
                if pruned:
                    logger.info("Pruned %d stale price ticks.", pruned)

            logger.info("Polled tracked=%d/%d.", n, len(tracked))
        except Exception as exc:
            logger.exception("Polling error: %s", exc)
        time.sleep(interval)


def _refresh_bars(yf: YFinanceAdapter, symbols: list[str]) -> None:
    """Upsert the most recent daily bars for all tracked symbols."""
    for sym in symbols:
        try:
            df = yf.get_bars(sym, "1Day", limit=3)
            if df is None or df.empty:
                continue
            for _, r in df.iterrows():
                try:
                    db.upsert_bar(sym, "1Day", open=float(r["open"]), high=float(r["high"]),
                                  low=float(r["low"]), close=float(r["close"]),
                                  volume=float(r["volume"]) if r["volume"] == r["volume"] else 0.0,
                                  timestamp=str(r["timestamp"]), source="yfinance")
                except Exception:
                    pass
        except Exception as exc:
            logger.debug("bar refresh failed for %s: %s", sym, exc)


if __name__ == "__main__":
    run_forever()
