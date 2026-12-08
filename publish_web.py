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
    "Crypto Market",
    "Skill Market Value",
)

BANGLA_SCRIPT_RE = re.compile(r"[\u0980-\u09FF]")

BD_ENGLISH_DOMAINS = (
    "thedailystar.net",
    "dhakatribune.com",
    "tbsnews.net",
    "bdnews24.com",
)
BANGLA_NEWS_DOMAINS = (
    "prothomalo.com",
    "kalerkantho.com",
    "jugantor.com",
    "bangla.bdnews24.com",
)
SPORTS_URL_HINTS = (
    "/sports",
    "/sport",
    "espncricinfo.com",
    "espn.com",
    "bbc.com/sport",
)
TECH_DOMAINS = (
    "techcrunch.com",
    "theverge.com",
    "arstechnica.com",
    "wired.com",
    "venturebeat.com",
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
)
SKILL_DOMAINS = (
    "weforum.org",
    "stackoverflow.co",
    "linkedin.com",
    "upwork.com",
    "coursera.org",
    "hbr.org",
    "github.blog",
    "glassdoor.com",
)


def _format_timestamp(dt: Optional[datetime] = None) -> str:
    """Format a timestamp consistently for the digest UI."""
    now = dt or datetime.now()
    return now.strftime("%b %d, %Y • %I:%M %p")


def _resolve_section(raw: Dict[str, Any], link: str) -> str:
    """Strictly route an item into one of the 5 exact Doyel Digest sections."""
    explicit = str(raw.get("section") or raw.get("category") or "").strip().lower()
    link_lower = link.lower()

    if any(hint in link_lower for hint in SPORTS_URL_HINTS):
        return "Sports"
    if explicit in ("sports", "sport"):
        return "Sports"

    if explicit in ("tech & ai", "tech", "ai") or any(d in link_lower for d in TECH_DOMAINS):
        return "Tech & AI"

    if explicit in ("crypto market", "crypto") or any(d in link_lower for d in CRYPTO_DOMAINS):
        return "Crypto Market"

    if explicit in ("skill market value", "skills", "skill", "jobs", "job") or any(
        d in link_lower for d in SKILL_DOMAINS
    ):
        return "Skill Market Value"

    return "News"


def _resolve_language(
    raw: Dict[str, Any], section: str, title: str, summary: str, link: str
) -> str:
    """Detect Bangla, BD English, or English based on script, domain, and section."""
    sample_text = f"{title} {summary}"
    link_lower = link.lower()

    if BANGLA_SCRIPT_RE.search(sample_text):
        return "Bangla"
    if "bangla.bdnews24.com" in link_lower or any(
        d in link_lower for d in ("prothomalo.com", "kalerkantho.com", "jugantor.com")
    ):
        return "Bangla"

    if section == "News" and (
        any(d in link_lower for d in BD_ENGLISH_DOMAINS)
        or "bangladesh" in sample_text.lower()
    ):
        return "BD English"

    explicit_lang = str(raw.get("language") or "").strip()
    if explicit_lang in ("Bangla", "BD English", "English"):
        if explicit_lang == "BD English" and section != "News":
            return "English"
        return explicit_lang

    return "English"


def _normalize_item(raw: Dict[str, Any], index: int = 0) -> Dict[str, str]:
    """Normalize an item with strict section/language routing and UI compatibility."""
    now = datetime.now()
    title = str(raw.get("title") or "Untitled").strip()
    summary = str(raw.get("summary") or "").strip()
    raw_full = raw.get("full_content")
    full_content = str(raw_full).strip() if raw_full is not None else ""
    if not full_content:
        full_content = summary or title
    if not summary:
        summary = full_content[:240]
    source = str(raw.get("source") or "Web Source").strip()
    link = str(raw.get("link") or raw.get("url") or "#").strip()
    dt_str = str(raw.get("timestamp") or raw.get("datetime") or _format_timestamp(now)).strip()
    item_id = str(raw.get("id") or f"item-{int(now.timestamp())}-{index}").strip()

    section = _resolve_section(raw, link)
    language = _resolve_language(raw, section, title, summary, link)

    return {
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
    }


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
    max_items: int = 30,
    auto_push: bool = False,
    commit_message: str = "Update digest",
) -> Dict[str, Any]:
    """Prepend new digest item(s) into index.html, keep latest 30, and optionally push."""
    target_path = Path(html_path).resolve()
    html_content = target_path.read_text(encoding="utf-8")

    match = DIGEST_SCRIPT_PATTERN.search(html_content)
    if not match:
        raise ValueError(f'Could not find <script id="digest-data"> in {target_path}')

    existing_data = json.loads(match.group(2))
    existing_items: List[Dict[str, Any]] = list(existing_data.get("items", []))

    incoming_list = [new_items] if isinstance(new_items, dict) else list(new_items)
    normalized_new = [_normalize_item(item, idx) for idx, item in enumerate(incoming_list)]

    merged_items = (normalized_new + existing_items)[:max_items]
    updated_at = _format_timestamp()

    updated_payload = {
        "lastUpdated": updated_at,
        "items": merged_items,
    }
    formatted_json = json.dumps(updated_payload, ensure_ascii=False, indent=2)
    indented_json = "\n" + "\n".join("  " + line for line in formatted_json.splitlines()) + "\n  "

    new_html = DIGEST_SCRIPT_PATTERN.sub(
        lambda m: f"{m.group(1)}{indented_json}{m.group(3)}",
        html_content,
        count=1,
    )
    target_path.write_text(new_html, encoding="utf-8")

    git_pushed = False
    if auto_push:
        git_pushed = _git_publish(target_path.parent, commit_message=commit_message)

    return {
        "status": "ok",
        "count": len(merged_items),
        "lastUpdated": updated_at,
        "git_pushed": git_pushed,
    }


if __name__ == "__main__":
    print(f"publish_web ready. Target: {DEFAULT_HTML_PATH}")
