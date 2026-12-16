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


def local_address(api):
    if api is None or api.use_ssl:
        return None
    try:
        ip = ip_address(api.local_ip)
    except ValueError:
        return None
    if ip.is_loopback or ip.is_unspecified or ip.is_link_local:
        return None
    host = f"[{ip}]" if ip.version == 6 else str(ip)
    return f"http://{host}:{api.port}"


CLOUDFLARED = "9074a9fa_cloudflared"
NGINX = "core_nginx_proxy"


def app_addresses(slug, info, api, internal):
    """Extract only explicit HA routes. Never forward app settings."""
    options = info.options
    if not isinstance(options, dict) or info.state != "started":
        return
    if slug == NGINX:
        port = (info.network or {}).get("443/tcp")
        if port:
            yield "nginx", f"https://{options.get('domain') or ''}:{port}"
    elif slug == CLOUDFLARED and not options.get("tunnel_token"):
        yield "cloudflare", f"https://{options.get('external_hostname') or ''}"
        targets = {internal, local_address(api)}
        if api:
            scheme = "https" if api.use_ssl else "http"
            for host in ("homeassistant", "homeassistant.local.hass.io"):
                targets.add(f"{scheme}://{host}:{api.port}")
        hosts = options.get("additional_hosts")
        for item in hosts if isinstance(hosts, list) else ():
            if not isinstance(item, dict):
                continue
            try:
                target = origin(item.get("service"), internal=True)
            except Denied:
                continue
            if target in targets:
                yield "cloudflare", f"https://{item.get('hostname') or ''}"


def list_origins(source, extra=()):
    """Only the authenticated admin endpoint returns these addresses."""
    result = []
    seen = set()
    for kind, raw in (*source.automatic_origins(), *extra):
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


def change_origin(source, data, extra=()):
    address = origin(data.get("origin"))
    custom = list(source.custom_origins())
    if data["op"] == "add_origin":
        check(
            address not in {row["origin"] for row in list_origins(source, extra)},
            "duplicate_origin",
        )
        check(len(custom) < 10, "origin_limit")
        custom.append(address)
    else:
        check(address in custom, "invalid_origin")
        custom.remove(address)
    source.set_custom_origins(custom)
    return {}
