"""Run in the official HA image with a disposable, offline test configuration."""

import asyncio
import secrets
import shutil
import sys
import tempfile
from pathlib import Path

from aiohttp import ClientSession
from homeassistant import bootstrap, loader
from homeassistant.auth.const import GROUP_ID_ADMIN
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.dashboard import LovelaceStorage
from homeassistant.const import __version__
from homeassistant.core import HomeAssistant, SupportsResponse


async def check_routes(hass, password):
    base = "http://127.0.0.1:8123/api/dashboard_share"
    async with ClientSession() as client:
        async with client.get(base + "/languages.json") as response:
            assert response.status == 200, response.status
            assert (await response.json())["en"]["ui"]["access"] == "Guest access"
        async with client.get(base + "/icon.png") as response:
            assert response.status == 200 and response.content_type == "image/png"
            assert (await response.read()).startswith(b"\x89PNG\r\n\x1a\n")
        async with client.get(base + "/guest") as response:
            assert response.status == 200, response.status
            assert "Dashboard Share" in await response.text()
        for groups, expected in [([GROUP_ID_ADMIN], 200), ([], 403)]:
            user = await hass.auth.async_create_user(
                "Test " + str(expected), group_ids=groups
            )
            refresh = await hass.auth.async_create_refresh_token(
                user, client_id="https://example.com/"
            )
            token = hass.auth.async_create_access_token(refresh)
            async with client.post(
                base + "/admin",
                json={"op": "list"},
                headers={"Authorization": "Bearer " + token},
            ) as response:
                assert response.status == expected, response.status
                assert "digest" not in await response.text()
        async with client.post(
            base + "/session",
            json={"op": "login", "username": "gast", "password": password},
        ) as response:
            assert response.status == 200, response.status
            guest = (await response.json())["token"]
        async with client.post(
            base + "/session",
            json={"op": "read", "board": "storage:test"},
            headers={"X-Guest-Session": guest},
        ) as response:
            assert response.status == 200, response.status
            assert (await response.json())["items"][0]["value"] == "21"
        async with client.post(
            base + "/session",
            json={"op": "open", "board": "storage:test"},
            headers={"X-Guest-Session": guest},
        ) as response:
            assert response.status == 200, response.status
            config = await response.json()
            assert config["config"]["views"][0]["cards"][0]["type"] == "tile"
        async with client.get("http://127.0.0.1:8123" + config["app"]) as response:
            assert response.status == 200, response.status
        print("HTTP guest login, live state, admin and non-admin passed.")


async def run(folder):
    print("Home Assistant", __version__, flush=True)
    hass = HomeAssistant(folder)
    loader.async_setup(hass)
    hass.config.skip_pip = True
    assert await bootstrap.async_from_config_dict(
        {"frontend": {}, "lovelace": {}, "recorder": {"db_url": "sqlite:///:memory:"}},
        hass,
    )
    await hass.async_start()
    try:
        flow = hass.config_entries.flow
        step = await flow.async_init("dashboard_share", context={"source": "user"})
        assert step["type"] == "form", step
        result = await flow.async_configure(step["flow_id"], {})
        assert result["type"] == "create_entry", result
        entry = result["result"]
        assert entry.state.value == "loaded", entry
        board = LovelaceStorage(
            hass, {"id": "test", "url_path": "test-dashboard", "title": "Test"}
        )
        hass.data[LOVELACE_DATA].dashboards["test-dashboard"] = board
        await board.async_save(
            {
                "views": [
                    {
                        "title": "Test",
                        "cards": [
                            {"type": "tile", "entity": "sensor.test"},
                            {"type": "weather-forecast", "entity": "weather.test"},
                        ],
                    }
                ]
            }
        )
        hass.states.async_set("sensor.test", "21")
        hass.states.async_set("weather.test", "unavailable")
        service = entry.runtime_data
        password = secrets.token_urlsafe(16)
        await service.admin(
            {
                "op": "save",
                "username": "gast",
                "password": password,
                "active": True,
                "minutes": 10,
                "first": "",
                "last": "",
                "start": "",
                "end": "",
                "days": list(range(7)),
                "grants": {
                    "storage:test": {
                        "entities": ["sensor.test", "weather.test"],
                        "edit": "original",
                        "native": True,
                        "whole": True,
                        "history": True,
                        "details": True,
                    }
                },
            }
        )
        await service.admin(
            {"op": "add_origin", "origin": "https://tunnel.example.org"}
        )
        await check_routes(hass, password)
        login = await service.guest(
            {"op": "login", "username": "gast", "password": password}, "", "localhost"
        )
        native = await service.guest(
            {"op": "open", "board": "storage:test"}, login["token"], "localhost"
        )
        history = await service.guest(
            {"op": "history", "board": "storage:test", "entities": ["sensor.test"]},
            login["token"],
            "localhost",
        )
        assert "states" in history
        forecast = await service.guest(
            {
                "op": "forecast",
                "board": "storage:test",
                "entity": "weather.test",
                "kind": "daily",
            },
            login["token"],
            "localhost",
        )
        assert forecast["forecast"] == [], forecast

        async def broken(service_call):
            raise KeyError("no session")

        hass.services.async_register(
            "weather",
            "get_forecasts",
            broken,
            supports_response=SupportsResponse.ONLY,
        )
        assert await service.source.forecast("weather.test", "daily") == []
        assert native["app"].endswith(".js") and "sensor.test" in native["states"]
        data = await service.guest(
            {"op": "read", "board": "storage:test"}, login["token"], "localhost"
        )
        assert data["items"][0]["value"] == "21", data
        await service.guest(
            {
                "op": "rename",
                "board": "storage:test",
                "revision": data["revision"],
                "index": 0,
                "name": "Zimmer",
                "label": "",
            },
            login["token"],
            "localhost",
        )
        assert (await board.async_load(False))["views"][0]["cards"][0][
            "name"
        ] == "Zimmer"
        assert await hass.config_entries.async_reload(entry.entry_id)
        assert "gast" in entry.runtime_data.accounts
        saved = await entry.runtime_data.admin({"op": "list"})
        assert {"origin": "https://tunnel.example.org", "kind": "custom"} in saved[
            "origins"
        ]
        assert not entry.runtime_data.sessions.tokens
        await hass.config_entries.async_remove(entry.entry_id)
        assert not hass.config_entries.async_loaded_entries("dashboard_share")
        async with ClientSession() as client:
            async with client.post(
                "http://127.0.0.1:8123/api/dashboard_share/session", json={"op": "list"}
            ) as response:
                assert response.status == 503, response.status
        print("Setup, Lovelace read/write, reload and removal passed.")
    finally:
        await hass.async_stop()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(
            Path(__file__).resolve().parents[1] / "custom_components",
            Path(tmp) / "custom_components",
        )
        sys.path.insert(0, tmp)
        asyncio.run(run(tmp))
