from .apis import collect_remote_apis
from .rss import collect_rss
from .search import collect_search
from .web import collect_web_pages, fetch_page_text

__all__ = [
    "collect_remote_apis",
    "collect_rss",
    "collect_search",
    "collect_web_pages",
    "fetch_page_text",
]
