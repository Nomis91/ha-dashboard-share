"""Pictures and live views stay inside the share and end with the guest session."""

import asyncio
import unittest
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

from aiohttp.test_utils import TestClient, TestServer
from support import BASE, NOW, PASSWORD, TEMP, account, app, fixture

from share.access import Denied
from share.live import ENDED
from share.native import clean_offer, outside, receive_only

DOOR = "camera.door"
YARD = "camera.yard"
PRIVATE = "camera.private"
CANDIDATE = "candidate:1 1 udp 2113937151 {} 50000 typ host generation 0"
OPS = {
    "camera_info": {},
    "camera_config": {},
    "camera_offer": {"offer": "v=0"},
    "camera_candidate": {"session": "unknown", "candidate": {"candidate": ""}},
}


class CameraTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.s = fixture()
        source = self.s.source
        for eid in (DOOR, YARD, PRIVATE):
            source.states[eid] = SimpleNamespace(
                entity_id=eid,
                state="streaming",
                last_updated=NOW,
                last_changed=NOW,
                attributes={
                    "friendly_name": eid,
                    "access_token": "home-assistant-key",
                    "entity_picture": f"/api/camera_proxy/{eid}?token=home-assistant-key",
                },
            )
        self.cards = source.config["views"][0]["sections"][0]["cards"]
        self.cards += [
            {"type": "picture-entity", "entity": eid} for eid in (DOOR, YARD, PRIVATE)
        ]
        self.guests = 0
        self.token = await self.sign_in(camera=True)

    async def sign_in(self, rules=(), **rights):
        self.guests += 1
        name = f"guest-{self.guests}"
        data = account(username=name, **dict(rules))
        data["grants"]["house"].update(entities=[TEMP, DOOR, YARD], **rights)
        await self.s.admin(data)
        return await self.log_in(name)

    async def log_in(self, name):
        data = {"op": "login", "username": name, "password": PASSWORD}
        return (await self.s.guest(data, "", name))["token"]

    async def call(self, op, token=None, **data):
        return await self.s.guest(
            {"op": op, "board": "house", **data}, token or self.token, "127.0.0.1"
        )

    async def start(self, eid=DOOR, token=None):
        data = await self.call("camera_offer", token, entity=eid, offer="v=0")
        return data["session"]

    async def events(self, *sessions, token=None, **data):
        data = await self.call("camera_events", token, sessions=[*sessions], **data)
        return data["events"]

    async def picture(self, eid=DOOR, token=None):
        states = (await self.call("update", token))["states"]
        return states[eid]["a"].get("entity_picture")

    async def test_cameras_are_optional_and_scoped(self):
        self.assertTrue((await self.call("open"))["camera"])
        self.assertEqual(
            (await self.call("camera_info", entity=DOOR))["frontend_stream_types"],
            ["web_rtc"],
        )
        for op, data in OPS.items():
            for eid in (PRIVATE, TEMP, "camera.unknown", None, [DOOR]):
                with self.subTest(op, eid=eid), self.assertRaises(Denied):
                    await self.call(op, entity=eid, **data)
            with self.subTest(op, board="other"), self.assertRaises(Denied):
                await self.call(op, entity=DOOR, **data, board="other")
        without = await self.sign_in()
        legacy = await self.sign_in(camera=True)
        del self.s.accounts[f"guest-{self.guests}"]["grants"]["house"]["camera"]
        for token in (without, legacy):
            self.assertFalse((await self.call("open", token))["camera"])
            self.assertIsNone(await self.picture(token=token))
            for op, data in (*OPS.items(), ("camera_events", {"sessions": []})):
                with self.subTest(op), self.assertRaises(Denied):
                    await self.call(op, token, entity=DOOR, **data)
        self.cards[:] = [card for card in self.cards if card.get("entity") != DOOR]
        with self.assertRaises(Denied):
            await self.start()

    async def test_no_live_view_without_webrtc(self):
        self.s.source.camera_info = lambda eid: {
            "frontend_stream_types": [],
            "two_way_audio": False,
        }
        self.assertFalse(
            (await self.call("camera_info", entity=DOOR))["frontend_stream_types"]
        )
        for op in ("camera_config", "camera_offer"):
            with self.assertRaises(Denied) as err:
                await self.call(op, entity=DOOR, **OPS[op])
            self.assertEqual(str(err.exception), "no_live_view")

    async def test_guests_never_see_home_assistant_keys(self):
        for op in ("open", "update"):
            data = str(await self.call(op))
            self.assertNotIn("home-assistant-key", data)
            self.assertNotIn("access_token", data)
            self.assertNotIn(self.token, data)
        self.assertNotIn(PRIVATE, (await self.call("update"))["states"])

    async def test_picture_links(self):
        link = await self.picture()
        yard = await self.picture(YARD)
        foreign = await self.picture(token=await self.sign_in(camera=True))
        async with TestClient(TestServer(app(self.s))) as c:

            async def status(url, **headers):
                async with c.get(url, headers=headers) as r:
                    self.assertEqual(r.headers["Cache-Control"], "no-store")
                    if r.status != 200:
                        self.assertEqual(await r.read(), b"")
                    return r.status

            async with c.get(link + "&width=640&height=360&t=1") as r:
                self.assertEqual((r.status, r.content_type), (200, "image/png"))
                self.assertTrue((await r.read()).startswith(b"\x89PNG"))
            self.assertEqual(self.s.source.size, {"width": 640, "height": 360})
            for size in ("0", "4000", "9999999", "-1", "1e3", "\u0661"):
                self.assertEqual(await status(f"{link}&width={size}"), 200)
                self.assertEqual(self.s.source.size, {})
            query = urlsplit(link).query
            view, until, sig = (part.split("=")[1] for part in query.split("&"))
            for url in (
                f"{BASE}/camera/{DOOR}",
                f"{BASE}/camera/{YARD}?{query}",
                f"{BASE}/camera/{PRIVATE}?{query}",
                f"{BASE}/camera/{DOOR}?view={view}&until={int(until) + 300}&sig={sig}",
                f"{BASE}/camera/{DOOR}?view={view}&until={until}&sig={sig[:-1]}ä",
                f"{BASE}/camera/{DOOR}?{urlsplit(yard).query}",
                f"{BASE}/camera/{DOOR}?view={view}&{urlsplit(foreign).query[38:]}",
            ):
                with self.subTest(url=url):
                    self.assertEqual(await status(url), 403)
            self.assertEqual(
                await status(link, **{"Sec-Fetch-Site": "cross-site"}), 403
            )
            await self.call("logout")
            self.assertEqual(await status(link), 403)
            self.assertEqual(await status(foreign), 200)
            self.s.accounts["guest-2"]["grants"]["house"]["camera"] = False
            self.assertEqual(await status(foreign), 403)
        async with TestClient(TestServer(app(None))) as c:
            async with c.get(foreign) as r:
                self.assertEqual(r.status, 503)

    async def test_pictures_of_one_account_are_bounded(self):
        running = []
        finish = asyncio.Event()

        async def slow(eid, **size):
            running.append(eid)
            await finish.wait()

        def load(link):
            parts = (part.split("=") for part in urlsplit(link).query.split("&"))
            return asyncio.create_task(self.s.picture(DOOR, dict(parts)))

        self.s.source.picture = slow
        again = await self.log_in("guest-1")
        other = await self.sign_in(camera=True)
        links = [await self.picture(token=t) for t in (self.token, again, other)]
        # A second sign-in shares the limit of its account. Other guests do not.
        loading = [load(link) for link in links[:2] for _ in range(6)]
        await asyncio.sleep(0.05)
        self.assertEqual(len(running), 8)
        loading.append(load(links[2]))
        await asyncio.sleep(0.05)
        self.assertEqual(len(running), 9)
        # Hanging up does not make room, since the camera is still being read.
        loading[0].cancel()
        await asyncio.sleep(0.05)
        self.assertEqual(len(running), 9)
        # Pictures that were still waiting end with their session.
        await self.call("logout", again)
        finish.set()
        results = await asyncio.gather(*loading, return_exceptions=True)
        self.assertEqual(len(running), 9)
        self.assertEqual([type(result) for result in results].count(Denied), 6)

    async def test_picture_links_change_and_expire(self):
        def opens(link):
            parts = urlsplit(link)
            query = dict(part.split("=") for part in parts.query.split("&"))
            return self.s.live.opens(DOOR, query)

        with patch("share.live.time.time", return_value=600):
            link = await self.picture()
            self.assertEqual(await self.picture(), link)
        with patch("share.live.time.time", return_value=900):
            self.assertNotEqual(await self.picture(), link)
            self.assertEqual(opens(link), (self.token, "house"))
        with (
            patch("share.live.time.time", return_value=1200),
            self.assertRaises(Denied),
        ):
            opens(link)

    async def test_live_view_belongs_to_one_guest(self):
        session = await self.start()
        other = await self.sign_in(camera=True)
        self.assertEqual(await self.events(session, token=other), {session: [ENDED]})
        for op in ("camera_close", "camera_candidate"):
            for data in ({}, {"session": None}, {"session": session}):
                with self.subTest(op, data=data), self.assertRaises(Denied):
                    await self.call(op, other, entity=DOOR, **data)
        with self.assertRaises(Denied):
            await self.call("camera_candidate", entity=YARD, session=session)
        for address in ("192.168.1.2", "8.8.8.8"):
            candidate = {"candidate": CANDIDATE.format(address), "sdpMid": "0"}
            await self.call(
                "camera_candidate", entity=DOOR, session=session, candidate=candidate
            )
        self.assertEqual(self.s.source.candidates, [(DOOR, session, candidate)])
        for invalid in (None, "", {}, {"candidate": None}, {"candidate": "1" * 1001}):
            with self.subTest(invalid=invalid), self.assertRaises(Denied):
                await self.call(
                    "camera_candidate", entity=DOOR, session=session, candidate=invalid
                )
        answer = {"type": "answer", "answer": "answer for " + DOOR}
        self.assertEqual(await self.events(session), {session: [answer]})
        await self.call("camera_close", session=session)
        self.assertFalse(self.s.source.running)
        self.assertEqual(await self.events(session), {session: [ENDED]})

    async def test_live_view_ends_with_the_guest_session(self):
        async def end_by_admin(name, **changes):
            saved = self.s.accounts[name]
            data = {"username": name, "version": saved["version"], **changes}
            await self.s.admin({"op": "disable", **data})

        async def leave(token, name):
            await self.call("logout", token)

        async def lock(token, name):
            await end_by_admin(name)

        async def delete(token, name):
            await end_by_admin(name, op="delete")

        async def expire(token, name):
            with (
                patch("share.access.time.monotonic", return_value=float("inf")),
                self.assertRaises(Denied),
            ):
                await self.call("update", token)

        async def out_of_hours(token, name):
            self.s.now = lambda: NOW + timedelta(minutes=1)
            with self.assertRaises(Denied):
                await self.call("update", token)

        async def unload(token, name):
            self.s.live.prune(())

        for finish in (leave, lock, delete, expire, out_of_hours, unload):
            with self.subTest(finish.__name__):
                self.s.now = lambda: NOW
                hours = {"start": "14:00", "end": "14:01"}
                token = await self.sign_in(hours, camera=True)
                session = await self.start(token=token)
                self.assertIn(session, self.s.source.running)
                await finish(token, f"guest-{self.guests}")
                self.assertNotIn(session, self.s.source.running)
                self.assertNotIn(session, self.s.live.streams)

    async def test_live_view_ends_when_the_camera_leaves_the_dashboard(self):
        door, yard = await self.start(), await self.start(YARD)
        self.cards[:] = [card for card in self.cards if card.get("entity") != DOOR]
        events = await self.events(door, yard)
        self.assertEqual(events[door], [ENDED])
        self.assertEqual(events[yard][0]["type"], "answer")
        self.assertEqual(self.s.source.running, {yard})

    async def test_live_view_ends_when_the_browser_is_gone(self):
        with (
            patch("share.live.IDLE_SECONDS", 0.4),
            patch("share.live.WAIT_SECONDS", 0.1),
        ):
            gone, shown = await self.start(), await self.start(YARD)
            for _ in range(5):
                await self.events(shown)
            self.assertEqual(self.s.source.running, {shown})
            await asyncio.sleep(0.6)
            self.assertFalse(self.s.source.running)
        self.assertEqual(await self.events(gone), {gone: [ENDED]})

    async def test_one_request_waits_for_all_live_views(self):
        with patch("share.live.WAIT_SECONDS", 0.6):
            first, closed = await self.start(), await self.start()
            await self.events(first, closed)
            clock = asyncio.get_running_loop().time
            # Late news for a page that was closed must not wake this one.
            self.s.live.streams[closed].events.append({"type": "candidate"})
            began = clock()
            self.assertEqual(await self.events(first), {})
            self.assertGreater(clock() - began, 0.5)
            began = clock()
            waiting = asyncio.create_task(self.events(first))
            await asyncio.sleep(0.05)
            second = await self.start(YARD)
            self.assertEqual(await waiting, {})
            self.assertLess(clock() - began, 0.4)
            self.assertEqual([*await self.events(first, second)], [second])
        for invalid in (None, "text", [1], [first] * 13):
            with self.subTest(invalid=invalid), self.assertRaises(Denied):
                await self.call("camera_events", sessions=invalid)

    async def test_number_of_live_views_is_limited(self):
        for _ in range(12):
            await self.start()
        with self.assertRaises(Denied) as err:
            await self.start()
        self.assertEqual(err.exception.status, 429)
        await self.start(token=await self.sign_in(camera=True))

    async def test_talking_requires_control(self):
        offer = "v=0\r\nm=audio 9 X 8\r\na=sendrecv\r\nm=video 9 X 96\r\na=recvonly\r\n"
        local = f"a={CANDIDATE.format('192.168.1.2')}\r\n"
        await self.call("camera_offer", entity=DOOR, offer=offer + local)
        self.assertEqual(self.s.source.offer, offer.replace("sendrecv", "recvonly"))
        self.assertFalse((await self.call("camera_info", entity=DOOR))["two_way_audio"])
        token = await self.sign_in(camera=True, control=True)
        await self.call("camera_offer", token, entity=DOOR, offer=offer + local)
        self.assertEqual(self.s.source.offer, offer)
        self.assertTrue(
            (await self.call("camera_info", token, entity=DOOR))["two_way_audio"]
        )


