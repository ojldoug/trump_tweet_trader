import feedparser
from datetime import datetime
from bs4 import BeautifulSoup
from dateutil import parser

RSS_URL = "https://www.trumpstruth.org/feed"

def clean_html(raw_html):
    return BeautifulSoup(raw_html, "html.parser").get_text()

def fetch_rss(max_tweets=None, existing_ids=None):
    if existing_ids is None:
        existing_ids = set()

    feed = feedparser.parse(RSS_URL)
    entries = []
    counter = 0

    for e in feed.entries:
        # Clean HTML → plain text
        content = clean_html(getattr(e, "summary", ""))

        if not content.strip():
            continue

        # Generate unique ID
        entry_id = getattr(e, "id", None)
        if not entry_id:
            fallback_published = getattr(e, "published", datetime.utcnow().isoformat())
            entry_id = f"{fallback_published.replace(':','').replace('-','').replace(' ','')}_{counter}"

        # Stop if we hit a previously saved tweet
        if entry_id in existing_ids:
            print("🛑 Reached tweet already in database, stopping fetch.")
            break

        # Convert RSS date → ISO-8601 (CRUCIAL FIX)
        published_raw = getattr(e, "published", "")
        try:
            published_iso = parser.parse(published_raw).isoformat()
        except:
            published_iso = datetime.utcnow().isoformat()

        entries.append({
            "id": entry_id,
            "content": content,
            "published_at": published_iso,   # FIXED
            "fetch_timestamp": datetime.utcnow().isoformat(),
            "url": getattr(e, "link", ""),
            "author": "Donald J. Trump"
        })

        counter += 1

        if max_tweets is not None and len(entries) >= max_tweets:
            break

    print(f"✅ Fetched {len(entries)} new tweets")
    return entries
