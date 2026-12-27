"""Session management using synthetic accounts and a loopback HTTP boundary."""

import asyncio
import json
import unittest
from datetime import timedelta
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer
from support import BASE, NOW, PASSWORD, account, app, fixture

from share.access import Denied


class SessionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.service = fixture()
        await self.service.admin(account(permanent=True))
        self.revoke = {
            "op": "revoke",
            "username": "gast",
            "version": self.service.accounts["gast"]["version"],
        }

    async def login(self, username="gast"):
        result = await self.service.login(
            {"username": username, "password": PASSWORD}, "client"
        )
        return result["token"]

    async def test_revoke_only_named_account_and_allow_fresh_login(self):
        await self.service.admin(account(username="second"))
        first, other, another = (
            await self.login(),
            await self.login("second"),
            await self.login(),
        )
        listed = await self.service.admin({"op": "list"})
        self.assertEqual([u["sessions"] for u in listed["users"]], [2, 1])
        for secret in (first, other, another, "password", "salt", "digest"):
            self.assertFalse(secret in json.dumps(listed))
        before = self.service.accounts["gast"].copy()
        await self.service.admin(self.revoke)
        after = self.service.accounts["gast"]
        self.assertNotEqual(before.pop("version"), after["version"])
        self.assertEqual(before, {k: v for k, v in after.items() if k != "version"})
        for token in (first, another):
            with self.assertRaises(Denied):
                self.service.authorized(token)
        self.service.authorized(other)
        self.service.authorized(await self.login())
        self.assertNotIn("sessions", after)

    async def test_stale_or_missing_version_cannot_revoke(self):
        token = await self.login()
        for version in (None, "", "stale"):
            with self.assertRaises(Denied) as err:
                await self.service.admin({**self.revoke, "version": version})
            self.assertEqual(err.exception.status, 409)
            self.service.authorized(token)

    async def test_logout_cannot_enable_disabled_account(self):
        await self.service.admin({**self.revoke, "op": "disable"})
        self.revoke["version"] = self.service.accounts["gast"]["version"]
        await self.service.admin(self.revoke)
        self.assertFalse(self.service.accounts["gast"]["active"])
        with self.assertRaises(Denied):
            await self.login()

    async def test_inflight_login_cannot_outlive_revocation(self):
        started = asyncio.Event()
        resume = asyncio.Event()
        real_hash = self.service.hash

        async def hold(*args):
            digest = await real_hash(*args)
            started.set()
            await resume.wait()
            return digest

        with patch.object(self.service, "hash", hold):
            pending = asyncio.create_task(self.login())
            await asyncio.wait_for(started.wait(), 5)
            await self.service.admin(self.revoke)
            resume.set()
            with self.assertRaises(Denied):
                await pending
        self.assertFalse(self.service.sessions.tokens)

    async def test_counts_exclude_expired_or_out_of_schedule_sessions(self):
        await self.service.admin(account(username="short", minutes=1))
        await self.login()
        await self.login("short")
        with patch("share.access.time.monotonic", return_value=float("inf")):
            listed = await self.service.admin({"op": "list"})
        self.assertEqual([u["sessions"] for u in listed["users"]], [1, 0])
        await self.service.admin(
            account(username="limited", permanent=True, start="14:00", end="14:01")
        )
        await self.login("limited")
        self.service.now = lambda: NOW + timedelta(minutes=1)
        listed = await self.service.admin({"op": "list"})
        self.assertEqual([u["sessions"] for u in listed["users"]], [1, 0, 0])

    async def test_guest_token_never_grants_admin_rights(self):
        token = await self.login()
        headers = {"X-Guest-Session": token}
        async with TestClient(TestServer(app(self.service))) as client:
            # Even with a valid board, revoke is not a guest operation.
            response = await client.post(
                BASE + "/session",
                json={**self.revoke, "board": "house"},
                headers=headers,
            )
            self.assertEqual(response.status, 400)
            self.assertEqual((await response.json())["code"], "invalid_input")
            response = await client.post(
                BASE + "/admin", json=self.revoke, headers=headers
            )
            self.assertEqual(response.status, 403)
            self.assertEqual((await response.json())["code"], "admin_required")
            self.service.authorized(token)
            response = await client.post(
                BASE + "/session", json={"op": "list"}, headers=headers
            )
            self.assertEqual(await response.json(), {"boards": {"house": "Wohnung"}})
        async with TestClient(TestServer(app(self.service, admin=True))) as client:
            for origin in ("cross-site", "same-site"):
                response = await client.post(
                    BASE + "/admin",
                    json=self.revoke,
                    headers={"Sec-Fetch-Site": origin},
                )
                self.assertEqual(response.status, 403)
                self.service.authorized(token)
            response = await client.post(BASE + "/admin", json=self.revoke)
            self.assertEqual(response.status, 200)
            response = await client.post(
                BASE + "/session", json={"op": "list"}, headers=headers
            )
            self.assertEqual(response.status, 403)
