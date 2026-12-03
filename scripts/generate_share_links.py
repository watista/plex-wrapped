#!/usr/bin/env python3
"""Create a personal login link for every user with a computed wrapped.

Each link opens that user's wrapped without Plex login (same as POST /admin/links).
Run this on the web server with the production .env, so PUBLIC_URL,
SHARE_LINK_SECRET and the database match the running app.
"""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.admin.links import ShareLinkManager
from app.config import get_settings
from app.models.cache import WrappedCache
from app.telegram.loader import load_user_mapping

LOCAL_HOSTS = ("localhost", "127.0.0.1", "0.0.0.0")


def _contacts_by_user_id(mapping: dict[str, Any]) -> dict[int, dict[str, str]]:
    """Telegram id and Plex email per Plex user id, from user_mapping.json."""
    contacts: dict[int, dict[str, str]] = {}
    for telegram_id, entry in mapping.items():
        if not isinstance(entry, dict) or entry.get("plex_user_id") is None:
            continue
        contacts[int(entry["plex_user_id"])] = {
            "telegram_id": str(telegram_id),
            "plex_email": str(entry.get("plex_email") or ""),
        }
    return contacts


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a login link for every user with a wrapped")
    parser.add_argument("--year", type=int, default=None, help="Wrapped year (default: WRAPPED_YEAR)")
    parser.add_argument(
        "--user-id",
        type=int,
        action="append",
        dest="user_ids",
        help="Only this user id (repeat for several)",
    )
    parser.add_argument("--max-views", type=int, default=None, help="Max opens per link (default: unlimited)")
    parser.add_argument(
        "--output",
        default=None,
        help="CSV file to write (default: data/share_links_<year>.csv)",
    )
    args = parser.parse_args()

    settings = get_settings()
    year = args.year or settings.wrapped_year
    public_url = settings.public_url.rstrip("/")

    if any(host in public_url for host in LOCAL_HOSTS):
        print(
            f"WARNING: PUBLIC_URL is {public_url}; these links only work on this machine. "
            "Run this on the server with the production .env.",
            file=sys.stderr,
        )
    if year != settings.wrapped_year:
        print(
            f"WARNING: --year {year} differs from WRAPPED_YEAR={settings.wrapped_year}. "
            f"The web app shows WRAPPED_YEAR, so users would see {settings.wrapped_year}.",
            file=sys.stderr,
        )

    cache = WrappedCache(settings)
    manager = ShareLinkManager(settings, cache)
    links = manager.create_links_for_year(
        year,
        user_ids=set(args.user_ids) if args.user_ids else None,
        max_views=args.max_views,
    )
    if not links:
        print(
            f"No cached wrapped for {year} in {cache.path}. Run scripts/compute_wrapped.py first.",
            file=sys.stderr,
        )
        sys.exit(1)

    contacts = _contacts_by_user_id(load_user_mapping(settings))
    output = Path(args.output) if args.output else settings.resolve_path(f"data/share_links_{year}.csv")
    output.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig so Excel shows names with accents correctly.
    with output.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(["user_id", "display_name", "username", "telegram_id", "plex_email", "url"])
        for link in links:
            contact = contacts.get(link.user_id, {})
            writer.writerow(
                [
                    link.user_id,
                    link.display_name,
                    link.username,
                    contact.get("telegram_id", ""),
                    contact.get("plex_email", ""),
                    link.url,
                ]
            )

    valid_until = datetime.now(timezone.utc) + timedelta(days=settings.share_link_expiry_days)
    print(f"Website: {public_url}")
    print(
        f"Created {len(links)} links for {year}, valid until {valid_until.date().isoformat()} "
        f"(SHARE_LINK_EXPIRY_DAYS={settings.share_link_expiry_days})"
    )
    for link in links:
        print(f"  {link.display_name or link.username or link.user_id}: {link.url}")
    print(f"Saved to {output}")


if __name__ == "__main__":
    main()
