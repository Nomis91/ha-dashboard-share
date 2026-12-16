"""Validate guest sign-in origins. No connections are made to these hosts."""

import re
from ipaddress import ip_address
from urllib.parse import urlsplit

from .access import Denied, check

LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def origin(value, *, internal=False):
    """Allow a bare HTTPS origin, or HTTP on Home Assistant's internal URL."""
    check(isinstance(value, str) and 0 < len(value) <= 512, "invalid_origin")
    check(
        not any(c in value for c in "?#@\\%") and all(32 < ord(c) < 127 for c in value),
        "invalid_origin",
    )
    try:
        url = urlsplit(value)
        host = url.hostname
        port = url.port
    except ValueError as exc:
        raise Denied("invalid_origin", 400) from exc
    check(
        url.scheme == "https" or (internal and url.scheme == "http"), "invalid_origin"
    )
    check(
        host and url.path in ("", "/") and port != 0 and not url.netloc.endswith(":"),
        "invalid_origin",
    )
    try:
        ip = ip_address(host)
    except ValueError:
        parts = host.split(".")
        check(
            len(host) <= 253
            and all(LABEL.fullmatch(p) for p in parts)
            and not re.fullmatch(r"(?:[0-9]+|0x[0-9a-f]+)", parts[-1]),
            "invalid_origin",
        )
    else:
        host = f"[{ip}]" if ip.version == 6 else str(ip)
    suffix = (
        f":{port}" if port and port != (443 if url.scheme == "https" else 80) else ""
    )
    return f"{url.scheme}://{host}{suffix}"


def list_origins(source):
    """Only the authenticated admin endpoint returns these addresses."""
    result = []
    seen = set()
    for kind, raw in source.automatic_origins():
        try:
            address = origin(raw, internal=kind == "local")
        except Denied:
            continue
        if address not in seen:
            result.append({"kind": kind, "origin": address})
            seen.add(address)
    for address in source.custom_origins():
        if address not in seen:
            result.append({"kind": "custom", "origin": address})
        else:
            for row in result:
                if row["origin"] == address:
                    row["custom"] = True
    return result


def change_origin(source, data):
    address = origin(data.get("origin"))
    custom = list(source.custom_origins())
    if data["op"] == "add_origin":
        check(
            address not in {row["origin"] for row in list_origins(source)},
            "duplicate_origin",
        )
        check(len(custom) < 10, "origin_limit")
        custom.append(address)
    else:
        check(address in custom, "invalid_origin")
        custom.remove(address)
    source.set_custom_origins(custom)
    return {}
