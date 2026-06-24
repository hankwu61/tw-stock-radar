"""Taiwan Stock Exchange (TWSE) MIS real-time quote adapter.

Fetches real-time stock quotes from the official TWSE MIS getStockInfo API.
No API key required.
"""
from __future__ import annotations

import json
import logging
import urllib.request
from typing import Optional

from data_adapters.base import Quote, QuoteAdapter

logger = logging.getLogger(__name__)


def _to_ex_ch(symbol: str) -> Optional[str]:
    sym = symbol.strip().upper()
    if sym.endswith(".TW"):
        code = sym[:-3]
        return f"tse_{code}.tw"
    elif sym.endswith(".TWO"):
        code = sym[:-4]
        return f"otc_{code}.tw"
    if sym.isdigit():
        return f"tse_{sym}.tw"
    return None


class TwseMisAdapter(QuoteAdapter):
    name = "twse_mis"

    def get_quote(self, symbol: str) -> Optional[Quote]:
        quotes = self.get_quotes([symbol])
        return quotes.get(symbol)

    def get_quotes(self, symbols: list[str]) -> dict[str, Quote]:
        if not symbols:
            return {}

        ex_ch_list = []
        for s in symbols:
            ex_ch = _to_ex_ch(s)
            if ex_ch:
                ex_ch_list.append(ex_ch)

        if not ex_ch_list:
            return {}

        ex_ch_str = "|".join(ex_ch_list)
        url = f"https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch={ex_ch_str}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})

        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            logger.warning("TWSE MIS request failed: %s", exc)
            return {}

        out: dict[str, Quote] = {}
        for msg in data.get("msgArray", []):
            try:
                c = msg.get("c", "")
                ex = msg.get("ex", "")
                sym = f"{c}.TW" if ex == "tse" else f"{c}.TWO"
                
                # Extract original case/suffix based on input symbols
                original_sym = next((s for s in symbols if s.upper() == sym), sym)

                # Parse price (z is current deal, y is yesterday close)
                price_str = msg.get("z") or msg.get("y")
                price = float(price_str) if price_str else None

                b_list = msg.get("b", "").split("_")
                a_list = msg.get("a", "").split("_")
                bid = float(b_list[0]) if b_list and b_list[0] else None
                ask = float(a_list[0]) if a_list and a_list[0] else None

                volume = float(msg.get("tv") or 0)

                out[original_sym] = Quote(
                    symbol=original_sym,
                    price=price,
                    bid=bid,
                    ask=ask,
                    volume=volume,
                    source=self.name,
                )
            except Exception as exc:
                logger.debug("Failed parsing TWSE MIS msg: %s", exc)
                continue

        return out
