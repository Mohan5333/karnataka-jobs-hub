#!/usr/bin/env python3
"""Exports data/jobs.json and data/archive/*.json to d1/seed.sql for Cloudflare D1 import."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
ARCHIVE_DIR = DATA_DIR / "archive"
OUT_SQL = ROOT / "d1" / "seed.sql"

COLS = [
    "slug",
    "title",
    "organization",
    "category",
    "state",
    "education",
    "vacancies",
    "posted_date",
    "last_date",
    "summary",
    "official_url",
    "notification_pdf_url",
    "apply_url",
    "source_article_url",
    "source",
]


def sql_str(val: object) -> str:
    return "'" + str(val or "").replace("'", "''") + "'"


def main() -> int:
    jobs: list[dict] = []
    seen: set[str] = set()

    sources = [DATA_DIR / "jobs.json"]
    if ARCHIVE_DIR.exists():
        sources.extend(sorted(ARCHIVE_DIR.glob("*.json")))

    for path in sources:
        if not path.exists():
            continue
        rows = json.loads(path.read_text(encoding="utf-8"))
        for row in rows:
            slug = str(row.get("slug") or "").strip()
            if not slug or slug in seen:
                continue
            seen.add(slug)
            jobs.append(row)

    lines = []
    for j in jobs:
        vals = ", ".join(sql_str(j.get(c, "")) for c in COLS)
        is_new = 1 if j.get("is_new") else 0
        is_up = 1 if j.get("is_upcoming") else 0
        col_list = ", ".join(COLS) + ", is_new, is_upcoming"
        lines.append(f"INSERT OR REPLACE INTO jobs ({col_list}) VALUES ({vals}, {is_new}, {is_up});")

    OUT_SQL.parent.mkdir(parents=True, exist_ok=True)
    OUT_SQL.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] Wrote {len(lines)} jobs to {OUT_SQL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
