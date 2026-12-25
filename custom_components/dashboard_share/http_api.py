"""HTTP boundary shared with integration tests."""

import json
from collections.abc import Mapping
from datetime import date, time
from pathlib import Path

from aiohttp import web

from .access import Denied, check
from .i18n import translate

BASE = "/api/dashboard_share"
HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Content-Security-Policy": "default-src 'none'; img-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
}


class ShareEncoder(json.JSONEncoder):
    """Use the standard library for our API and account-store serialization."""

    def default(self, obj):
        if isinstance(obj, (date, time)):
            return obj.isoformat()
        if isinstance(obj, (set, frozenset)):
            return list(obj)
        if isinstance(obj, Mapping):
            return dict(obj)
        if isinstance(obj, Path):
            return obj.as_posix()
        return super().default(obj)


def encode_response(data):
    return json.dumps(
        data,
        cls=ShareEncoder,
        ensure_ascii=True,
        allow_nan=False,
        separators=(",", ":"),
    )


def reject_constant(_value):
    raise ValueError("Non-finite JSON value")


async def respond(request, service, catalogs, *, admin=False):
    lang = "en"
    try:
        check(
            request.headers.get("Sec-Fetch-Site") not in {"cross-site", "same-site"},
            "forbidden",
            403,
        )
        if admin:
            user = request.get("hass_user")
            check(user and user.is_admin, "admin_required", 403)
        check(service is not None, "inactive", 503)
        check(request.content_type == "application/json", status=415)
        limit = 256 * 1024 if admin else 64 * 1024
        check(not request.content_length or request.content_length <= limit, status=413)
        payload = bytearray()
        async for part in request.content.iter_chunked(8192):
            payload.extend(part)
            check(len(payload) <= limit, status=413)
        try:
            data = json.loads(payload.decode(), parse_constant=reject_constant)
            # Reject lone surrogate characters and floating-point overflow.
            json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (ValueError, RecursionError) as err:
            raise Denied("invalid_json", 400) from err
        check(isinstance(data, dict))
        lang = data.get("lang")
        if admin:
            result = await service.admin(data)
        else:
            result = await service.guest(
                data, request.headers.get("X-Guest-Session", ""), request.remote
            )
        return web.json_response(result, headers=HEADERS, dumps=encode_response)
    except Denied as err:
        return web.json_response(
            {
                "message": translate(catalogs, lang, "errors", str(err)),
                "code": str(err),
            },
            status=err.status,
            headers=HEADERS,
            dumps=encode_response,
        )


async def picture(request, service):
    """Answer an image element. Links are signed, denied ones get an empty reply."""
    try:
        check(
            request.headers.get("Sec-Fetch-Site") not in {"cross-site", "same-site"},
            "forbidden",
            403,
        )
        check(service is not None, "inactive", 503)
        image = await service.picture(request.match_info["entity_id"], request.query)
    except Denied as err:
        return web.Response(status=err.status, headers=HEADERS)
    return web.Response(
        body=image.content, content_type=image.content_type, headers=HEADERS
    )


PANEL_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob: https:; font-src 'self' data:; media-src 'self' blob: https:; "
    "worker-src 'self' blob:; frame-src 'self' https:; frame-ancestors 'self'; base-uri 'none'; form-action 'none'"
)
