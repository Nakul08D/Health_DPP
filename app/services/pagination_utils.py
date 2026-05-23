"""
Shared pagination helpers for services.
"""

from __future__ import annotations

from typing import Callable, Dict, List, Optional, Tuple, TypeVar

T = TypeVar("T")


def fetch_all_pages(
    fetch_page: Callable[[Dict, int], Tuple[List[T], Dict]],
    logger,
    params: Dict,
    *,
    max_pages: int = 1000,
) -> Tuple[List[T], int]:
    """
    Fetch all pages using a page-based API and common pagination metadata.

    Returns a tuple of (all_items, last_page_number_processed).
    """
    all_items: List[T] = []
    current_page = 1
    total_pages: Optional[int] = None

    while current_page <= max_pages:
        page_items, pagination_info = fetch_page(params, current_page)

        if not page_items:
            break

        all_items.extend(page_items)

        if total_pages is None:
            total_pages = pagination_info.get("pages", 1)
            logger.info(f"Total pages to process: {total_pages}")

        total_records = pagination_info.get("total", "unknown")
        logger.info(
            f"Fetched {len(page_items)} records from page {current_page}. "
            f"Total so far: {len(all_items)}/{total_records}"
        )

        page_limit = pagination_info.get("limit", params.get("limit", 100))
        if current_page >= total_pages or len(page_items) < page_limit:
            logger.info(f"Reached last page ({current_page}/{total_pages})")
            break

        current_page += 1

    if current_page > max_pages:
        logger.warning("Reached safety limit of 1000 pages, stopping pagination")

    return all_items, current_page
