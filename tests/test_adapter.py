"""Run the integration adapter against in-memory Core interfaces."""

import asyncio
import json
import sys
import unittest
from importlib import import_module
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock, patch

from support import BASE, NOW, PASSWORD, ROOT, TEMP, Source, account


def adapter(store):
    """Scope import-only substitutes to this test."""
    modules = {}

    def stub(name, **attributes):
        module = modules.setdefault(name, ModuleType(name))
        vars(module).update(attributes)
        parent, _, child = name.rpartition(".")
        if parent:
            setattr(stub(parent), child, module)
        return module

    stub("hass_frontend", where=Mock())
    stub(
        "homeassistant.components.frontend",
        async_remove_panel=Mock(),
        DATA_EXTRA_MODULE_URL="extra",
        DATA_THEMES="themes",
        DATA_DEFAULT_THEME="default",
        DATA_DEFAULT_DARK_THEME="dark",
    )
    stub("homeassistant.components.panel_custom", async_register_panel=AsyncMock())
    stub("homeassistant.components.http", HomeAssistantView=object)
    stub("homeassistant.components.lovelace.const", LOVELACE_DATA="lovelace")

    class Flow:
        def __init_subclass__(cls, domain):
            cls.domain = domain

    stub("homeassistant.config_entries", ConfigEntry=object, ConfigFlow=Flow)
    stub("homeassistant.const", __version__="test")
    stub("homeassistant.core", HomeAssistant=object)
    stub("homeassistant.exceptions", HomeAssistantError=RuntimeError)
    stub(
        "homeassistant.helpers.config_validation",
        config_entry_only_config_schema=Mock(),
    )
    stub(
        "homeassistant.helpers.network",
        NoURLAvailableError=RuntimeError,
        get_url=lambda *a, **kw: None,
    )
    stub("homeassistant.helpers.storage", Store=Mock(return_value=store))
    stub("homeassistant.util.dt", now=lambda: NOW)
    spec = spec_from_file_location("adapter_fixture", ROOT / "__init__.py")
    module = module_from_spec(spec)
    with patch.dict(sys.modules, modules | {spec.name: module}):
        spec.loader.exec_module(module)
        import_module(".config_flow", spec.name)
    return module


class AdapterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.store = NS(
            async_load=AsyncMock(return_value=None),
            async_save=AsyncMock(),
            async_remove=AsyncMock(),
        )
        self.api = adapter(self.store)
        self.views = {}
        self.entries = []
        self.entry = NS(entry_id="test", options={})
        self.board = NS(
            mode="storage",
            config={"id": "test", "title": "Test"},
            url_path="test-dashboard",
            async_load=AsyncMock(
                return_value={"views": [{"cards": [{"type": "tile", "entity": TEMP}]}]}
            ),
            async_save=AsyncMock(),
        )
        self.board.async_save.side_effect = lambda updated: setattr(
            self.board.async_load, "return_value", updated
        )
        self.hass = NS(
            http=NS(register_view=lambda view: self.views.update({view.url: view})),
            async_add_executor_job=asyncio.to_thread,
            config_entries=NS(async_loaded_entries=lambda domain: self.entries),
            states=Source().states,
            config=NS(
                components=set(),
                internal_url=None,
                external_url=None,
                api=None,
                time_zone="Europe/Berlin",
                units=NS(as_dict=dict),
                currency="EUR",
            ),
            data={
                "extra": NS(urls=[]),
                "themes": {},
                "default": "default",
                "lovelace": NS(
                    resources=NS(
                        loaded=False, async_load=AsyncMock(), async_items=list
                    ),
                    dashboards={"test-dashboard": self.board},
                ),
            },
        )
        self.assertTrue(await self.api.async_setup(self.hass, {}))
        self.assertTrue(await self.api.async_setup_entry(self.hass, self.entry))
        self.entries.append(self.entry)

    async def post(self, data, *, admin=None, token="", status=200):
        async def chunks(size):
            yield json.dumps(data).encode()

        request = Mock(
            headers={"X-Guest-Session": token},
            remote="localhost",
            content_type="application/json",
            content_length=None,
            content=NS(iter_chunked=chunks),
        )
        request.get.return_value = NS(is_admin=admin)
        view = self.views[BASE + ("/session" if admin is None else "/admin")]
        response = await view.post(request)
        self.assertEqual(response.status, status, response.text)
        self.assertNotIn("digest", response.text)
        return json.loads(response.text)

    async def test_refresh_yaml_only_on_explicit_load(self):
        source = self.entry.runtime_data.source
        key = next(iter(source.catalog()))
        await source.load(key, refresh=True)
        self.board.async_load.assert_awaited_with(False)
        self.board.mode = "yaml"
        key = next(iter(source.catalog()))
        await source.load(key)
        self.board.async_load.assert_awaited_with(False)
        await source.load(key, refresh=True)
        self.board.async_load.assert_awaited_with(True)

    async def test_config_flow(self):
        flow = self.api.config_flow.DashboardShareFlow()
        flow.async_set_unique_id = AsyncMock()
        flow._abort_if_unique_id_configured = Mock()
        flow.async_show_form = Mock(return_value="form")
        flow.async_create_entry = Mock(return_value="entry")
        self.assertEqual(await flow.async_step_user(), "form")
        flow.async_show_form.assert_called_once_with(step_id="user")
        self.assertEqual(await flow.async_step_user({}), "entry")
        flow.async_set_unique_id.assert_awaited_with("dashboard_share")
        flow._abort_if_unique_id_configured.assert_called()
        flow.async_create_entry.assert_called_once_with(
            title="Dashboard Share", data={}
        )

    async def test_routes_and_reload(self):
        for name, marker in [
            ("guest", b"Dashboard Share"),
            ("icon.png", b"\x89PNG"),
            ("languages.json", b"Guest access"),
        ]:
            response = await self.views[f"{BASE}/{name}"].get(None)
            self.assertIn(marker, response.body)
        self.assertTrue(self.views[BASE + "/admin"].requires_auth)
        await self.post({"op": "list"}, admin=False, status=403)
        key = "storage:test"
        await self.post(
            account(
                grants={
                    key: {
                        "entities": [TEMP],
                        "edit": "original",
                        "whole": True,
                        "native": True,
                        "history": True,
                        "details": True,
                    }
                }
            ),
            admin=True,
        )
        self.store.async_load.return_value = self.store.async_save.await_args.args[0]
        login = await self.post(
            {"op": "login", "username": "gast", "password": PASSWORD}
        )
        token = login["token"]
        read = await self.post({"op": "read", "board": key}, token=token)
        self.assertEqual(read["items"][0]["value"], "21.7")
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "frontend_latest").mkdir()
            (root / "frontend_latest" / "app.fixture.js").touch()
            self.api.hass_frontend.where.return_value = root
            opened = await self.post({"op": "open", "board": key}, token=token)
            self.assertEqual(opened["app"], "/frontend_latest/app.fixture.js")
            self.assertIn(TEMP, opened["states"])
        history = await self.post(
            {"op": "history", "board": key, "entities": [TEMP]}, token=token
        )
        self.assertEqual(history["states"], {})
        await self.post(
            {
                "op": "rename",
                "board": key,
                "revision": read["revision"],
                "index": 0,
                "name": "Zimmer",
                "label": "",
            },
            token=token,
        )
        self.assertEqual(
            self.board.async_load.return_value["views"][0]["cards"][0]["name"], "Zimmer"
        )
        service = self.entry.runtime_data
        self.assertTrue(await self.api.async_unload_entry(self.hass, self.entry))
        self.entries.clear()
        self.assertFalse(service.sessions.tokens)
        await self.post({"op": "list"}, status=503)
        self.assertTrue(await self.api.async_setup_entry(self.hass, self.entry))
        self.entries.append(self.entry)
        self.assertIn("gast", self.entry.runtime_data.accounts)
        await self.api.async_remove_entry(self.hass, self.entry)
        self.store.async_remove.assert_awaited_once()
