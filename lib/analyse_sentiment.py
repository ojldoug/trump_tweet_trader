# src/analyse_sentiment.py
import os
import sqlite3
import json
import re
from datetime import datetime
from typing import List, Dict, Any

# Use OpenAI client you're using in this project.
# This example uses the `openai`-style interface shown earlier:
from openai import OpenAI

DB_PATH = "data/db/trump_posts.db"
MODEL_NAME = "gpt-4o-mini"   # change if you prefer another model

def init_sentiment_table():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
    CREATE TABLE IF NOT EXISTS sentiment (
        id INTEGER PRIMARY KEY,
        post_id TEXT UNIQUE,
        trading_exists INTEGER,
        tickers TEXT,
        direction TEXT,
        intensity TEXT,
        time_horizon TEXT,
        confidence REAL,
        reasoning TEXT,
        raw_response TEXT,
        model TEXT,
        analysed_at TEXT
    )
    """)
    conn.commit()
    conn.close()

def get_unanalysed_posts(limit: int = 50) -> List[Dict[str, Any]]:
    """
    Return up to `limit` posts that don't yet have a sentiment row.
    Each item is a dict with keys: id, title, content, published_at, url.
    """
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        SELECT id, title, content, published_at, url
        FROM tweets
        WHERE id NOT IN (SELECT post_id FROM sentiment)
        ORDER BY published_at DESC
        LIMIT ?
    """, (limit,))
    rows = c.fetchall()
    conn.close()
    posts = []
    for r in rows:
        posts.append({
            "id": r[0],
            "title": r[1],
            "content": r[2],
            "published_at": r[3],
            "url": r[4]
        })
    return posts

def build_prompt(post_text: str, max_tickers: int = 5) -> str:
    """
    Prompt the LLM to output JSON ONLY with the required fields.
    Keep it strict to make parsing robust.
    """
    prompt = f"""
You are a financial sentiment extraction assistant. Given the social post below, extract structured trading-relevant information. This version should detect both explicit stock mentions AND indirect signals such as: macroeconomic predictions, commodity outlook, policy impacts, sector implications, or events likely to move markets.

Output pure JSON only.

Rules:
1. Output exactly one JSON object, no explanation outside it.
2. Required keys (use these EXACT names):
   - trading_exists: boolean
   - tickers: list
   - direction: string        // 'bullish', 'bearish', or 'neutral'
   - intensity: string        // 'very', 'moderate', 'slight', 'none'
   - time_horizon: string     // 'intraday', '1-3 days', '1-3 weeks', 'months', or 'unspecified'
   - confidence: number       // 0.0 to 1.0
   - reasoning: string        // short justification (1–2 sentences)

3. Set trading_exists = true if **any of the following**:
   - Explicit mention of a stock, ticker, company, ETF, index, sector, commodity.
   - Prediction or implication of market direction (e.g., “markets will crash”, “oil will surge”).
   - Policy changes that clearly impact sectors (energy, defense, tech, pharma, infrastructure, tariffs, taxes).
   - Economic indicators suggesting market movement (inflation, interest rates, recession, unemployment).
   - Geopolitical events with market impact (China, tariffs, war, sanctions).

4. If trading sentiment exists but **no clear ticker**, infer likely sectors or representative tickers (e.g., oil → “XLE”, defense → “LMT”, tech crackdown → “QQQ”). Only do this when reasonable.

5. If no trading relevance at all:
   - trading_exists=false
   - tickers=[]
   - direction='neutral'
   - intensity='none'
   - time_horizon='unspecified'
   - confidence=0.0
   - reasoning: brief explanation.

6. Keep JSON compact. No additional fields.

Post:
\"\"\"{post_text}\"\"\"
"""
    return prompt

def extract_json_from_text(text: str) -> Dict[str, Any]:
    """
    Try to find JSON in the model response. If parse fails, attempt to clean and parse.
    """
    # Try direct json load
    try:
        return json.loads(text)
    except Exception:
        pass

    # Try to extract a {...} substring
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        candidate = match.group(0)
        # Try to fix common issues: single quotes -> double quotes
        candidate_fixed = candidate.replace("\n", " ").replace("'", '"')
        # Remove trailing commas
        candidate_fixed = re.sub(r",\s*}", "}", candidate_fixed)
        candidate_fixed = re.sub(r",\s*]", "]", candidate_fixed)
        try:
            return json.loads(candidate_fixed)
        except Exception:
            pass

    raise ValueError("Could not parse JSON from model response.")

