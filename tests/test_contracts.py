"""Regression contracts for locale extension, permission boundaries and packaging."""

import ast
import json
import re
import unittest
from datetime import date
from types import MappingProxyType

from aiohttp.test_utils import TestClient, TestServer
from support import BASE, ROOT, app, fixture

from share.http_api import encode_response
from share.i18n import language, load_catalogs, translate


class LanguageTests(unittest.TestCase):
    def test_locale_resolution(self):
        catalogs = {"en": {}, "de": {}, "fr": {}, "fr-ca": {}}
        for tag, want in [
            (None, "en"),
            ("unknown", "en"),
            ("deceptive", "en"),
            ([], "en"),
            (" DE_at ", "de"),
            ("de-DE", "de"),
            ("fr-CA", "fr-ca"),
            ("fr-FR", "fr"),
        ]:
            with self.subTest(tag=tag):
                self.assertEqual(language(tag, catalogs), want)

    def test_partial_translation_falls_back_per_message(self):
        catalogs = {**load_catalogs(), "fr": {"ui": {"access": "Accès"}}}
        self.assertEqual(translate(catalogs, "fr", "ui", "access"), "Accès")
        self.assertEqual(translate(catalogs, "fr", "ui", "username"), "Username")
        self.assertEqual(
            translate(catalogs, "fr", "errors", "forbidden"), "Access denied."
        )

    def test_language_files_and_placeholders(self):
        catalogs = load_catalogs()
        self.assertIn("en", catalogs)
        for tag, data in catalogs.items():
            self.assertTrue(data["name"])
            for section in ("ui", "errors"):
                reference = catalogs["en"][section]
                strings = data.get(section, {})
                if tag in {"en", "de"}:
                    self.assertEqual(strings.keys(), reference.keys())
                for key, value in strings.items():
                    self.assertTrue(value.strip(), (tag, key))
                    self.assertNotRegex(value, r"[<>]")
                    self.assertEqual(
                        sorted(re.findall(r"\{\w+\}", value)),
                        sorted(re.findall(r"\{\w+\}", reference[key])),
                        (tag, key),
                    )
        for tag in ("en", "de"):
            flow = json.loads(
                (ROOT / "translations" / f"{tag}.json").read_text(encoding="utf-8")
            )
            self.assertTrue(flow["config"]["step"]["user"]["title"])
            self.assertIn(
                "Dashboard Share →", flow["config"]["step"]["user"]["description"]
            )
            self.assertIn(
                "[Dashboard Share](/dashboard-share)",
                flow["config"]["abort"]["already_configured"],
            )
            self.assertTrue(flow["config"]["abort"]["already_configured"])

    def test_all_message_keys_have_english_sources(self):
        english = load_catalogs()["en"]
        for file in (ROOT / "www").glob("*.js"):
            for key in re.findall(r'\bt\("(\w+)"', file.read_text(encoding="utf-8")):
                self.assertIn(key, english["ui"], file)
        for file in ROOT.glob("*.py"):
            tree = ast.parse(file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Name)
                    and node.func.id in ("Denied", "check")
                ):
                    args = node.args[1:] if node.func.id == "check" else node.args
                    if args and isinstance(args[0], ast.Constant):
                        self.assertIn(args[0].value, english["errors"], file)


class PackagingTests(unittest.TestCase):
    def test_integration_metadata_and_files(self):
        manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
        hacs = json.loads((ROOT.parents[1] / "hacs.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["domain"], ROOT.name)
        self.assertEqual(manifest["name"], hacs["name"])
        for version in (manifest["version"], hacs["homeassistant"]):
            self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        self.assertTrue(manifest["config_flow"])
        self.assertTrue((ROOT / "config_flow.py").is_file())
        self.assertTrue(
            {"frontend", "http", "lovelace", "panel_custom"}
            <= set(manifest["dependencies"])
        )
        for size in ("icon.png", "icon@2x.png"):
            self.assertTrue((ROOT / "brand" / size).read_bytes().startswith(b"\x89PNG"))

    def test_standalone_test_environment(self):
        root = ROOT.parents[1]
        for name in ("requirements-test.txt", ".github/workflows/test.yml"):
            self.assertNotRegex(
                (root / name).read_text(encoding="utf-8").lower(),
                r"home[-_]?assistant|hass_frontend|docker run",
            )


class JsonContracts(unittest.TestCase):
    def test_api_uses_standard_json_with_ha_types(self):
        data = {
            "date": date(2026, 12, 16),
            "attributes": MappingProxyType({"name": "Küche"}),
            "modes": frozenset(["off"]),
        }
        self.assertEqual(
            json.loads(encode_response(data)),
            {"date": "2026-12-16", "attributes": {"name": "Küche"}, "modes": ["off"]},
        )
        with self.assertRaises(ValueError):
            encode_response({"invalid": float("inf")})


class HttpContracts(unittest.IsolatedAsyncioTestCase):
    async def test_language_before_and_after_json_parsing(self):
        async with TestClient(TestServer(app(fixture()))) as c:
            for tag in (None, "zz", "en-GB", "de-DE", "de_DE"):
                data = {"op": "list"}
                if tag is not None:
                    data["lang"] = tag
                response = await c.post(BASE + "/session", json=data)
                self.assertEqual(response.status, 403)
                body = await response.json()
                self.assertEqual(body["code"], "expired")
                self.assertEqual(
                    body["message"],
                    "Die Sitzung ist beendet. Bitte erneut anmelden."
                    if tag in ("de-DE", "de_DE")
                    else "Session ended. Please sign in again.",
                )
            for payload in ("{", r'{"op":"login","password":"\ud800"}', '{"x":NaN}'):
                response = await c.post(
                    BASE + "/session",
                    data=payload,
                    headers={"Content-Type": "application/json"},
                )
                self.assertEqual(response.status, 400)
                self.assertEqual((await response.json())["message"], "Invalid JSON.")

    async def test_cross_site_and_oversize_requests_are_denied(self):
        async with TestClient(TestServer(app(fixture(), admin=True))) as c:
            for route in ("/session", "/admin"):
                response = await c.post(
                    BASE + route,
                    json={"op": "list"},
                    headers={"Sec-Fetch-Site": "cross-site"},
                )
                self.assertEqual(response.status, 403)
            response = await c.post(BASE + "/session", json={"text": "x" * 65536})
            self.assertEqual(response.status, 413)

    async def test_no_session_or_secret_in_public_assets(self):
        async with TestClient(TestServer(app(fixture()))) as c:
            for path in ("guest", "panel.html", "languages.json"):
                response = await c.get(BASE + "/" + path)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                self.assertNotIn(
                    "unsafe-eval", response.headers["Content-Security-Policy"]
                )
                self.assertNotIn("Set-Cookie", response.headers)
                self.assertNotIn("never-export", await response.text())
