"""Helper module to update Doyel Digest index.html and optionally push to GitHub."""

from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

DEFAULT_HTML_PATH = Path(__file__).resolve().parent / "index.html"
DIGEST_SCRIPT_PATTERN = re.compile(
    r'(<script\s+id=["\']digest-data["\']\s+type=["\']application/json["\']\s*>)(.*?)(</script>)',
    re.DOTALL | re.IGNORECASE,
)


def _format_timestamp(dt: Optional[datetime] = None) -> str:
    """Format a timestamp consistently for the digest UI."""
    now = dt or datetime.now()
    return now.strftime("%b %d, %Y • %I:%M %p")


def _normalize_item(raw: Dict[str, Any], index: int = 0) -> Dict[str, str]:
    """Ensure a digest item has all required fields with safe string values."""
    now = datetime.now()
    category = str(raw.get("category") or "Daily Digest").strip()
    title = str(raw.get("title") or "Untitled").strip()
    summary = str(raw.get("summary") or "").strip()
    source = str(raw.get("source") or "Web Source").strip()
    url = str(raw.get("url") or "#").strip()
    dt_str = str(raw.get("datetime") or _format_timestamp(now)).strip()
    item_id = str(raw.get("id") or f"item-{int(now.timestamp())}-{index}").strip()

    return {
        "id": item_id,
        "category": category,
        "datetime": dt_str,
        "title": title,
        "summary": summary,
        "source": source,
        "url": url,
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
    """Prepend new digest item(s) into index.html, keep latest 30, and optionally push.

    Args:
        new_items: A single item dict or list of item dicts containing
            category, title, summary, url, and optional datetime/source/id.
        html_path: Path to index.html.
        max_items: Maximum number of items to retain (default: 30).
        auto_push: If True, run git add/commit/push inside try/except.
        commit_message: Git commit message when auto_push is True.

    Returns:
        Dict with updated item count, lastUpdated timestamp, and git_pushed status.
    """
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
