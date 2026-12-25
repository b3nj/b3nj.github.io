#!/usr/bin/env python3
import json
import os
import re
import traceback
import urllib.request
import urllib.error
import yaml
import time

DATA_FILE = "_data/books.json"
OUTPUT_DIR = "books"
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")


def slugify(text):
    text = re.sub(r"[^\w\s-]", "", text.lower())
    return re.sub(r"[-\s]+", "-", text).strip("-")


def get_isbn(book):
    """Extract ISBN-13 preferentially, fall back to ISBN-10, from Google Books industryIdentifiers."""
    identifiers = book.get("industryIdentifiers", [])
    isbn13 = next((e["identifier"] for e in identifiers if e.get("type") == "ISBN_13"), None)
    isbn10 = next((e["identifier"] for e in identifiers if e.get("type") == "ISBN_10"), None)
    return isbn13 or isbn10, [e["identifier"] for e in identifiers]


def get_cover_url(book):
    image_links = book.get("imageLinks", {})
    # Prefer higher resolution if available, fall back to thumbnail
    url = (
        image_links.get("large")
        or image_links.get("medium")
        or image_links.get("thumbnail")
        or image_links.get("smallThumbnail")
    )
    if url:
        return url.replace("http://", "https://")
    identifiers = book.get("industryIdentifiers", [])
    isbn = next((e["identifier"] for e in identifiers if e.get("type") == "ISBN_13"), None)
    if isbn:
        return f"https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg"
    return None


def download_cover(url, dest_path):
    print(f"    -> Downloading cover from {url}")
    try:
        urllib.request.urlretrieve(url, dest_path)
        if os.path.getsize(dest_path) < 2000:
            os.remove(dest_path)
            print("    x Cover too small, likely a placeholder - discarded")
            return False
        print(f"    v Cover saved to {dest_path}")
        return True
    except Exception as e:
        print(f"    x Cover download failed: {e}")
        return False


def fetch_gemini_enrichment(book):
    """Ask Gemini for rich book metadata if not already cached in books.json."""
    if not GEMINI_API_KEY:
        return {}

    # Skip if already enriched in a previous run
    if book.get("gemini_enriched"):
        return book.get("gemini_data", {})

    title = book.get("title", "")
    authors = ", ".join(book.get("authors", []))
    isbn, _ = get_isbn(book)
    lang = book.get("language", "en")

    prompt = (
        f"Provide detailed bibliographic and literary information for the book:\n"
        f"Title: {title}\nAuthors: {authors}\nISBN: {isbn}\n"
        f"Write all text values in the language code '{lang}' (e.g., French if 'fr', English if 'en').\n"
        f"Return a JSON object with these exact keys:\n"
        f"- summary: A detailed 2-paragraph synopsis without major ending spoilers.\n"
        f"- categories: A list of 3 to 5 accurate genres/subjects.\n"
        f"- themes: A list of 3 to 5 main themes or topics.\n"
        f"- key_takeaways: A list of 3 bullet points (main ideas for non-fiction, or notable literary elements for fiction).\n"
        f"- similar_books: A list of 3 similar books in 'Title - Author' format.\n"
        f"- author_bio: A concise 2-sentence biography of the author."
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "response_mime_type": "application/json",
            "temperature": 0.3,
        },
    }

    max_retries = 3
    for attempt in range(max_retries):
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=25) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                raw_text = result["candidates"][0]["content"]["parts"][0]["text"]
                enriched = json.loads(raw_text)

                book["gemini_enriched"] = True
                book["gemini_data"] = enriched
                print("    v Enriched with Gemini")

                # Pace requests to stay under free-tier RPM limits
                time.sleep(5)
                return enriched

        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8", errors="ignore")
            if e.code == 429 and attempt < max_retries - 1:
                wait_seconds = 35 * (attempt + 1)
                print(f"    ! Rate limit hit (429). Waiting {wait_seconds}s before retry...")
                time.sleep(wait_seconds)
            else:
                print(f"    x Gemini enrichment failed: HTTP {e.code} - {err_body}")
                return {}
        except Exception as e:
            print(f"    x Gemini enrichment failed: {e}")
            return {}

    return {}

def main():
    with open(DATA_FILE, encoding="utf-8") as f:
        books = json.load(f)

    print(f"Found {len(books)} books to process\n")

    for i, book in enumerate(books):
        try:
            title = book.get("title", "Untitled")
            slug = slugify(title) or "unknown"

            isbn, isbn_list = get_isbn(book)
            page_dir = os.path.join(OUTPUT_DIR, slug if slug else isbn)

            for old_id in isbn_list:
                old_dir = os.path.join(OUTPUT_DIR, old_id)
                if old_dir != page_dir and os.path.exists(old_dir):
                    print(f"    Renaming {old_dir} -> {page_dir}")
                    os.rename(old_dir, page_dir)
                    break

            print(f"[{i+1}/{len(books)}] {title}")
            print(f"    ISBN: {isbn or 'none'} | folder: {page_dir}")

            # Enrich via Gemini (cached after first run)
            ai = fetch_gemini_enrichment(book)

            description = book.get("description") or ai.get("summary", "")
            categories = book.get("categories") or ai.get("categories", [])

            cover_url = get_cover_url(book)

            front_matter = {
                "layout":        "book",
                "title":         title,
                "subtitle":      book.get("subtitle", ""),
                "authors":       book.get("authors", []),
                "publisher":     book.get("publisher", ""),
                "published":     book.get("publishedDate", "")[:4],
                "pages":         book.get("pageCount"),
                "description":   description,
                "language":      book.get("language", ""),
                "categories":    categories,
                "themes":        ai.get("themes", []),
                "key_takeaways": ai.get("key_takeaways", []),
                "similar_books": ai.get("similar_books", []),
                "author_bio":    ai.get("author_bio", ""),
                "isbn":          isbn,
                "canonical":     book.get("canonicalVolumeLink", ""),
                "thumbnail":     cover_url,
                "slug":          slug,
            }

            os.makedirs(page_dir, exist_ok=True)
            print("    v Folder ready")

            if cover_url:
                cover_path = os.path.join(page_dir, "cover.jpg")
                if not os.path.exists(cover_path):
                    if download_cover(cover_url, cover_path):
                        front_matter["cover_local"] = f"/books/{slug if slug else isbn}/cover.jpg"
                else:
                    print("    Cover already exists, skipping download")
                    front_matter["cover_local"] = f"/books/{slug if slug else isbn}/cover.jpg"
            else:
                print("    No cover URL, skipping cover")

            with open(os.path.join(page_dir, "index.md"), "w", encoding="utf-8") as f:
                f.write("---\n")
                yaml.dump(front_matter, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
                f.write("---\n\n")
                # Also write the summary into the Markdown body so {{ content }} renders it automatically
                if description:
                    f.write(f"{description}\n")

            print("    v index.md written\n")

        except Exception:
            print(f"[{i+1}] ERROR on: {book.get('title', '?')}")
            traceback.print_exc()
            print()

    print("Done")

    for book in books:
        t = book.get("title", "Untitled")
        s = slugify(t) or "unknown"
        book["slug"] = s
        book["cover_local"] = f"/books/{s}/cover.jpg"

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(books, f, ensure_ascii=False, indent=2)

    print("books.json enriched with slug, cover_local, and Gemini metadata")


if __name__ == "__main__":
    main()