class OfferTests(unittest.TestCase):
    def test_addresses_inside_the_home_are_dropped(self):
        name = "0a1b2c3d-0000-4000-8000-0123456789ab.local"
        for address in ("8.8.8.8", "2a00:1450:4001:82a::200e", name):
            for line in (
                CANDIDATE.format(address),
                f"candidate:1 1 TCP 1 {address} 9 typ srflx raddr 0.0.0.0 rport 0",
            ):
                with self.subTest(line):
                    self.assertTrue(outside(line))
                    offer = f"m=video 9 X 96\r\na={line}\r\na=mid:0\r\n"
                    self.assertEqual(clean_offer(offer), offer)
        self.assertTrue(outside(""))
        for address in (
            *("127.0.0.1", "10.0.0.1", "172.16.0.1", "192.168.1.2", "169.254.1.1"),
            *("100.64.0.1", "0.0.0.0", "224.0.0.251", "239.255.255.250"),
            *("255.255.255.255", "::1", "fe80::1", "fd00::1", "ff02::fb"),
            *(
                "::ffff:192.168.1.2",
                "64:ff9b::c0a8:102",
                "printer.local",
                name + ".local",
                "localhost",
            ),
            *("192.168.1.2%8.8.8.8", "3232235778", "0300.0250.1.2", "example.org"),
        ):
            with self.subTest(address):
                line = CANDIDATE.format(address)
                self.assertFalse(outside(line))
                for end in ("\r\n", "\n", "\r", "\u2028"):
                    offer = f"m=video 9 X 96{end}a={line}{end}a=mid:0{end}"
                    self.assertEqual(
                        clean_offer(offer), "m=video 9 X 96\r\na=mid:0\r\n"
                    )
        public = CANDIDATE.format("8.8.8.8")
        for line in (
            public.removeprefix("candidate:"),
            public.replace(" ", "  ", 5),
            public.replace("8.8.8.8", "8.8.8.8\t192.168.1.2"),
            public.replace("8.8.8.8", "8.8.8.8\n192.168.1.2"),
            public + "\r\na=" + CANDIDATE.format("192.168.1.2"),
            "candidate",
            " ",
        ):
            with self.subTest(line):
                self.assertFalse(outside(line))

    def test_broken_codecs_are_dropped(self):
        kept = (
            "m=audio 9 X 8 111\r\na=rtpmap:8 PCMA/8000\r\na=rtpmap:111 opus/48000/2\r\n"
        )
        self.assertEqual(clean_offer(kept), kept)
        for line in ("8", "8 PCMA", "8 PCMA/", "8 PCMA/x", "8 PCMA/8000/2/1", ""):
            for name in ("a=rtpmap:", "a=rtpmap", "a=RTPMAP:"):
                with self.subTest(name + line):
                    self.assertEqual(clean_offer(kept + name + line + "\r\n"), kept)

    def test_receive_only(self):
        for given, want in (
            (["m=audio", "a=sendrecv"], ["m=audio", "a=recvonly"]),
            (["m=audio", "a=sendonly"], ["m=audio", "a=inactive"]),
            (["m=audio", "a=inactive"], ["m=audio", "a=inactive"]),
            (["m=audio", "a=mid:0"], ["m=audio", "a=mid:0", "a=recvonly"]),
            (["m=audio", "a=SendRecv "], ["m=audio", "a=recvonly"]),
            (["m=AUDIO", "a=sendrecv"], ["m=AUDIO", "a=recvonly"]),
            (
                ["m=audio", "a=recvonly", "a=sendrecv:x", "a=sendonly:x"],
                ["m=audio", "a=recvonly", "a=recvonly", "a=inactive"],
            ),
            (
                ["a=sendrecv", "m=video", "m=audio", "a=mid:1"],
                [
                    "a=sendrecv",
                    "m=video",
                    "a=recvonly",
                    "m=audio",
                    "a=mid:1",
                    "a=recvonly",
                ],
            ),
            (["m=application", "a=sendrecv"], ["m=application", "a=sendrecv"]),
        ):
            for newline in ("\r\n", "\n", "\r"):
                with self.subTest(given=given, newline=newline):
                    offer = newline.join([*given, ""])
                    self.assertEqual(receive_only(offer), "\r\n".join([*want, ""]))


if __name__ == "__main__":
    unittest.main()
