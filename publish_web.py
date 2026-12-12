"""Helper module to update Doyel Digest index.html and optionally push to GitHub."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import re
import subprocess
from typing import Any, Dict, List, Optional, Union

DEFAULT_HTML_PATH = Path(__file__).resolve().parent / "index.html"
DIGEST_SCRIPT_PATTERN = re.compile(
    r'(<script\s+id=["\']digest-data["\']\s+type=["\']application/json["\']\s*>)(.*?)(</script>)',
    re.DOTALL | re.IGNORECASE,
)

VALID_SECTIONS = (
    "News",
    "Sports",
    "Tech & AI",
    "Tech Articles",
    "Research Papers",
    "Books",
    "Crypto Market",
    "Skill Market Value",
    "Jobs",
)

BANGLA_SCRIPT_RE = re.compile(r"[\u0980-\u09FF]")

BD_ENGLISH_DOMAINS = (
    "thedailystar.net",
    "dhakatribune.com",
    "tbsnews.net",
    "bdnews24.com",
    "newagebd.net",
    "thefinancialexpress.com.bd",
)
BANGLA_NEWS_DOMAINS = (
    "prothomalo.com",
    "dhakapost.com",
    "kalerkantho.com",
    "jugantor.com",
    "bangla.bdnews24.com",
    "samakal.com",
    "ittefaq.com.bd",
)
SPORTS_URL_HINTS = (
    "/sports",
    "/sport",
    "espncricinfo.com",
    "cricbuzz.com",
    "espn.com",
    "bbc.com/sport",
    "goal.com",
    "skysports.com",
)
TECH_ARTICLE_DOMAINS = (
    "blog.cloudflare.com",
    "netflixtechblog.com",
    "engineering.fb.com",
    "github.blog/engineering",
    "aws.amazon.com/blogs/architecture",
    "stackoverflow.blog",
)
RESEARCH_DOMAINS = (
    "arxiv.org",
    "research.google",
    "huggingface.co/papers",
)
TECH_DOMAINS = (
    "techcrunch.com",
    "theverge.com",
    "arstechnica.com",
    "wired.com",
    "venturebeat.com",
    "technologyreview.com",
    "zdnet.com",
    "huggingface.co",
)
CRYPTO_DOMAINS = (
    "coindesk.com",
    "cointelegraph.com",
    "coinmarketcap.com",
    "coingecko.com",
    "decrypt.co",
    "bitcoinmagazine.com",
    "theblock.co",
    "dlnews.com",
    "cryptoslate.com",
    "beincrypto.com",
)
SKILL_DOMAINS = (
    "weforum.org",
    "stackoverflow.co",
    "linkedin.com/pulse",
    "upwork.com",
    "coursera.org",
    "hbr.org",
    "github.blog",
    "glassdoor.com/blog",
    "roadmap.sh",
    "levels.fyi",
)
JOB_URL_HINTS = (
    "bdjobs.com",
    "linkedin.com/jobs",
    "wellfound.com/jobs",
    "weworkremotely.com",
    "remoteok.com",
    "glassdoor.com/job",
    "bdjobscareers.com",
    "bdgovtjob.net",
    "/jobs",
    "/chakri",
    "/job-seek",
)

BOOK_DOMAINS = (
    "goodreads.com",
    "openlibrary.org",
    "books.google.com",
    "googlebooks.com",
    "archive.org/details",
    "gutenberg.org",
    "bookbub.com",
    "bookshop.org",
    "books.toscrape.com",
    "indianculture.gov.in/books",
    "bookchor.com",
    "notionpress.com",
    "bpbonline.com",
    "rokomari.com",
    "adhunik.com",
    "bnccertification.com",
)


OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "qwen3:8b"
REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "bn,en-US;q=0.9,en;q=0.8",
}


def _format_timestamp(dt: Optional[datetime] = None) -> str:
    """Format a timestamp consistently for the digest UI."""
    now = dt or datetime.now()
    return now.strftime("%b %d, %Y • %I:%M %p")


def _resolve_section(raw: Dict[str, Any], link: str) -> str:
    """Strictly route an item into one of the 6 exact Doyel Digest sections."""
    explicit = str(raw.get("section") or raw.get("category") or "").strip().lower()
    link_lower = link.lower()

    if any(hint in link_lower for hint in SPORTS_URL_HINTS) or explicit in ("sports", "sport"):
        return "Sports"

    if any(hint in link_lower for hint in JOB_URL_HINTS) or explicit in ("jobs", "job"):
        return "Jobs"

    if explicit in ("tech articles", "engineering") or any(
        d in link_lower for d in TECH_ARTICLE_DOMAINS
    ):
        return "Tech Articles"

    if explicit in ("research papers", "research", "papers") or any(
        d in link_lower for d in RESEARCH_DOMAINS
    ):
        return "Research Papers"

    if explicit in ("books", "book") or any(d in link_lower for d in BOOK_DOMAINS):
        return "Books"

    if explicit in ("tech & ai", "tech", "ai") or any(d in link_lower for d in TECH_DOMAINS):
        return "Tech & AI"

    if explicit in ("crypto market", "crypto") or any(d in link_lower for d in CRYPTO_DOMAINS):
        return "Crypto Market"

    if explicit in ("skill market value", "skills", "skill") or any(
        d in link_lower for d in SKILL_DOMAINS
    ):
        return "Skill Market Value"

    return "News"


FOOTBALL_KEYWORDS = (
    "football", "soccer", "premier league", "champions league", "la liga",
    "bundesliga", "serie a", "ligue 1", "fifa", "uefa", "world cup", "goal.com",
    "arsenal", "chelsea", "liverpool", "man utd", "manchester", "barcelona",
    "real madrid", "messi", "ronaldo", "ফুটবল", "মেসি", "রোনালদো",
    "প্রিমিয়ার লিগ", "চ্যাম্পিয়নস লিগ", "বাফুফে",
)
CRICKET_KEYWORDS = (
    "cricket", "espncricinfo", "cricbuzz", "test match", "odi", "t20",
    "ipl", "bpl", "psl", "bbl", "icc", "bcb", "shakib", "tamim", "liton",
    "virat", "rohit", "wicket", "century", "ক্রিকেট", "বিসিবি", "বিপিএল",
    "আইপিএল", "টেস্ট", "ওয়ানডে", "টি-টোয়েন্টি", "টি২০", "উইকেট", "সেঞ্চুরি",
)


def _resolve_sport_category(
    raw: Dict[str, Any], title: str, summary: str, link: str
) -> str:
    """Classify a Sports item strictly as Football, Cricket, or Other."""
    explicit = str(raw.get("sport_category") or "").strip()
    if explicit in ("Football", "Cricket", "Other"):
        return explicit

    haystack = f"{title} {summary} {link}".lower()
    if any(kw in haystack for kw in CRICKET_KEYWORDS):
        return "Cricket"
    if any(kw in haystack for kw in FOOTBALL_KEYWORDS):
        return "Football"
    return "Other"


def _normalize_schedule_entry(raw: Dict[str, Any]) -> Dict[str, str]:
    """Normalize a match schedule entry with teams, match_type, competition, time_bd, status, score/result."""
    return {
        "teams": str(raw.get("teams") or "TBA vs TBA").strip(),
        "match_type": str(raw.get("match_type") or "International").strip(),
        "competition": str(raw.get("competition") or "Tournament").strip(),
        "time_bd": str(raw.get("time_bd") or "Time not listed").strip(),
        "status": str(raw.get("status") or "Scheduled").strip(),
        # For finished/live matches this holds the outcome, e.g. a football
        # score "2-1" or a cricket result like "England won by 5 wickets".
        "score": str(raw.get("score") or "").strip(),
    }


def _resolve_language(
    raw: Dict[str, Any], section: str, title: str, summary: str, link: str
) -> str:
    """Detect Bangla, BD English, or English based on script, domain, and section."""
    sample_text = f"{title} {summary}"
    link_lower = link.lower()

    if BANGLA_SCRIPT_RE.search(sample_text):
        return "Bangla"
    if "bangla.bdnews24.com" in link_lower or any(
        d in link_lower for d in ("prothomalo.com", "dhakapost.com", "kalerkantho.com", "jugantor.com", "samakal.com", "ittefaq.com.bd")
    ):
        return "Bangla"

    if section == "Jobs" and "bdjobs.com" in link_lower:
        return "BD English"

    if section == "News" and (
        any(d in link_lower for d in BD_ENGLISH_DOMAINS)
        or "bangladesh" in sample_text.lower()
    ):
        return "BD English"

    explicit_lang = str(raw.get("language") or "").strip()
    if explicit_lang in ("Bangla", "BD English", "English"):
        if explicit_lang == "BD English" and section not in ("News", "Jobs"):
            return "English"
        return explicit_lang

    return "English"


def _fetch_article_paragraphs(link: str, timeout: int = 8) -> str:
    """Safely fetch an article page and extract clean main <p> paragraphs."""
    if not link or not link.startswith(("http://", "https://")):
        return ""
    try:
        import requests
        from bs4 import BeautifulSoup

        resp = requests.get(link, headers=REQUEST_HEADERS, timeout=timeout)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
        soup = BeautifulSoup(resp.text, "html.parser")

        container = soup.select_one("article") or soup.select_one("main") or soup
        for bad in container.select(
            "script, style, noscript, nav, header, footer, aside, figure, figcaption, "
            "[class*='related'], [class*='advertisement'], [class*='ad-'], [class*='promo']"
        ):
            bad.decompose()

        paragraphs: List[str] = []
        seen = set()
        for p in container.find_all("p"):
            text = " ".join(p.get_text(" ", strip=True).split())
            if len(text) < 30 or text in seen:
                continue
            seen.add(text)
            paragraphs.append(text)
        return "\n\n".join(paragraphs)
    except Exception:
        return ""


def _enrich_with_ollama(
    title: str,
    summary: str,
    section: str,
    source: str,
    language: str,
    timeout: int = 25,
) -> str:
    """Build a structured multi-paragraph breakdown from available context via Ollama."""
    try:
        import requests

        lang_instruction = (
            "Write in clean, natural Bengali."
            if language == "Bangla"
            else "Write in clear, concise English."
        )
        prompt = (
            f"Create a structured 2-3 paragraph news breakdown using ONLY the facts below. "
            f"Do NOT invent new facts, numbers, or quotes. {lang_instruction}\n\n"
            f"Section: {section}\nSource: {source}\nTitle: {title}\nContext: {summary}"
        )
        resp = requests.post(
            OLLAMA_URL,
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "think": False,
                "options": {"temperature": 0.2, "num_ctx": 2048, "num_predict": 450},
            },
            timeout=timeout,
        )
        resp.raise_for_status()
        raw_text = resp.json().get("response", "")
        cleaned = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL | re.IGNORECASE)
        cleaned = re.sub(r"<think>.*$", "", cleaned, flags=re.DOTALL | re.IGNORECASE).strip()
        return cleaned
    except Exception:
        return ""


def _normalize_item(raw: Dict[str, Any], index: int = 0) -> Dict[str, str]:
    """Normalize an item with strict section/language routing and full_content."""
    now = datetime.now()
    title = str(raw.get("title") or "Untitled").strip()
    summary = str(raw.get("summary") or "").strip()
    raw_full = raw.get("full_content")
    full_content = str(raw_full).strip() if raw_full is not None else ""
    source = str(raw.get("source") or "Web Source").strip()
    link = str(raw.get("link") or raw.get("url") or "#").strip()
    dt_str = str(raw.get("timestamp") or raw.get("datetime") or _format_timestamp(now)).strip()
    item_id = str(raw.get("id") or f"item-{int(now.timestamp())}-{index}").strip()

    section = _resolve_section(raw, link)
    language = _resolve_language(raw, section, title, summary, link)
    sport_category = (
        _resolve_sport_category(raw, title, summary, link)
        if section == "Sports"
        else ""
    )

    if (not full_content or len(full_content) <= len(summary) + 40) and link.startswith(("http://", "https://")):
        scraped = _fetch_article_paragraphs(link)
        if len(scraped) > len(full_content):
            full_content = scraped

    if not full_content or len(full_content) < 80:
        enriched = _enrich_with_ollama(title, summary or title, section, source, language, timeout=6)
        if enriched and len(enriched) > len(full_content):
            full_content = enriched

    if not full_content:
        full_content = summary or title
    if not summary:
        summary = full_content.split("\n\n", 1)[0][:260]

    raw_image = str(raw.get("image") or "").strip()
    image = raw_image if raw_image and not raw_image.startswith("data:") else ""

    byline = str(raw.get("byline") or raw.get("author") or "").strip()
    item_dict: Dict[str, str] = {
        "id": item_id,
        "section": section,
        "category": section,
        "language": language,
        "timestamp": dt_str,
        "datetime": dt_str,
        "title": title,
        "summary": summary,
        "full_content": full_content,
        "source": source,
        "url": link,
        "link": link,
        "image": image,
        "byline": byline,
    }
    if sport_category:
        item_dict["sport_category"] = sport_category
    return item_dict


def _git_publish(repo_dir: Path, commit_message: str = "Update digest") -> bool:
    """Stage, commit, and push index.html to origin/main without crashing offline."""
    try:
        subprocess.run(
            ["git", "add", "index.html"],
            cwd=repo_dir,
            check=True,
            capture_output=True,
            text=True,
        )
        commit_res = subprocess.run(
            ["git", "commit", "-m", commit_message],
            cwd=repo_dir,
            capture_output=True,
            text=True,
        )
        if commit_res.returncode != 0:
            combined = (commit_res.stdout + commit_res.stderr).lower()
            if "nothing to commit" in combined:
                return True
            return False

        subprocess.run(
            ["git", "push", "origin", "main"],
            cwd=repo_dir,
            check=True,
            capture_output=True,
            text=True,
        )
        return True
    except (subprocess.CalledProcessError, OSError):
        return False


def publish_digest_items(
    new_items: Union[Dict[str, Any], List[Dict[str, Any]]],
    html_path: Union[str, Path] = DEFAULT_HTML_PATH,
    max_items: int = 50,
    auto_push: bool = False,
    commit_message: str = "Auto update digest",
    schedules: Optional[Dict[str, List[Dict[str, Any]]]] = None,
) -> Dict[str, Any]:
    """Prepend new digest item(s) and optional schedules into index.html."""
    target_path = Path(html_path).resolve()
    html_content = target_path.read_text(encoding="utf-8")

    match = DIGEST_SCRIPT_PATTERN.search(html_content)
    if not match:
        raise ValueError(f'Could not find <script id="digest-data"> in {target_path}')

    existing_data = json.loads(match.group(2))
    existing_items: List[Dict[str, Any]] = list(existing_data.get("items", []))

    incoming_list = [new_items] if isinstance(new_items, dict) else list(new_items)
    existing_links = {
        str(it.get("link") or it.get("url") or "").strip().lower()
        for it in existing_items
        if (it.get("link") or it.get("url")) not in (None, "", "#")
    }
    existing_titles = {
        str(it.get("title") or "").strip().lower()
        for it in existing_items
        if it.get("title")
    }

    fresh_incoming: List[Dict[str, Any]] = []
    for item in incoming_list:
        raw_link = str(item.get("link") or item.get("url") or "").strip().lower()
        raw_title = str(item.get("title") or "").strip().lower()
        if (raw_link and raw_link != "#" and raw_link in existing_links) or (
            raw_title and raw_title in existing_titles
        ):
            continue
        if raw_link and raw_link != "#":
            existing_links.add(raw_link)
        if raw_title:
            existing_titles.add(raw_title)
        fresh_incoming.append(item)

    if not fresh_incoming and schedules is None:
        return {
            "status": "skipped",
            "added": 0,
            "count": len(existing_items),
            "lastUpdated": str(existing_data.get("lastUpdated") or ""),
            "git_pushed": False,
        }

    normalized_new = [_normalize_item(item, idx) for idx, item in enumerate(fresh_incoming)]

    merged_raw = normalized_new + existing_items
    # Per-section caps so one busy section (e.g. News) can't starve the others.
    # "other" sections (News, Sports, Crypto Market, Skill Market Value, Jobs)
    # share the max_items pool, but each also gets a hard per-section cap.
    per_section_cap = {
        "Tech Articles": 10,
        "Research Papers": 10,
        "News": 40,
        "Sports": 15,
        "Crypto Market": 10,
        "Skill Market Value": 10,
        "Jobs": 10,
        "Books": 15,
    }
    filtered_items: List[Dict[str, Any]] = []
    section_counts: Dict[str, int] = {}
    tech_art_count = 0
    research_count = 0
    other_count = 0
    for item in merged_raw:
        sec = item.get("section") or item.get("category") or "News"
        if sec in ("Tech Articles", "Research Papers"):
            cap = 10
            key = "Tech Articles" if sec == "Tech Articles" else "Research Papers"
            if section_counts.get(key, 0) >= cap:
                continue
            section_counts[key] = section_counts.get(key, 0) + 1
            if sec == "Tech Articles":
                tech_art_count += 1
            else:
                research_count += 1
            filtered_items.append(item)
        else:
            sec_cap = per_section_cap.get(sec, 10)
            if section_counts.get(sec, 0) >= sec_cap:
                continue
            if other_count >= max_items:
                continue
            section_counts[sec] = section_counts.get(sec, 0) + 1
            other_count += 1
            filtered_items.append(item)

    merged_items = filtered_items
    updated_at = _format_timestamp()

    existing_schedules = existing_data.get("schedules")
    if schedules is not None:
        final_schedules = {
            "football": [_normalize_schedule_entry(m) for m in schedules.get("football", [])],
            "cricket": [_normalize_schedule_entry(m) for m in schedules.get("cricket", [])],
        }
    elif isinstance(existing_schedules, dict):
        final_schedules = {
            "football": [_normalize_schedule_entry(m) for m in existing_schedules.get("football", [])],
            "cricket": [_normalize_schedule_entry(m) for m in existing_schedules.get("cricket", [])],
        }
    else:
        final_schedules = {"football": [], "cricket": []}

    updated_payload = {
        "lastUpdated": updated_at,
        "items": merged_items,
        "schedules": final_schedules,
    }
    formatted_json = json.dumps(updated_payload, ensure_ascii=False, indent=2)
    indented_json = "\n" + "\n".join("  " + line for line in formatted_json.splitlines()) + "\n  "

    new_html = DIGEST_SCRIPT_PATTERN.sub(
        lambda m: f"{m.group(1)}{indented_json}{m.group(3)}",
        html_content,
        count=1,
    )
    new_html = re.sub(
        r'(<span\s+id=["\']last-updated-label["\']\s*>)(.*?)(</span>)',
        lambda m: f"{m.group(1)}Updated: {updated_at}{m.group(3)}",
        new_html,
        count=1,
        flags=re.IGNORECASE | re.DOTALL,
    )
    target_path.write_text(new_html, encoding="utf-8")

    git_pushed = False
    if auto_push and (normalized_new or schedules is not None):
        git_pushed = _git_publish(target_path.parent, commit_message=commit_message)

    return {
        "status": "ok",
        "added": len(normalized_new),
        "count": len(merged_items),
        "lastUpdated": updated_at,
        "git_pushed": git_pushed,
    }


if __name__ == "__main__":
    print(f"publish_web ready. Target: {DEFAULT_HTML_PATH}")
