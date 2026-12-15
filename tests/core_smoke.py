"""Run in the official HA image with a disposable, offline test configuration."""

import asyncio
import secrets
import shutil
import sys
import tempfile
from pathlib import Path

from homeassistant import bootstrap, loader
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.dashboard import LovelaceStorage
from homeassistant.const import __version__
from homeassistant.core import HomeAssistant


async def run(folder):
    print("Home Assistant", __version__, flush=True)
    hass = HomeAssistant(folder)
    loader.async_setup(hass)
    hass.config.skip_pip = True
    assert await bootstrap.async_from_config_dict(
        {"frontend": {}, "lovelace": {}}, hass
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
                        "cards": [{"type": "tile", "entity": "sensor.test"}],
                    }
                ]
            }
        )
        hass.states.async_set("sensor.test", "21")
        service = hass.data["dashboard_share"]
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
                        "entities": ["sensor.test"],
                        "edit": "original",
                        "details": True,
                    }
                },
            }
        )
        login = await service.guest(
            {"op": "login", "username": "gast", "password": password}, "", "localhost"
        )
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
        assert "gast" in hass.data["dashboard_share"].accounts
        assert not hass.data["dashboard_share"].sessions.tokens
        await hass.config_entries.async_remove(entry.entry_id)
        assert "dashboard_share" not in hass.data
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