def validate_and_normalize(out: Dict[str, Any]) -> Dict[str, Any]:
    """
    Ensure expected keys exist and types are correct; provide defaults if necessary.
    """
    normalized = {}
    normalized['trading_exists'] = bool(out.get('trading_exists', False))
    tickers = out.get('tickers', []) or []
    if isinstance(tickers, str):
        # sometimes model returns comma-separated string
        tickers = [t.strip() for t in tickers.split(",") if t.strip()]
    normalized['tickers'] = tickers[:10]  # cap
    direction = (out.get('direction') or 'neutral').lower()
    if direction not in ('bullish', 'bearish', 'neutral'):
        direction = 'neutral'
    normalized['direction'] = direction
    intensity = (out.get('intensity') or 'none').lower()
    if intensity not in ('very', 'moderate', 'slight', 'none'):
        intensity = 'none'
    normalized['intensity'] = intensity
    time_horizon = out.get('time_horizon') or 'unspecified'
    normalized['time_horizon'] = str(time_horizon)
    # confidence
    try:
        conf = float(out.get('confidence', 0.0))
        conf = max(0.0, min(1.0, conf))
    except Exception:
        conf = 0.0
    normalized['confidence'] = conf
    reasoning = out.get('reasoning') or ''
    normalized['reasoning'] = str(reasoning)[:2000]  # clamp length
    return normalized

def map_names_to_tickers(names: List[str]) -> List[str]:
    """
    Placeholder: map company names to tickers. For now, just return the input.
    You can later implement a lookup using an offline CSV or an API.
    """
    # TODO: implement mapping using a local lookup or external API
    return names

def save_sentiment(post_id: str, structured: Dict[str, Any], raw_response: str, model: str = MODEL_NAME):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    init_sentiment_table()
    now = datetime.utcnow().isoformat()
    c.execute("""
    INSERT OR REPLACE INTO sentiment
      (post_id, trading_exists, tickers, direction, intensity, time_horizon, confidence, reasoning, raw_response, model, analysed_at)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        str(post_id),
        1 if structured['trading_exists'] else 0,
        json.dumps(structured['tickers'], ensure_ascii=False),
        structured['direction'],
        structured['intensity'],
        structured['time_horizon'],
        float(structured['confidence']),
        structured['reasoning'],
        raw_response,
        model,
        now
    ))
    conn.commit()
    conn.close()

def analyse_posts(api_key: str = None, max_count: int = 20):
    """
    Main entry point. Fetch unanalysed posts and analyse them with the LLM.
    """
    if api_key is None:
        api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY not set in environment")

    client = OpenAI(api_key=api_key)
    init_sentiment_table()

    posts = get_unanalysed_posts(limit=max_count)
    if not posts:
        print("No new posts to analyse.")
        return

    for p in posts:
        text = (p.get('title') or '') + "\n\n" + (p.get('content') or '')
        prompt = build_prompt(text)
        # Call LLM
        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": "You are a precise JSON-outputting financial sentiment extraction assistant."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.0
            )
            raw = response.choices[0].message.content
        except Exception as e:
            print("LLM call failed:", e)
            raw = f"LLM_ERROR: {e}"

        # Parse JSON
        try:
            parsed = extract_json_from_text(raw)
        except Exception as e:
            # If parsing fails, save raw response with trading_exists=false but keep raw for audit
            print(f"Failed to parse model JSON for post {p['id']}: {e}")
            structured = {
                "trading_exists": False,
                "tickers": [],
                "direction": "neutral",
                "intensity": "none",
                "time_horizon": "unspecified",
                "confidence": 0.0,
                "reasoning": "Failed to parse model response."
            }
            save_sentiment(p['id'], structured, raw, MODEL_NAME)
            continue

        # Normalize and validate
        structured = validate_and_normalize(parsed)
        # Optionally attempt to map names -> tickers
        structured['tickers'] = map_names_to_tickers(structured['tickers'])
        # Save
        save_sentiment(p['id'], structured, raw, MODEL_NAME)
        print(f"Saved sentiment for post {p['id']} (exists={structured['trading_exists']}, tickers={structured['tickers']}, dir={structured['direction']})")

    print("✅ Analysis complete.")
