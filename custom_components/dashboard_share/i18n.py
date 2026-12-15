"""Shared UI and error catalogs, separate from HA's config-flow translations."""

import json
import re
from functools import lru_cache
from pathlib import Path

TAG = re.compile(r"[a-z]{2,3}(?:-[a-z0-9]{2,8})*")


@lru_cache(maxsize=1)
def load_catalogs():
    """Called from the executor during setup. Never build paths from user input."""
    result = {}
    for path in sorted((Path(__file__).parent / "locale").glob("*.json")):
        code = path.stem.lower()
        if TAG.fullmatch(code):
            result[code] = json.loads(path.read_text(encoding="utf-8"))
    if not result.get("en", {}).get("ui") or not result["en"].get("errors"):
        raise ValueError("Missing English translation catalog")
    return result


def language(value, catalogs):
    if not isinstance(value, str):
        return "en"
    tag = value.strip().replace("_", "-").lower()
    if not TAG.fullmatch(tag):
        return "en"
    if tag in catalogs:
        return tag
    base = tag.split("-")[0]
    return base if base in catalogs else "en"


def translate(catalogs, locale, section, key):
    local = catalogs[language(locale, catalogs)].get(section, {})
    return (
        local.get(key)
        or catalogs["en"][section].get(key)
        or catalogs["en"]["ui"]["failed"]
    )


def public_catalogs(catalogs):
    return {
        code: {"name": data["name"], "ui": data.get("ui", {})}
        for code, data in catalogs.items()
    }
