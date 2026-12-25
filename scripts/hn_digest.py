#!/usr/bin/env python3
"""
Daily Hacker News digest:
  - writes a Jekyll collection document to _hackers/YYYY-MM-DD-hackers-digest.md
  - optionally summarizes linked articles using Gemini
  - optionally sends the digest to Telegram (if credentials are set)

Env vars:
  GEMINI_API_KEY                        - optional; summaries skipped if missing
  TELEGRAM_API_TOKEN, TELEGRAM_CHAT_ID  - optional; Telegram is skipped if missing
  HN_STORY_COUNT  - stories to include (default 10)
  HN_MIN_SCORE    - minimum score (default 100)
  OUT_DIR         - output dir (default _hackers)
"""

import datetime as dt
import html
import os
import re
import sys
import time
import requests
from google import genai

HN_API = "https://hacker-news.firebaseio.com/v0"
TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"
JINA_READER = "https://r.jina.ai/{url}"

def get_item(item_id):
    r = requests.get(f"{HN_API}/item/{item_id}.json", timeout=10)
    r.raise_for_status()
    return r.json()

def fetch_stories(count, min_score):
    r = requests.get(f"{HN_API}/topstories.json", timeout=10)
    r.raise_for_status()
    ids = r.json()[:80]
    stories = []
    for sid in ids:
        item = get_item(sid)
        if not item or item.get("type") != "story" or item.get("score", 0) < min_score:
            continue
        stories.append(item)
        if len(stories) >= count:
            break
    if not stories:
        stories = [get_item(sid) for sid in ids[:count]]
    return stories

def fetch_article_text(url):
    """Fetches clean markdown text from a URL via Jina Reader."""
    r = requests.get(
        JINA_READER.format(url=url),
        headers={"Accept": "text/plain"},
        timeout=15,
    )
    r.raise_for_status()
    return r.text[:12000]

def summarize_story(client, story):
    """Fetches the story URL and generates a short summary via Gemini."""
    url = story.get("url")
    if not url:
        return None  # Skip self-posts like Ask HN / Show HN without external URLs

    try:
        article_text = fetch_article_text(url)
        if len(article_text.strip()) < 200:
            return None

        prompt = (
            "Summarize the following article in 2 concise, objective sentences "
            "for a daily tech digest. Focus on the core announcement, finding, or argument. "
            "Do not use introductory phrases like 'This article discusses'.\n\n"
            f"Title: {story.get('title', '')}\n\n"
            f"Content:\n{article_text}"
        )
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
        )
        return response.text.strip()
    except Exception as e:
        print(f"Skipping summary for {url}: {e}", file=sys.stderr)
        return None

def md_escape(text):
    return re.sub(r"([\\`*_\[\]<>])", r"\\\1", text)

def hn_link(s):
    return f"https://news.ycombinator.com/item?id={s['id']}"

def build_markdown(stories, today):
    front = (
        "---\n"
        "layout: post\n"
        f"title: \"Hackers digest - {today:%Y-%m-%d}\"\n"
        f"date: {today:%Y-%m-%d} 07:00:00 +0000\n"
        "category: hackers\n"
        "tags: [hacker-news, digest]\n"
        "---\n\n"
    )
    lines = []
    for i, s in enumerate(stories, 1):
        title = md_escape(s.get("title", "(no title)"))
        url = s.get("url", hn_link(s))
        lines.append(f"{i}. [{title}]({url})  ")
        lines.append(f"   ⬆ {s.get('score', 0)} · [{s.get('descendants', 0)} comments]({hn_link(s)})")
        if s.get("summary"):
            clean_summary = s["summary"].replace("\n", " ")
            lines.append(f"   > {clean_summary}")
        lines.append("")
    return front + "\n".join(lines) + "\n"

def build_telegram_chunks(stories, today, max_len=4000):
    chunks = []
    current_lines = [f"<b>📰 Hacker News Daily Digest ({today:%Y-%m-%d})</b>", ""]
    current_len = sum(len(line) + 1 for line in current_lines)

    for i, s in enumerate(stories, 1):
        url = s.get("url", hn_link(s))
        title = html.escape(s.get("title", "(no title)"))
        score = s.get("score", 0)
        comments = s.get("descendants", 0)

        item_lines = [
            f"{i}. <a href=\"{html.escape(url)}\">{title}</a>",
            f"   ⬆ {score} | 💬 <a href=\"{hn_link(s)}\">{comments} comments</a>",
        ]

        if s.get("summary"):
            clean_summary = html.escape(s["summary"].replace("\n", " "))
            item_lines.append(f"   <i>{clean_summary}</i>")

        item_lines.append("")
        item_block = "\n".join(item_lines)

        if current_len + len(item_block) > max_len and len(current_lines) > 2:
            chunks.append("\n".join(current_lines).strip())
            current_lines = [item_block]
            current_len = len(item_block) + 1
        else:
            current_lines.append(item_block)
            current_len += len(item_block) + 1

    if current_lines:
        chunks.append("\n".join(current_lines).strip())

    return chunks

def send_telegram(text, token, chat_id):
    r = requests.post(
        TELEGRAM_API.format(token=token),
        data={
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        },
        timeout=10,
    )
    if not r.ok:
        print(f"Telegram error: {r.status_code} {r.text}", file=sys.stderr)
        r.raise_for_status()

def main():
    count = int(os.environ.get("HN_STORY_COUNT", "10"))
    min_score = int(os.environ.get("HN_MIN_SCORE", "100"))
    out_dir = os.environ.get("OUT_DIR", "_hackers")
    today = dt.datetime.now(dt.timezone.utc).date()

    stories = fetch_stories(count, min_score)

    if os.environ.get("GEMINI_API_KEY"):
        client = genai.Client()
        for s in stories:
            s["summary"] = summarize_story(client, s)
            time.sleep(2)
    else:
        print("GEMINI_API_KEY not set, skipping summaries")

    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{today:%Y-%m-%d}-hackers-digest.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(build_markdown(stories, today))
    print(f"Wrote {path}")

    token = os.environ.get("TELEGRAM_API_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat_id:
        chunks = build_telegram_chunks(stories, today)
        for idx, chunk in enumerate(chunks, 1):
            send_telegram(chunk, token, chat_id)
            if idx < len(chunks):
                time.sleep(1.5)
        print(f"Telegram digest sent in {len(chunks)} message(s)")
    else:
        print("Telegram credentials not set, skipping")

if __name__ == "__main__":
    main()
