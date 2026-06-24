"""Build config/stock_universe.json — a static list of Taiwan stock symbols with names.

Run once (or whenever you want to refresh the list):
    python scripts/build_stock_universe.py

Sources:
  1. TWSE (上市) securities catalog
  2. TPEx (上櫃) securities catalog
"""
from __future__ import annotations

import json
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

OUTPUT = PROJECT_ROOT / "config" / "stock_universe.json"

class TWSEParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self.current_row: list[str] = []
        self.current_cell: str = ""
        self.in_td: bool = False
        self.in_tr: bool = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self.in_tr = True
            self.current_row = []
        elif tag == "td":
            self.in_td = True
            self.current_cell = ""

    def handle_endtag(self, tag: str) -> None:
        if tag == "tr":
            self.in_tr = False
            if self.current_row:
                self.rows.append(self.current_row)
        elif tag == "td":
            self.in_td = False
            self.current_row.append(self.current_cell.strip())

    def handle_data(self, data: str) -> None:
        if self.in_td:
            self.current_cell += data


def fetch_securities(url: str) -> list[list[str]]:
    print(f"Fetching: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as response:
        html_content = response.read().decode("cp950", errors="replace")
    
    parser = TWSEParser()
    parser.feed(html_content)
    return parser.rows


def build() -> list[dict[str, str]]:
    twse_url = "https://isin.twse.com.tw/isin/C_public.jsp?strMode=2"
    tpex_url = "https://isin.twse.com.tw/isin/C_public.jsp?strMode=4"

    # Fetch lists from TWSE & TPEx
    twse_rows = fetch_securities(twse_url)
    print(f"  Retrieved {len(twse_rows)} raw rows from TWSE.")
    tpex_rows = fetch_securities(tpex_url)
    print(f"  Retrieved {len(tpex_rows)} raw rows from TPEx.")

    seen: dict[str, str] = {}

    # Valid prefixes for equities / ETFs:
    # ES: Common shares
    # CE: ETFs
    # EP: Preferred shares
    # ED: Depositary receipts (DRs)
    valid_prefixes = {"ES", "CE", "EP", "ED"}

    # Process TWSE (suffix: .TW)
    for r in twse_rows:
        if len(r) >= 7:
            cfi = r[5]
            if cfi and cfi[:2] in valid_prefixes:
                parts = r[0].split(None, 1)
                if len(parts) == 2:
                    symbol, name = parts[0].strip(), parts[1].strip()
                    if symbol and name:
                        seen[f"{symbol}.TW"] = name

    # Process TPEx (suffix: .TWO)
    for r in tpex_rows:
        if len(r) >= 7:
            cfi = r[5]
            if cfi and cfi[:2] in valid_prefixes:
                parts = r[0].split(None, 1)
                if len(parts) == 2:
                    symbol, name = parts[0].strip(), parts[1].strip()
                    if symbol and name:
                        seen[f"{symbol}.TWO"] = name

    universe = [{"symbol": k, "name": v} for k, v in sorted(seen.items())]
    print(f"Total unique parsed symbols: {len(universe)}")
    return universe


if __name__ == "__main__":
    universe = build()
    if not universe:
        print("[ERROR] No symbols parsed, keeping existing file.")
        sys.exit(1)
        
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(universe, f, ensure_ascii=False, indent=2)
    print(f"Successfully written -> {OUTPUT}")
