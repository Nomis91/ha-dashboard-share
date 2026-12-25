"""Home Assistant adapter for Dashboard Share."""

import asyncio
from contextlib import suppress
from datetime import timedelta
from functools import partial
from pathlib import Path

import hass_frontend
from aiohttp import ClientError, web
from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import HomeAssistantView
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import __version__
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.network import NoURLAvailableError, get_url
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import links
from .access import Denied, check, string
from .http_api import (
    BASE,
    HEADERS,
    PANEL_CSP,
    ShareEncoder,
    encode_response,
    picture,
    respond,
)
from .i18n import load_catalogs, public_catalogs, translate
from .service import Service

type ShareEntry = ConfigEntry[Service]

DOMAIN = "dashboard_share"
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PANEL = "dashboard-share"
PERIODS = ("5minute", "hour", "day", "week", "month", "year")
FILES = {
    "guest": "text/html",
    "icon.png": "image/png",
    "guest.js": "text/javascript",
    "admin.js": "text/javascript",
    "style.css": "text/css",
    "panel.html": "text/html",
    "panel.js": "text/javascript",
    "language.js": "text/javascript",
    "languages.json": "application/json",
}


def milliseconds(row):
    """Convert times of a statistics row like Core's own endpoint."""
    for key in ("start", "end", "last_reset"):
        if row.get(key) is not None:
            row[key] = int(row[key] * 1000)
    return row


