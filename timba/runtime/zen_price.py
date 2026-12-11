"""Price gate backed by the public OpenCode inference catalog."""

from collections.abc import Callable

import httpx

from timba.contracts import RuntimeFailure
from timba.runtime.builder import _FREE_CANDIDATES
from timba.runtime.models import request_json

CATALOG = "https://opencode.ai/inference/v1/models"
CHAT_BASE = "https://opencode.ai/inference/openai/v1"


def _read_catalog() -> dict:
    return request_json("GET", CATALOG, timeout=7, headers={"Accept": "application/json", "Cache-Control": "no-cache"})


def _verified_zero(cost: object) -> bool:
    if not isinstance(cost, dict) or cost.keys() != {"text"}:
        return False
    rates = cost["text"]
    if not isinstance(rates, dict) or rates.keys() != {"input", "output"}:
        return False
    for rate in rates.values():
        if not isinstance(rate, dict) or rate.keys() - {"price", "cache"} or "price" not in rate:
            return False
        cache = rate.get("cache", {})
        if not isinstance(cache, dict) or cache.keys() - {"read", "write"}:
            return False
        if any(type(value) not in (int, float) or value != 0 for value in (rate["price"], *cache.values())):
            return False
    return True


class ZeroPrice:
    """Require a current, exact match. Never reuse stale catalog data."""

    def __init__(self, read: Callable[[], dict] = _read_catalog) -> None:
        self.read = read

    def __call__(self, model: str) -> bool:
        if model not in _FREE_CANDIDATES:
            return False
        try:
            catalog = self.read()
            matches = [item for item in catalog["data"] if item.get("id") == model.split("/", 1)[1]]
            if len(matches) != 1:
                return False
            item = matches[0]
            return (
                item["owned_by"] == "opencode" and item["type"] == "chat"
                and item["api"]["chat-completions"]["base_url"] == CHAT_BASE
                and _verified_zero(item["cost"])
            )
        except (AttributeError, KeyError, OSError, TypeError, ValueError, httpx.HTTPError, RuntimeFailure):
            return False
