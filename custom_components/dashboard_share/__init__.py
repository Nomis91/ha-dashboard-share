"""Home Assistant adapter for Dashboard Share."""

from datetime import timedelta
from functools import partial
from pathlib import Path

import hass_frontend
from aiohttp import web
from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import HomeAssistantView
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.const import __version__
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.json import json_dumps
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .access import Denied, check
from .http_api import BASE, HEADERS, PANEL_CSP, respond
from .service import Service

DOMAIN = "dashboard_share"
PANEL = "dashboard-share"
FILES = {
    "guest": "text/html",
    "guest.js": "text/javascript",
    "admin.js": "text/javascript",
    "style.css": "text/css",
    "panel.html": "text/html",
    "panel.js": "text/javascript",
    "language.js": "text/javascript",
}


class Lovelace:
    """Isolate version-dependent Core interfaces here."""

    def __init__(self, hass):
        self.hass = hass
        self.state = hass.states.get

    async def native(self, key):
        hass = self.hass
        board = self.sources()[key]
        res = hass.data[LOVELACE_DATA].resources
        if not res.loaded:
            await res.async_load()
            res.loaded = True
        return {
            "app": await hass.async_add_executor_job(_entrypoint),
            "version": __version__,
            "resources": list(res.async_items()),
            "modules": list(hass.data[frontend.DATA_EXTRA_MODULE_URL].urls),
            "themes": {
                "themes": hass.data[frontend.DATA_THEMES],
                "default_theme": hass.data[frontend.DATA_DEFAULT_THEME],
                "default_dark_theme": hass.data.get(frontend.DATA_DEFAULT_DARK_THEME),
            },
            "mode": board.mode,
            "path": board.url_path or "lovelace",
            "zone": hass.config.time_zone,
            "units": hass.config.units.as_dict(),
            "currency": hass.config.currency,
        }

    async def history(self, entities):
        if "recorder" not in self.hass.config.components:
            return {}
        from homeassistant.components.recorder.history import get_significant_states
        from homeassistant.helpers.recorder import get_instance

        end = dt_util.utcnow()
        start = end - timedelta(hours=24)
        query = partial(
            get_significant_states,
            self.hass,
            start,
            end,
            entity_ids=entities,
            no_attributes=True,
            include_start_time_state=False,
            compressed_state_format=True,
        )
        rows = await get_instance(self.hass).async_add_executor_job(query)
        return {
            eid: [
                {"s": row["s"], "lu": row["lu"]}
                for row in entries[-4000:]
                if start.timestamp() <= row["lu"] <= end.timestamp()
            ]
            for eid, entries in rows.items()
            if eid in entities
        }

    async def forecast(self, eid, kind):
        data = await self.hass.services.async_call(
            "weather",
            "get_forecasts",
            {"entity_id": eid, "type": kind},
            blocking=True,
            return_response=True,
        )
        return (data or {}).get(eid, {}).get("forecast", [])

    async def control(self, domain, action, payload):
        await self.hass.services.async_call(domain, action, payload, blocking=True)

    def sources(self):
        result = {}
        for path, board in self.hass.data[LOVELACE_DATA].dashboards.items():
            info = board.config or {}
            key = f"{board.mode}:{info.get('id') or path or '_default'}"
            result[key] = board
        return result

    def catalog(self):
        return {
            key: {
                "title": (board.config or {}).get("title")
                or board.url_path
                or (
                    "Übersicht"
                    if self.hass.config.language.startswith("de")
                    else "Overview"
                ),
                "storage": board.mode == "storage",
            }
            for key, board in self.sources().items()
        }

    async def load(self, key):
        board = self.sources().get(key)
        check(board, "Dashboard ist nicht mehr verfügbar.", 404)
        try:
            return await board.async_load(False)
        except (HomeAssistantError, OSError) as exc:
            raise Denied(
                "Keine gespeicherte Dashboard-Konfiguration verfügbar.", 404
            ) from exc

    async def save(self, key, original, updated):
        board = self.sources().get(key)
        check(
            board
            and board.mode == "storage"
            and await board.async_load(False) == original,
            "Dashboard wurde geändert.",
            409,
        )
        await board.async_save(updated)
        check(
            await board.async_load(False) == updated,
            "Änderung konnte nicht bestätigt werden.",
            500,
        )


def _entrypoint():
    return (
        "/frontend_latest/"
        + next((hass_frontend.where() / "frontend_latest").glob("app.*.js")).name
    )


class AdminView(HomeAssistantView):
    url = BASE + "/admin"
    name = "api:dashboard_share:admin"
    requires_auth = True

    def __init__(self, hass):
        self.hass = hass

    async def post(self, request):
        return await respond(
            request, self.hass.data.get(DOMAIN), admin=True, dumps=json_dumps
        )


class GuestView(HomeAssistantView):
    url = BASE + "/session"
    name = "api:dashboard_share:session"
    requires_auth = False

    def __init__(self, hass):
        self.hass = hass

    async def post(self, request):
        return await respond(request, self.hass.data.get(DOMAIN), dumps=json_dumps)


class Asset(HomeAssistantView):
    requires_auth = False

    def __init__(self, name, content):
        self.name = "api:dashboard_share:" + name.replace(".", "_")
        self.url = f"{BASE}/{name}"
        self.content = content
        self.mime = FILES[name]
        self.headers = HEADERS.copy()
        if name == "panel.html":
            self.headers["Content-Security-Policy"] = PANEL_CSP

    async def get(self, request):
        return web.Response(
            text=self.content, content_type=self.mime, headers=self.headers
        )


async def async_setup(hass, config):
    """Routes are registered once. Both API endpoints fail closed on unload."""
    hass.http.register_view(AdminView(hass))
    hass.http.register_view(GuestView(hass))
    for name in FILES:
        path = (
            Path(__file__).parent / "www" / ("guest.html" if name == "guest" else name)
        )
        content = await hass.async_add_executor_job(path.read_text, "utf-8")
        hass.http.register_view(Asset(name, content))
    return True


def _store(hass, entry):
    return Store(
        hass, 1, f"{DOMAIN}.{entry.entry_id}", private=True, atomic_writes=True
    )


async def async_setup_entry(hass, entry):
    store = _store(hass, entry)
    accounts = await store.async_load() or {}
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL,
        webcomponent_name="dashboard-share-admin",
        sidebar_title="Freigaben"
        if hass.config.language.startswith("de")
        else "Shares",
        sidebar_icon="mdi:account-key-outline",
        module_url=f"{BASE}/admin.js?v=2",
        require_admin=True,
    )
    hass.data[DOMAIN] = Service(
        Lovelace(hass), store, accounts, dt_util.now, hass.async_add_executor_job
    )
    return True


async def async_unload_entry(hass, entry):
    service = hass.data.pop(DOMAIN)
    service.running = False
    service.sessions.tokens.clear()
    async with service.lock:
        frontend.async_remove_panel(hass, PANEL)
    return True


async def async_remove_entry(hass, entry):
    await _store(hass, entry).async_remove()