class Lovelace:
    """Isolate version-dependent Core interfaces here."""

    def __init__(self, hass, catalogs, entry):
        self.entry = entry
        self.hass = hass
        self.catalogs = catalogs
        self.state = hass.states.get

    async def app_origins(self):
        config = self.hass.config
        if "hassio" not in config.components:
            return []
        from aiohasupervisor import SupervisorError
        from homeassistant.components.hassio import get_supervisor_client

        result = []
        errors = (SupervisorError, HomeAssistantError, ClientError, OSError, KeyError)
        try:
            async with asyncio.timeout(4):
                addons = get_supervisor_client(self.hass).addons
                for app in await addons.list():
                    if (
                        app.slug not in (links.CLOUDFLARED, links.NGINX)
                        or app.state != "started"
                    ):
                        continue
                    try:
                        info = await addons.addon_info(app.slug)
                        result.extend(
                            links.app_addresses(
                                app.slug, info, config.api, config.internal_url
                            )
                        )
                    except errors:
                        continue
        except errors:
            pass
        return result

    def automatic_origins(self):
        yield "local", self.hass.config.internal_url
        yield "local", links.local_address(self.hass.config.api)
        try:
            yield "local", get_url(self.hass, allow_external=False, allow_cloud=False)
        except NoURLAvailableError:
            pass
        if "cloud" in self.hass.config.components:
            from homeassistant.components import cloud

            try:
                if hasattr(cloud, "async_remote_ui_urls"):
                    for url in cloud.async_remote_ui_urls(self.hass):
                        yield "cloud", url
                else:
                    yield "cloud", cloud.async_remote_ui_url(self.hass)
            except cloud.CloudNotAvailable:
                pass
        if self.hass.config.external_url:
            yield "external", self.hass.config.external_url

    def custom_origins(self):
        return self.entry.options.get("guest_origins", [])

    def set_custom_origins(self, origins):
        self.hass.config_entries.async_update_entry(
            self.entry, options={**self.entry.options, "guest_origins": origins}
        )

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

        try:
            from homeassistant.helpers.recorder import get_instance
        except ModuleNotFoundError:
            from homeassistant.components.recorder import get_instance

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

    async def statistics(self, entities, request):
        """Read monthly and yearly values. The caller has approved every entity."""
        check("recorder" in self.hass.config.components, "entity_missing", 404)
        import voluptuous as vol
        from homeassistant.components.recorder import statistics
        from homeassistant.components.recorder.util import PERIOD_SCHEMA, resolve_period
        from homeassistant.components.recorder.websocket_api import UNIT_SCHEMA
        from homeassistant.helpers.recorder import get_instance

        kind = request.get("kind")
        if kind == "metadata":
            return await statistics.async_list_statistic_ids(self.hass, set(entities))
        types = request.get("types")
        known = ("change", "last_reset", "max", "mean", "min", "state", "sum")
        check(
            types is None or isinstance(types, list) and all(t in known for t in types)
        )
        run = get_instance(self.hass).async_add_executor_job
        try:
            units = UNIT_SCHEMA(request.get("units") or {})
            if kind == "period":
                keys = ("calendar", "fixed_period", "rolling_window")
                period = PERIOD_SCHEMA({k: request[k] for k in keys if k in request})
                check(len(entities) == 1 and period)
                query = partial(
                    statistics.statistic_during_period,
                    self.hass,
                    *resolve_period(period),
                    entities[0],
                    set(types or ()) - {"last_reset", "state", "sum"},
                    units=units,
                )
                return await run(query)
            check(kind == "series" and request.get("period") in PERIODS)
            start, end = (
                dt_util.parse_datetime(string(request.get(key) or ""))
                for key in ("start_time", "end_time")
            )
            check(start is not None)
            query = partial(
                statistics.statistics_during_period,
                self.hass,
                dt_util.as_utc(start),
                dt_util.as_utc(end) if end else None,
                period=request["period"],
                units=units,
                types=set(types or known),
            )

            def read():
                rows = {}
                for eid in entities:
                    # Entity by entity, so that years of hourly values never pile up.
                    if found := query(statistic_ids={eid}).get(eid):
                        rows[eid] = [milliseconds(row) for row in found[-4000:]]
                return rows

            return await run(read)
        except (vol.Invalid, HomeAssistantError, OverflowError, ValueError) as exc:
            raise Denied("invalid_input", 400) from exc

    def camera(self, eid):
        from homeassistant.components.camera.helper import get_camera_from_entity_id

        try:
            return get_camera_from_entity_id(self.hass, eid)
        except HomeAssistantError as exc:
            raise Denied("entity_missing", 404) from exc

    async def picture(self, eid, width=None, height=None):
        from homeassistant.components.camera import async_get_image

        try:
            return await async_get_image(self.hass, eid, width=width, height=height)
        except HomeAssistantError as exc:
            raise Denied("entity_missing", 404) from exc

    def camera_info(self, eid):
        found = self.camera(eid).camera_capabilities
        return {
            # HLS would hand out a Home Assistant link that outlives the session.
            "frontend_stream_types": [
                kind for kind in found.frontend_stream_types if kind == "web_rtc"
            ],
            "two_way_audio": getattr(found, "two_way_audio", False),
        }

    def camera_config(self, eid):
        config = self.camera(eid).async_get_webrtc_client_configuration()
        return config.to_frontend_dict()

    def camera_offer(self, eid, offer, session, send):
        """Start a live view. Return the function that ends it."""
        camera = self.camera(eid)

        def relay(message):
            data = message.as_dict()
            if data["type"] == "error":
                # The reason can name addresses or passwords. Keep it in Core.
                data = {"type": "error", "code": "webrtc_offer_failed"}
            send(data)

        async def negotiate():
            try:
                await camera.async_handle_async_webrtc_offer(offer, session, relay)
            except Exception as err:
                send({"type": "error", "code": "webrtc_offer_failed"})
                if not isinstance(err, HomeAssistantError):
                    raise

        task = self.hass.async_create_background_task(
            negotiate(), f"{DOMAIN} live view"
        )

        def end():
            task.cancel()
            # Core 2026.5 raises if the offer has not reached go2rtc yet. One failing
            # camera must not keep the other live views open.
            with suppress(Exception):
                camera.close_webrtc_session(session)

        return end

    async def camera_candidate(self, eid, session, candidate):
        from webrtc_models import RTCIceCandidateInit

        try:
            candidate = RTCIceCandidateInit.from_dict(candidate)
        except (AttributeError, LookupError, TypeError, ValueError) as exc:
            raise Denied("invalid_input", 400) from exc
        try:
            await self.camera(eid).async_on_webrtc_candidate(session, candidate)
        except HomeAssistantError as exc:
            raise Denied("entity_missing", 404) from exc

    async def forecast(self, eid, kind):
        try:
            async with asyncio.timeout(10):
                data = await self.hass.services.async_call(
                    "weather",
                    "get_forecasts",
                    {"entity_id": eid, "type": kind},
                    blocking=True,
                    return_response=True,
                )
        except Exception:
            # A failing or slow weather service must not end the guest session.
            return []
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
                or translate(
                    self.catalogs, self.hass.config.language, "ui", "overview"
                ),
                "storage": board.mode == "storage",
            }
            for key, board in self.sources().items()
        }

    async def load(self, key):
        board = self.sources().get(key)
        check(board, "board_missing", 404)
        try:
            return await board.async_load(False)
        except (HomeAssistantError, OSError) as exc:
            raise Denied("config_missing", 404) from exc

    async def save(self, key, original, updated):
        board = self.sources().get(key)
        check(
            board
            and board.mode == "storage"
            and await board.async_load(False) == original,
            "board_changed",
            409,
        )
        await board.async_save(updated)
        check(
            await board.async_load(False) == updated,
            "save_failed",
            500,
        )


