"""News fetcher — pulls headlines from Finnhub, FMP, and an RSS fallback.

Stored into news_items (deduplicated by URL). AI summarisation happens later
in news_analyzer so fetching stays fast and provider-agnostic.
"""
from __future__ import annotations

from typing import Optional

from config.settings import settings
from data_adapters.base import NewsArticle
from data_adapters.finnhub_client import FinnhubAdapter
from data_adapters.fmp_client import FMPAdapter
from db import database as db
from services._logsetup import setup

logger = setup("news_fetcher")

# Generic market RSS feeds used when no API news provider is configured.
_RSS_FEEDS = [
    "https://news.ltn.com.tw/rss/business.xml",              # LTN 自由時報財經新聞
    "https://feeds.feedburner.com/rsscna/finance",          # CNA 中央社產經新聞
    "https://money.udn.com/rssfeed/news/1001/5590?ch=money",  # UDN 經濟日報
]


def _parse_published_date(entry) -> str:
    parsed = getattr(entry, "published_parsed", None)
    if parsed:
        try:
            from datetime import datetime, timezone
            dt = datetime(*parsed[:6], tzinfo=timezone.utc)
            return dt.strftime("%Y-%m-%dT%H:%M:%fZ")
        except Exception:
            pass
    return getattr(entry, "published", "")


def _from_rss(limit: int) -> list[NewsArticle]:
    try:
        import feedparser
    except Exception:
        return []
    all_articles: list[NewsArticle] = []
    for feed_url in _RSS_FEEDS:
        try:
            parsed = feedparser.parse(feed_url)
        except Exception as exc:
            logger.debug("RSS parse failed %s: %s", feed_url, exc)
            continue
        
        feed_title = parsed.feed.get("title", "RSS") if hasattr(parsed, "feed") else "RSS"
        if "中央社" in feed_title:
            feed_title = "中央社"
        elif "自由時報" in feed_title:
            feed_title = "自由時報"
        elif "經濟日報" in feed_title:
            feed_title = "經濟日報"
            
        for entry in parsed.entries[:limit]:
            all_articles.append(NewsArticle(
                title=getattr(entry, "title", ""),
                source=feed_title,
                url=getattr(entry, "link", ""),
                published_at=_parse_published_date(entry),
                summary=getattr(entry, "summary", "")[:500],
            ))
            
    # Sort by publication date descending (most recent first)
    all_articles.sort(key=lambda x: x.published_at, reverse=True)
    return all_articles[:limit]

def _store(article: NewsArticle) -> bool:
    if not article.url:
        return False
    existing = db.query_one("SELECT id FROM news_items WHERE url=?", (article.url,))
    if existing:
        return False
    db.insert("news_items", {
        "title": article.title, "source": article.source, "url": article.url,
        "published_at": article.published_at, "summary": article.summary,
        "related_symbols": article.related_symbols, "created_at": db.utcnow_iso(),
    })
    return True




def fetch_and_store(limit: int = 10, symbols: Optional[list[str]] = None) -> int:
    """Fetch up to `limit` articles and store new ones. Returns count stored."""
    articles: list[NewsArticle] = []

    finnhub = FinnhubAdapter()
    fmp = FMPAdapter()

    if symbols:
        for sym in symbols:
            if finnhub.enabled:
                articles += finnhub.get_news(sym, limit=3)
            elif fmp.enabled:
                articles += fmp.get_news(sym, limit=3)
    else:
        if finnhub.enabled:
            articles += finnhub.get_news(None, limit=limit)
        elif fmp.enabled:
            articles += fmp.get_news(None, limit=limit)

    if not articles:
        logger.info("No API news provider configured/available; using RSS fallback.")
        articles = _from_rss(limit)

    stored = sum(1 for a in articles if _store(a))
    logger.info("Fetched %d articles, stored %d new.", len(articles), stored)
    return stored


if __name__ == "__main__":
    db.init_db()
    fetch_and_store(limit=10)
