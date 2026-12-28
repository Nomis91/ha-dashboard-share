"""Exercise the actual service and HTTP boundary with synthetic Home Assistant data."""

import asyncio
import base64
import sys
import types
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from aiohttp import web

DEMO_DATA = (
    "data:text/javascript;base64,"
    + base64.b64encode(
        b'customElements.define("demo-data", class extends HTMLElement {'
        b" setConfig(cfg){this.textContent=cfg.title} })"
    ).decode()
)
ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "dashboard_share"
pkg = types.ModuleType("share")
pkg.__path__ = [str(ROOT)]
sys.modules["share"] = pkg

from share.http_api import BASE, HEADERS, PANEL_CSP, respond  # noqa: E402
from share.i18n import load_catalogs, public_catalogs  # noqa: E402
from share.service import Service  # noqa: E402

NOW = datetime(2026, 12, 14, 14, 0, tzinfo=ZoneInfo("Europe/Berlin"))
TEMP = "sensor.room"
LAMP = "light.room"
HIDDEN = "sensor.secret"
PASSWORD = "fixture-only-password"


class Source:
    def __init__(self):
        self.config = {
            "views": [
                {
                    "title": "Wohnbereich",
                    "sections": [
                        {
                            "cards": [
                                {
                                    "type": "tile",
                                    "entity": TEMP,
                                    "tap_action": {"target": {"entity_id": HIDDEN}},
                                },
                                {"type": "entities", "entities": [LAMP]},
                                {
                                    "type": "tile",
                                    "visibility": [{"condition": "user"}],
                                    "entity": HIDDEN,
                                },
                            ]
                        }
                    ],
                },
                {"title": "Privat", "visible": False, "cards": [{"entity": HIDDEN}]},
            ]
        }
        self.resources = [
            {"url": "/demo.js", "type": "module"},
            {"url": DEMO_DATA, "type": "module"},
        ]
        self.states = {
            eid: SimpleNamespace(
                entity_id=eid,
                state=value,
                last_updated=NOW,
                last_changed=NOW,
                attributes={
                    "friendly_name": name,
                    "unit_of_measurement": unit,
                    "device_class": "temperature",
                    "secret": "never-export",
                },
            )
            for eid, value, name, unit in [
                (TEMP, "21.7", "Raumtemperatur", "°C"),
                (LAMP, "on", "Stehlampe", ""),
                (HIDDEN, "secret", "Vertraulich", ""),
            ]
        }

    async def app_origins(self):
        return getattr(self, "apps", [])

    def automatic_origins(self):
        return [
            ("local", "http://192.168.1.2:8123"),
            ("cloud", "https://demo.ui.nabu.casa"),
            ("external", "https://home.example.org"),
        ]

    def custom_origins(self):
        return getattr(self, "origins", [])

    def set_custom_origins(self, origins):
        self.origins = origins

    def history_available(self):
        return True

    def has_service(self, domain, action):
        return True

    async def assets(self):
        return {"resources": self.resources, "modules": []}

    async def native(self, key):
        return {
            "app": "/fixture.js",
            "version": "2026.12.2",
            "path": "test-house",
            "zone": "Europe/Berlin",
            "units": {"temperature": "°C", "length": "km", "mass": "kg"},
            "currency": "EUR",
            "themes": {"themes": {}, "default_theme": "default"},
        }

    async def history(self, entities):
        return {eid: [{"lu": NOW.timestamp(), "s": "20"}] for eid in entities}

    async def control(self, *args):
        self.called = args

    def state(self, eid):
        return self.states.get(eid)

    def catalog(self):
        return {
            "house": {"title": "Wohnung", "storage": True},
            "other": {"title": "Privat", "storage": False},
        }

    async def load(self, key, *, refresh=False):
        return self.config

    async def save(self, key, original, updated):
        assert self.config == original
        self.config = updated


class Store:
    async def async_save(self, accounts):
        self.data = accounts


def fixture():
    return Service(Source(), Store(), {}, lambda: NOW, asyncio.to_thread)


def account(**overrides):
    data = {
        "op": "save",
        "username": "gast",
        "password": PASSWORD,
        "days": list(range(7)),
        "start": "",
        "end": "",
        "first": "",
        "last": "",
        "active": True,
        "minutes": 15,
        "grants": {
            "house": {
                "native": True,
                "whole": True,
                "edit": "none",
                "details": False,
                "entities": [TEMP, LAMP],
            }
        },
    }
    return {**data, **overrides}


def app(service, admin=False):
    test = web.Application()
    catalogs = load_catalogs()

    async def request(r):
        is_admin = r.path.endswith("/admin")
        if is_admin:
            r["hass_user"] = SimpleNamespace(is_admin=admin)
        return await respond(r, service, catalogs, admin=is_admin)

    async def icon(_):
        return web.FileResponse(ROOT / "brand" / "icon.png", headers=HEADERS)

    test.router.add_get(BASE + "/icon.png", icon)
    test.router.add_post(BASE + "/admin", request)
    test.router.add_post(BASE + "/session", request)
    for name in [
        "admin.js",
        "guest",
        "guest.js",
        "style.css",
        "panel.html",
        "panel.js",
        "language.js",
    ]:
        file = ROOT / "www" / ("guest.html" if name == "guest" else name)

        async def asset(r, path=file):
            return web.FileResponse(
                path,
                headers=HEADERS
                if path.name != "panel.html"
                else {**HEADERS, "Content-Security-Policy": PANEL_CSP},
            )

        test.router.add_get(BASE + "/" + name, asset)

    async def languages(_):
        return web.json_response(public_catalogs(catalogs), headers=HEADERS)

    test.router.add_get(BASE + "/languages.json", languages)

    async def frontend(_):
        return web.FileResponse(
            Path(__file__).with_name("frontend.js"), headers=HEADERS
        )

    test.router.add_get("/fixture.js", frontend)

    async def demo(r):
        return web.Response(
            content_type="text/javascript",
            text="""customElements.define("demo-test",class extends HTMLElement {
            setConfig(cfg){this.textContent=cfg.title}
            async connectedCallback(){
              const {conn}=await window.hassConnection;
              const attempt=()=>conn.sendMessagePromise({type:"call_service",
                domain:"light",service:"turn_on",target:{entity_id:"light.unshared"}});
              this.onclick=()=>{this.dataset.clicked="true";return attempt()};
              await attempt();
              this.dataset.checked="true";
            }
        })""",
        )

    test.router.add_get("/demo.js", demo)
    return test