def _entrypoint():
    return (
        "/frontend_latest/"
        + next((hass_frontend.where() / "frontend_latest").glob("app.*.js")).name
    )


class ShareView(HomeAssistantView):
    """Routes outlive individual config entries. Resolve the loaded one per request."""

    def __init__(self, hass: HomeAssistant, catalogs: dict):
        self.hass = hass
        self.catalogs = catalogs

    async def post(self, request):
        entries = self.hass.config_entries.async_loaded_entries(DOMAIN)
        service = entries[0].runtime_data if len(entries) == 1 else None
        return await respond(request, service, self.catalogs, admin=self.requires_auth)


class AdminView(ShareView):
    url = BASE + "/admin"
    name = "api:dashboard_share:admin"
    requires_auth = True


class GuestView(ShareView):
    url = BASE + "/session"
    name = "api:dashboard_share:session"
    requires_auth = False


class PictureView(HomeAssistantView):
    """Still pictures for approved cameras. The link carries its own signature."""

    url = BASE + "/camera/{entity_id}"
    name = "api:dashboard_share:camera"
    requires_auth = False

    def __init__(self, hass):
        self.hass = hass

    async def get(self, request, entity_id):
        entries = self.hass.config_entries.async_loaded_entries(DOMAIN)
        service = entries[0].runtime_data if len(entries) == 1 else None
        return await picture(request, service)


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
        if self.mime == "image/png":
            return web.Response(
                body=self.content, content_type=self.mime, headers=self.headers
            )
        return web.Response(
            text=self.content, content_type=self.mime, headers=self.headers
        )


async def async_setup(hass, config):
    """Routes are registered once. Both API endpoints fail closed on unload."""
    catalogs = await hass.async_add_executor_job(load_catalogs)
    hass.http.register_view(AdminView(hass, catalogs))
    hass.http.register_view(GuestView(hass, catalogs))
    hass.http.register_view(PictureView(hass))
    for name in FILES:
        if name == "icon.png":
            path = Path(__file__).parent / "brand" / name
            content = await hass.async_add_executor_job(path.read_bytes)
            hass.http.register_view(Asset(name, content))
            continue
        if name == "languages.json":
            hass.http.register_view(
                Asset(name, encode_response(public_catalogs(catalogs)))
            )
            continue
        path = (
            Path(__file__).parent / "www" / ("guest.html" if name == "guest" else name)
        )
        content = await hass.async_add_executor_job(path.read_text, "utf-8")
        hass.http.register_view(Asset(name, content))
    return True


def _store(hass, entry):
    return Store(
        hass,
        1,
        f"{DOMAIN}.{entry.entry_id}",
        private=True,
        atomic_writes=True,
        encoder=ShareEncoder,
    )


async def async_setup_entry(hass: HomeAssistant, entry: ShareEntry) -> bool:
    catalogs = await hass.async_add_executor_job(load_catalogs)
    store = _store(hass, entry)
    accounts = await store.async_load() or {}
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL,
        webcomponent_name="dashboard-share-admin",
        sidebar_title="Dashboard Share",
        sidebar_icon="mdi:account-key-outline",
        module_url=f"{BASE}/admin.js?v=11",
        require_admin=True,
    )
    entry.runtime_data = Service(
        Lovelace(hass, catalogs, entry),
        store,
        accounts,
        dt_util.now,
        hass.async_add_executor_job,
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ShareEntry) -> bool:
    service = entry.runtime_data
    service.running = False
    service.sessions.tokens.clear()
    service.live.prune(())
    async with service.lock:
        frontend.async_remove_panel(hass, PANEL)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ShareEntry) -> None:
    await _store(hass, entry).async_remove()
