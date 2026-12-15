"""Home Assistant adapter for Dashboard Share."""

from pathlib import Path

from aiohttp import web
from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import HomeAssistantView
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .access import Denied, check
from .http_api import BASE, HEADERS, respond
from .service import Service

DOMAIN = "dashboard_share"
PANEL = "dashboard-share"
FILES = {
    "guest": "text/html",
    "guest.js": "text/javascript",
    "admin.js": "text/javascript",
    "style.css": "text/css",
}


class Lovelace:
    """Isolate version-dependent Core interfaces here."""

    def __init__(self, hass):
        self.hass = hass
        self.state = hass.states.get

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
                or "Übersicht",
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

    async def rename(self, key, original, updated):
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


class AdminView(HomeAssistantView):
    url = BASE + "/admin"
    name = "api:dashboard_share:admin"
    requires_auth = True

    def __init__(self, hass):
        self.hass = hass

    async def post(self, request):
        return await respond(request, self.hass.data.get(DOMAIN), admin=True)


class GuestView(HomeAssistantView):
    url = BASE + "/session"
    name = "api:dashboard_share:session"
    requires_auth = False

    def __init__(self, hass):
        self.hass = hass

    async def post(self, request):
        return await respond(request, self.hass.data.get(DOMAIN))


class Asset(HomeAssistantView):
    requires_auth = False

    def __init__(self, name, content):
        self.name = "api:dashboard_share:" + name.replace(".", "_")
        self.url = f"{BASE}/{name}"
        self.content = content
        self.mime = FILES[name]

    async def get(self, request):
        return web.Response(text=self.content, content_type=self.mime, headers=HEADERS)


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
        sidebar_title="Freigaben",
        sidebar_icon="mdi:account-key-outline",
        module_url=f"{BASE}/admin.js?v=1",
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
