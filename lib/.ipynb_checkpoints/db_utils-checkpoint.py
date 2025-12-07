import sqlite3

DB_PATH = "data/db/trump_posts.db"


def save_posts(posts):
    """Save list of tweet dictionaries to SQLite database."""
    if not posts:
        print("No new posts to save.")
        return

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Updated schema: NO title field
    cursor.execute(
        """CREATE TABLE IF NOT EXISTS tweets (
            id TEXT PRIMARY KEY,
            content TEXT,
            published_at TEXT,
            url TEXT,
            author TEXT,
            fetch_timestamp TEXT
        )"""
    )

    for post in posts:
        cursor.execute(
            """INSERT OR IGNORE INTO tweets 
               (id, content, published_at, url, author, fetch_timestamp)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                post["id"],
                post["content"],
                post["published_at"],
                post["url"],
                post["author"],
                post["fetch_timestamp"]
            )
        )

    conn.commit()
    conn.close()
    print(f"✅ Saved {len(posts)} new posts to database")


def get_existing_ids():
    """Return a set of tweet IDs already in the database."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("CREATE TABLE IF NOT EXISTS tweets (id TEXT PRIMARY KEY, title TEXT, content TEXT, published_at TEXT, url TEXT, author TEXT, fetch_timestamp TEXT)")
    cursor.execute("SELECT id FROM tweets")
    rows = cursor.fetchall()
    conn.close()
    return set(r[0] for r in rows)