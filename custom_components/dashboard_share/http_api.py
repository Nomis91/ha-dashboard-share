"""HTTP boundary shared with integration tests."""

import json

from aiohttp import web

from .access import Denied, check

BASE = "/api/dashboard_share"
HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
}


async def respond(request, service, *, admin=False):
    try:
        if admin:
            user = request.get("hass_user")
            check(user and user.is_admin, "Administratorrechte erforderlich.", 403)
        check(service is not None, "Integration ist deaktiviert.", 503)
        check(request.content_type == "application/json", status=415)
        limit = 256 * 1024 if admin else 64 * 1024
        check(not request.content_length or request.content_length <= limit, status=413)
        payload = bytearray()
        async for part in request.content.iter_chunked(8192):
            payload.extend(part)
            check(len(payload) <= limit, status=413)
        try:
            data = json.loads(payload.decode())
        except (ValueError, RecursionError) as err:
            raise Denied("Ungültige JSON-Daten.", 400) from err
        check(isinstance(data, dict))
        if admin:
            result = await service.admin(data)
        else:
            result = await service.guest(
                data, request.headers.get("X-Guest-Session", ""), request.remote
            )
        return web.json_response(result, headers=HEADERS)
    except Denied as err:
        return web.json_response(
            {"message": str(err)}, status=err.status, headers=HEADERS
        )
