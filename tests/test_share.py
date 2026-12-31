import unittest
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer
from support import BASE, HIDDEN, LAMP, NOW, PASSWORD, TEMP, account, app, fixture

from share import links
from share.access import Denied, validate_rules, window


class TimeTests(unittest.TestCase):
    def test_overnight_and_date_bounds(self):
        a = account(
            days=[0], start="22:00", end="06:00", first="2026-12-14", last="2026-12-15"
        )
        monday = NOW.replace(hour=22)
        self.assertTrue(window(a, monday))
        self.assertFalse(window(a, monday - timedelta(minutes=1)))
        self.assertTrue(window(a, monday + timedelta(hours=7, minutes=59)))
        self.assertFalse(window(a, monday + timedelta(hours=8)))
        a["last"] = "2026-12-14"
        self.assertFalse(window(a, monday + timedelta(hours=3)))

    def test_invalid_rules(self):
        for changes in (
            {"days": []},
            {"days": [False]},
            {"minutes": 0},
            {"start": "12:00"},
            {"first": "2026-02-29"},
            {"first": "2027-01-01", "last": "2026-12-15"},
            {"start": "05:00", "end": "05:00"},
            {"active": "on"},
        ):
            with self.subTest(changes=changes), self.assertRaises(Denied):
                validate_rules(account(**changes))

    def test_daylight_saving(self):
        a = account(days=[6], start="02:00", end="03:00")
        sunday = NOW.replace(month=10, day=25, hour=2, minute=30)
        for fold in (0, 1):
            self.assertTrue(window(a, sunday.replace(fold=fold)))


class AccessTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.s = fixture()
        self.token = ""
        self.rev = None

    async def setup_guest(self, mode="none", details=False, **rules):
        data = account(**rules)
        data["grants"]["house"].update(edit=mode, details=details)
        await self.s.admin(data)
        self.token = (await self.call("login", username="gast", password=PASSWORD))[
            "token"
        ]
        self.rev = (await self.call("read"))["revision"]

    async def call(self, op, **args):
        return await self.s.guest(
            {"board": "house", "revision": self.rev, "op": op, **args},
            self.token,
            "127.0.0.1",
        )

    async def test_tab_scope_and_write_back(self):
        views = self.s.source.config["views"]
        views[0]["path"] = "living"
        private = {"title": "Office", "cards": [{"type": "tile", "entity": HIDDEN}]}
        views.insert(0, private)
        preview = await self.s.admin({"op": "preview", "board": "house"})
        self.assertEqual(preview["tabs"][1]["key"], "path:living")
        data = account()
        grant = data["grants"]["house"]
        grant.pop("whole")
        grant.update(tabs=["path:living"], history=True, control=True)
        grant["entities"].append(HIDDEN)
        with self.assertRaises(Denied):
            await self.s.admin(data)
        grant["entities"].remove(HIDDEN)
        await self.setup_guest(mode="original", grants=data["grants"])
        result = await self.call("open")
        self.assertEqual(result["config"]["views"], [views[1]])
        self.assertNotIn("Office", str(result))
        self.assertNotIn(HIDDEN, result["states"])
        with self.assertRaises(Denied):
            await self.call("history", entities=[HIDDEN])
        with self.assertRaises(Denied):
            await self.call("control", entity=HIDDEN)
        await self.call("rename", index=0, name="Room", label="")
        views = self.s.source.config["views"]
        self.assertEqual(views[0], private)
        self.assertEqual(len(views), 3)
        views.reverse()
        self.assertEqual(
            (await self.call("open"))["config"]["views"][0]["path"], "living"
        )
        views.append({"path": "living", "title": "Private duplicate"})
        with self.assertRaises(Denied):
            await self.call("open")
        views.pop()
        views.pop(1)
        with self.assertRaises(Denied):
            await self.call("update")

    async def test_invalid_tab_scope_and_legacy_editor(self):
        data = account()
        grant = data["grants"]["house"]
        grant.pop("whole")
        with self.assertRaises(Denied):
            await self.s.admin(data)
        key = "title:Wohnbereich"
        for tabs in ([], None, [None], [key, key], ["unknown"], [{}], key):
            grant["tabs"] = tabs
            with self.assertRaises(Denied):
                await self.s.admin(data)
        grant["tabs"] = [key]
        await self.s.admin(data)
        data["version"] = self.s.accounts["gast"]["version"]
        del grant["tabs"]
        with self.assertRaises(Denied):
            await self.s.admin(data)
        grant["whole"] = True
        await self.s.admin(data)
        self.assertNotIn("tabs", self.s.accounts["gast"]["grants"]["house"])

    async def test_dynamic_routes_only_for_ha(self):
        api = SimpleNamespace(local_ip="2001:db8::5", port=8123, use_ssl=False)
        self.assertEqual(links.local_address(api), "http://[2001:db8::5]:8123")
        info = SimpleNamespace(
            state="started",
            options={
                "external_hostname": "ha.example.org",
                "additional_hosts": [
                    {"hostname": "other.example.org", "service": "http://other:8123"},
                    {
                        "hostname": "second.example.org",
                        "service": "http://homeassistant:8123/",
                    },
                    {
                        "hostname": "home.example.org",
                        "service": "http://[2001:db8::5]:8123",
                    },
                    {
                        "hostname": "*.example.org",
                        "service": "http://homeassistant:8123",
                    },
                    None,
                ],
            },
        )

        def routes():
            return list(links.app_addresses(links.CLOUDFLARED, info, api, None))

        self.s.source.apps = routes()

        async def current():
            return [
                r["origin"]
                for r in (await self.s.admin({"op": "origins"}))["origins"]
                if r["kind"] == "cloudflare"
            ]

        self.assertEqual(
            await current(), ["https://ha.example.org", "https://second.example.org"]
        )
        with self.assertRaises(Denied):
            await self.s.admin({"op": "add_origin", "origin": "https://ha.example.org"})
        info.options["tunnel_token"] = "secret"
        self.s.source.apps = routes()
        self.assertEqual(await current(), [])
        info.options = {"domain": "proxy.example.org"}
        info.network = {"443/tcp": 8443}
        self.assertEqual(
            list(links.app_addresses(links.NGINX, info, api, None)),
            [("nginx", "https://proxy.example.org:8443")],
        )
        info.state = "stopped"
        self.assertEqual(routes(), [])
        api.use_ssl = True
        self.assertIsNone(links.local_address(api))

    async def test_guest_origins_are_admin_only(self):
        await self.setup_guest()
        original = self.s.source.automatic_origins()
        self.s.source.automatic_origins = lambda: (
            original
            + [
                ("external", "https://DEMO.ui.nabu.casa:443/"),
                ("external", "http://insecure.example.org"),
            ]
        )
        rows = (await self.s.admin({"op": "list"}))["origins"]
        self.assertEqual([x["kind"] for x in rows], ["local", "cloud", "external"])
        await self.s.admin(
            {"op": "add_origin", "origin": "https://TUNNEL.example.org:443/"}
        )
        address = "https://tunnel.example.org"
        self.assertEqual(self.s.source.custom_origins(), [address])
        with self.assertRaises(Denied):
            await self.s.admin({"op": "add_origin", "origin": address})
        for op in ("list", "open", "update"):
            result = await self.call(op)
            self.assertNotIn("origins", result)
            self.assertNotIn(address, str(result))
        with self.assertRaises(Denied):
            await self.call("remove_origin", origin=address)
        self.assertEqual(self.s.source.custom_origins(), [address])
        await self.s.admin({"op": "remove_origin", "origin": address})
        self.assertEqual(self.s.source.custom_origins(), [])
        self.assertIn("house", (await self.call("list"))["boards"])

    async def test_origin_validation(self):
        for value in (
            None,
            [],
            "",
            "http://external.example.org",
            "javascript:alert(1)",
            "https://user:password@example.org",
            "https://example.org/path",
            "https://example.org?token=secret",
            "https://example.org/#secret",
            "https://example.org:65536",
            "https://[::1",
            "https://bad host",
            "https://example.org\\@evil.example",
            "https://127.1",
        ):
            with self.subTest(value=value), self.assertRaises(Denied):
                await self.s.admin({"op": "add_origin", "origin": value})
        await self.s.admin({"op": "add_origin", "origin": "https://[::1]:9443"})
        self.assertEqual(self.s.source.custom_origins(), ["https://[::1]:9443"])

    async def test_password_and_read_only(self):
        await self.setup_guest()
        self.assertNotIn(PASSWORD, str(self.s.store.data))
        self.assertNotIn("digest", str(await self.s.admin({"op": "list"})))
        self.assertEqual((await self.call("list"))["boards"], {"house": "Wohnung"})
        data = str(await self.call("read"))
        for key in ["secret", "tap_action", "device_class", TEMP, "attributes"]:
            self.assertNotIn(key, data)
        for op, params in [
            ("detail", {"index": 0}),
            ("layout", {}),
            ("rename", {}),
            ("read", {"board": "other"}),
            ("login", {"username": "gast", "password": "wrong"}),
        ]:
            with self.assertRaises(Denied):
                await self.call(op, **params)
        await self.call("logout")
        with self.assertRaises(Denied):
            await self.call("read")

    async def test_detail_and_removed_entities(self):
        await self.setup_guest(details=True)
        detail = await self.call("detail", index=0)
        self.assertEqual(detail["entity"], TEMP)
        self.assertNotIn("secret", detail["attributes"])
        for index in [-1, False, 2]:
            with self.assertRaises(Denied):
                await self.call("detail", index=index)
        self.s.source.config["views"][0]["sections"][0]["cards"] = [{"entity": HIDDEN}]
        self.assertFalse((await self.call("read"))["items"])
        with self.assertRaises(Denied):
            await self.call("detail", index=0)

    async def test_fp2_requires_separate_approval(self):
        plan = {
            "type": "custom:fp2-floorplan-card-v2",
            "device": "private-device",
            "floorplan": {
                "type": "picture-elements",
                "image": "/private-plan.png",
                "elements": [
                    {"type": "state-label", "entity": TEMP},
                    {"type": "state-icon", "entity": HIDDEN},
                ],
            },
        }
        self.s.source.config["views"].append({"title": "Floor", "cards": [plan]})
        preview = await self.s.admin({"op": "preview", "board": "house"})
        self.assertTrue(preview["fp2"])
        items = {row["entity"]: row for row in preview["items"]}
        self.assertIn("title:Floor", items[TEMP]["tabs"])
        self.assertNotIn("title:Floor", items[TEMP]["ordinary_tabs"])
        self.assertFalse(items[HIDDEN]["ordinary"])
        data = account()
        grant = data["grants"]["house"]
        grant["entities"].append(HIDDEN)
        for value in (False, "true", 1):
            grant["fp2"] = value
            with self.assertRaises(Denied):
                await self.s.admin(data)
        await self.setup_guest()
        stored = self.s.accounts["gast"]["grants"]["house"]
        del stored["fp2"]
        result = await self.call("open")
        self.assertIn(TEMP, result["states"])
        self.assertNotIn("private-plan", str(result))
        self.assertNotIn("private-device", str(result))
        self.assertNotIn("custom:fp2", str(result))
        self.assertNotIn(HIDDEN, (await self.call("update"))["states"])
        self.assertEqual(len(plan["floorplan"]["elements"]), 2)
        stored["fp2"] = True
        result = await self.call("open")
        shared = result["config"]["views"][-1]["cards"][0]["floorplan"]
        self.assertEqual([x["entity"] for x in shared["elements"]], [TEMP])
        self.assertEqual(len(plan["floorplan"]["elements"]), 2)
        stored["tabs"] = ["title:Floor"]
        stored["fp2"] = False
        self.assertEqual((await self.call("open"))["states"], {})
        self.assertEqual((await self.call("read"))["items"], [])

    async def test_only_home_includes_nested_floorplan_sensors(self):
        plan = {
            "type": "custom:fp2-floorplan-card-v2",
            "floorplan": {
                "type": "picture-elements",
                "elements": [{"type": "state-label", "entity": TEMP}],
            },
        }
        self.s.source.config["views"] = [
            {"title": "Home", "cards": [plan]},
            {"title": "Temperature", "cards": [{"type": "tile", "entity": TEMP}]},
            {"title": "Power", "cards": [{"type": "tile", "entity": LAMP}]},
            {"title": "Presence", "cards": [{"type": "tile", "entity": HIDDEN}]},
        ]
        preview = await self.s.admin({"op": "preview", "board": "house"})
        item = next(i for i in preview["items"] if i["entity"] == TEMP)
        self.assertEqual(item["tabs"], ["title:Home", "title:Temperature"])
        data = account()
        grant = data["grants"]["house"]
        grant.update(tabs=["title:Home"], entities=[TEMP], fp2=True)
        with self.assertRaises(Denied):
            await self.s.admin(data)
        grant.pop("whole")
        await self.setup_guest(grants=data["grants"])
        for op in ("open", "update"):
            result = await self.call(op)
            self.assertEqual(set(result["states"]), {TEMP})
            self.assertNotIn(HIDDEN, str(result))
            self.assertNotIn(LAMP, str(result))
        self.assertEqual(
            (await self.call("open"))["config"]["views"],
            [{"title": "Home", "cards": [plan]}],
        )

    async def test_first_board_uses_existing_permissions(self):
        await self.setup_guest()
        original = await self.call("open")
        listed = await self.s.guest(
            {"op": "list", "open_first": True}, self.token, "localhost"
        )
        self.assertEqual(listed.pop("boards"), {"house": "Wohnung"})
        self.assertEqual(listed.pop("first_board"), "house")
        self.assertEqual(listed, original)
        with self.assertRaises(Denied):
            await self.s.guest(
                {"op": "list", "open_first": True}, "expired", "localhost"
            )
        self.assertEqual((await self.call("list"))["boards"], {"house": "Wohnung"})
        self.s.source.catalog = lambda: {}
        self.assertEqual(await self.call("list", open_first=True), {"boards": {}})

    async def test_compact_list_skips_discovery_and_card_payloads(self):
        await self.setup_guest()
        user = self.s.accounts["gast"]
        user["grants"]["house"]["cards"] = {"sample": "screenshot-data"}

        async def unexpected():
            self.fail("Supervisor discovery delayed the account list")

        self.s.source.app_origins = unexpected
        compact = await self.s.admin({"op": "list", "compact": True})
        self.assertEqual(compact["origins"], [])
        row = compact["users"][0]
        self.assertTrue(row["has_cards"])
        self.assertNotIn("screenshot-data", str(row))
        self.assertNotIn("password", row)
        args = {"op": "editor", "username": "gast", "version": row["version"]}
        editor = (await self.s.admin(args))["user"]
        self.assertEqual(editor["grants"], user["grants"])
        self.assertNotIn("password", editor)
        with self.assertRaises(Denied):
            await self.s.admin({**args, "version": "outdated"})
        with self.assertRaises(Denied):
            await self.call("editor", username="gast", version=row["version"])

    async def test_native_config_and_states(self):
        await self.setup_guest()
        data = await self.call("open")
        self.assertEqual(data["config"], self.s.source.config)
        self.assertEqual(set(data["states"]), {LAMP, TEMP})
        self.assertNotIn("never-export", str(data))
        with self.assertRaises(Denied):
            await self.call("control", domain="light", service="toggle", entity=LAMP)
        del self.s.accounts["gast"]["grants"]["house"]["native"]
        with self.assertRaises(Denied):
            await self.call("open")

    async def test_update_tracks_configuration_and_states(self):
        await self.setup_guest()
        original = await self.call("open")
        self.s.source.states[TEMP].state = "25.1"
        poll = await self.call("update")
        self.assertNotIn("config", poll)
        self.assertEqual(poll["config_id"], original["config_id"])
        self.assertEqual(poll["states"][TEMP]["s"], "25.1")
        self.s.source.config["views"][0]["title"] = "Changed"
        self.assertNotEqual(
            (await self.call("update"))["config_id"], original["config_id"]
        )

    async def test_snapshot_scope_and_revocation_on_change(self):
        cards = self.s.source.config["views"][0]["sections"][0]["cards"]
        original = {
            "type": "custom:unknown",
            "entity": "sensor.private",
            "private": "hidden-settings",
        }
        cards.append({"type": "vertical-stack", "cards": [original]})
        preview = await self.s.admin({"op": "preview", "board": "house"})
        key = preview["cards"][0]["id"]
        data = account()
        grant = data["grants"]["house"]
        grant["cards"] = {key: "/9j/2Q=="}
        await self.s.admin(data)
        self.token = (await self.call("login", username="gast", password=PASSWORD))[
            "token"
        ]
        opened = await self.call("open")
        self.assertNotIn("hidden-settings", str(opened))
        self.assertNotIn("sensor.private", str(opened))
        self.assertNotIn("custom:unknown", str(opened))
        self.assertEqual(opened["resources"], [])
        card = opened["config"]["views"][0]["sections"][0]["cards"][-1]["cards"][0]
        self.assertEqual(card["type"], "picture")
        self.assertEqual(card["tap_action"], {"action": "none"})
        self.assertIn("data:image/jpeg;base64,", card["image"])
        update = await self.call("update")
        self.assertNotIn("config", update)
        self.assertNotIn("/9j/2Q==", str(update))
        self.assertNotIn("hidden-settings", str(update))
        self.assertEqual(opened["modules"], [])
        self.assertEqual(opened["config_id"], update["config_id"])
        self.assertEqual(original["private"], "hidden-settings")
        original["private"] = "changed"
        changed = await self.call("open")
        self.assertNotIn("data:image/jpeg", str(changed))
        self.assertNotIn("custom:unknown", str(changed))
        self.assertIn("🔒", str(changed["config"]))

    async def test_snapshot_deny_unapproved_or_unsafe_inputs(self):
        self.s.source.config["views"].append(
            {
                "title": "Other",
                "cards": [{"type": "custom:unknown", "private": "hidden-settings"}],
            }
        )
        preview = await self.s.admin({"op": "preview", "board": "house"})
        key = preview["cards"][0]["id"]
        data = account()
        grant = data["grants"]["house"]
        for invalid in (
            "https://example.org/a.jpg",
            "data:image/svg+xml,test",
            False,
            {},
            "a" * 190000,
        ):
            grant["cards"] = {key: invalid}
            with self.assertRaises(Denied):
                await self.s.admin(data)
        grant.pop("whole")
        grant.update(tabs=["title:Wohnbereich"], cards={key: "live"})
        with self.assertRaises(Denied):
            await self.s.admin(data)
        await self.setup_guest()
        blocked = await self.call("open")
        self.assertNotIn("hidden-settings", str(blocked))
        self.assertNotIn("custom:unknown", str(blocked))
        self.assertEqual(blocked["resources"], [])
        self.assertIn("🔒", str(blocked["config"]))

    async def test_live_board_membership_and_resource_changes(self):
        await self.setup_guest()
        initial = await self.call("open")
        state = self.s.source.states.pop(TEMP)
        missing = await self.call("update")
        self.assertNotEqual(initial["config_id"], missing["config_id"])
        self.assertNotIn(TEMP, missing["states"])
        self.s.source.states[TEMP] = state
        self.assertEqual(initial["config_id"], (await self.call("update"))["config_id"])
        self.s.source.resources.append({"url": "/changed.js", "type": "module"})
        changed = await self.call("update")
        self.assertNotEqual(initial["config_id"], changed["config_id"])
        self.assertNotIn("resources", changed)
        self.assertEqual(changed["config_id"], (await self.call("open"))["config_id"])

    async def test_board_diagnostics_are_admin_only(self):
        await self.setup_guest()
        source = self.s.source
        source.history_available = lambda: False
        source.has_service = lambda domain, op: domain != "absent"
        source.states[TEMP].state = "unavailable"
        source.config["views"].append(
            {
                "title": "Other",
                "cards": [
                    {"type": "statistics-graph", "entity": "sensor.missing"},
                    {"type": "history-graph"},
                    {
                        "type": "button",
                        "tap_action": {
                            "action": "perform-action",
                            "perform_action": "absent.start",
                        },
                    },
                    {
                        "type": "button",
                        "hold_action": {
                            "action": "call-service",
                            "service": "script.run",
                        },
                    },
                    {
                        "type": "button",
                        "tap_action": {
                            "action": "call-service",
                            "service": "light.toggle",
                        },
                    },
                ],
            }
        )
        report = await self.s.admin({"op": "preview", "board": "house"})
        self.assertFalse(report["history_available"])
        self.assertEqual(
            {i["code"] for i in report["issues"]},
            {
                "state_unavailable",
                "missing_state",
                "missing_service",
                "blocked_service",
                "no_recorder",
                "guest_limit",
            },
        )
        self.assertFalse(any(i["name"] == "light.toggle" for i in report["issues"]))
        self.assertNotIn("issues", await self.call("open"))
        self.assertNotIn("issues", await self.call("update"))

    async def test_approved_attributes(self):
        state = self.s.source.states[TEMP]
        state.attributes.update(heat_index=21, access_token="hidden")
        data = account()
        grant = data["grants"]["house"]
        grant["attributes"] = {TEMP: ["access_token"]}
        with self.assertRaises(Denied):
            await self.s.admin(data)
        grant["attributes"] = {TEMP: ["heat_index"]}
        await self.s.admin(data)
        self.token = (await self.call("login", username="gast", password=PASSWORD))[
            "token"
        ]
        fields = (await self.call("open"))["states"][TEMP]["a"]
        self.assertEqual(fields["heat_index"], 21)
        self.assertNotIn("access_token", fields)
        state.attributes["heat_index"] = {"private": "new shape"}
        self.assertNotIn("heat_index", (await self.call("update"))["states"][TEMP]["a"])

    async def test_history_is_optional_and_scoped(self):
        await self.setup_guest()
        with self.assertRaises(Denied):
            await self.call("history", entities=[TEMP])
        self.s.accounts["gast"]["grants"]["house"]["history"] = True
        data = await self.call("history", entities=[TEMP])
        self.assertEqual(list(data["states"]), [TEMP])
        for invalid in [[], [HIDDEN], [TEMP, HIDDEN]]:
            with self.assertRaises(Denied):
                await self.call("history", entities=invalid)

    async def test_constrained_control(self):
        await self.setup_guest()
        self.s.accounts["gast"]["grants"]["house"]["control"] = True
        await self.call(
            "control",
            entity=LAMP,
            domain="light",
            service="turn_on",
            data={"brightness": 123},
        )
        self.assertEqual(
            self.s.source.called,
            ("light", "turn_on", {"entity_id": LAMP, "brightness": 123}),
        )
        for invalid in [{"entity_id": HIDDEN}, {"area_id": "all"}, {"brightness": 900}]:
            with self.assertRaises(Denied):
                await self.call(
                    "control",
                    entity=LAMP,
                    domain="light",
                    service="turn_on",
                    data=invalid,
                )
        with self.assertRaises(Denied):
            await self.call("control", entity=HIDDEN, domain="light", service="turn_on")

    async def test_original_limited_change(self):
        await self.setup_guest("original")
        for idx, name in [(1, "Test"), (0, "<img>")]:
            with self.assertRaises(Denied):
                await self.call("rename", index=idx, name=name, label="")
        await self.call("rename", index=0, name="Wintergarten", label="")
        card = self.s.source.config["views"][0]["sections"][0]["cards"][0]
        self.assertEqual(card["name"], "Wintergarten")
        self.assertEqual(card["entity"], TEMP)
        self.assertIn("tap_action", card)
        with self.assertRaises(Denied):
            await self.call("rename", index=0, name="Alt", label="")

    async def test_original_revision_tracks_external_changes(self):
        await self.setup_guest("original")
        self.s.source.config["views"][0]["title"] = "Another editor"
        with self.assertRaises(Denied) as err:
            await self.call("rename", index=0, name="Zimmer", label="")
        self.assertEqual(err.exception.status, 409)
        self.assertNotIn(
            "name", self.s.source.config["views"][0]["sections"][0]["cards"][0]
        )

    async def test_password_change_ends_old_sessions(self):
        await self.setup_guest()
        await self.s.admin(
            account(
                version=self.s.accounts["gast"]["version"],
                password="replacement-fixture-only",
            )
        )
        with self.assertRaises(Denied):
            await self.call("read")
        with self.assertRaises(Denied):
            await self.call("login", username="gast", password=PASSWORD)

    async def test_move_only_selected_neighbors(self):
        cards = self.s.source.config["views"][0]["sections"][0]["cards"]
        cards[1] = {"type": "tile", "entity": LAMP}
        await self.setup_guest("original")
        self.assertEqual((await self.call("read"))["items"][0]["down"], 1)
        with self.assertRaises(Denied):
            await self.call("move", index=0, other=2)
        cards.insert(1, {"type": "heading", "heading": "Header"})
        with self.assertRaises(Denied):
            await self.call("move", index=0, other=1)
        cards.pop(1)
        await self.call("move", index=0, other=1)
        self.assertEqual((await self.call("read"))["items"][0]["index"], 1)
        self.assertEqual(
            self.s.source.config["views"][0]["sections"][0]["cards"][0]["entity"], LAMP
        )

    async def test_disable_and_revoke(self):
        await self.setup_guest()
        a = self.s.accounts["gast"]
        await self.s.admin(
            {"op": "disable", "username": "gast", "version": a["version"]}
        )
        with self.assertRaises(Denied):
            await self.call("read")
        with self.assertRaises(Denied):
            await self.call("login", username="gast", password=PASSWORD)

    async def test_expiry(self):
        await self.setup_guest(minutes=1)
        with (
            patch("share.access.time.monotonic", return_value=float("inf")),
            self.assertRaises(Denied),
        ):
            await self.call("read")

    async def test_schedule_enforced_mid_session(self):
        await self.setup_guest(start="14:00", end="14:01")
        self.s.now = lambda: NOW + timedelta(minutes=1)
        with self.assertRaises(Denied):
            await self.call("read")

    async def test_permanent_session_still_respects_schedule(self):
        await self.setup_guest(permanent=True, minutes=1, start="14:00", end="14:02")
        with patch("share.access.time.monotonic", return_value=float("inf")):
            await self.call("read")
        self.s.now = lambda: NOW + timedelta(minutes=2)
        with self.assertRaises(Denied):
            await self.call("read")

    async def test_grant_validation(self):
        for entity in (HIDDEN, "unknown.invalid"):
            data = account()
            data["grants"]["house"]["entities"] = [entity]
            with self.assertRaises(Denied):
                await self.s.admin(data)

    async def test_throttle(self):
        for i in range(6):
            self.s.sessions.throttle("client")
        with self.assertRaises(Denied) as err:
            self.s.sessions.throttle("client")
        self.assertEqual(err.exception.status, 429)

    async def test_http(self):
        await self.setup_guest()
        async with TestClient(TestServer(app(self.s))) as c:
            r = await c.post(BASE + "/admin", json={"op": "list"})
            self.assertEqual(r.status, 403)
            r = await c.post(BASE + "/session", json={"op": "list"})
            self.assertEqual(r.status, 403)
            r = await c.post(
                BASE + "/session",
                json={"op": "read", "board": "house"},
                headers={"X-Guest-Session": self.token},
            )
            self.assertEqual(r.status, 200)
            self.assertEqual(r.headers["Cache-Control"], "no-store")
            self.assertTrue((await r.json())["items"])
            r = await c.post(BASE + "/session", data="not json")
            self.assertEqual(r.status, 415)
