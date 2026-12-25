"""Run in the official HA image with a disposable, offline test configuration."""

import asyncio
import secrets
import shutil
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

from aiohttp import ClientSession
from homeassistant import bootstrap, loader
from homeassistant.auth.const import GROUP_ID_ADMIN
from homeassistant.components.camera import Camera, CameraEntityFeature
from homeassistant.components.camera.const import DATA_COMPONENT
from homeassistant.components.camera.webrtc import (
    WebRTCAnswer,
    WebRTCCandidate,
    WebRTCError,
)
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.dashboard import LovelaceStorage
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.const import __version__
from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.recorder import get_instance
from homeassistant.util import dt as dt_util
from webrtc_models import RTCIceCandidateInit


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


class TestCamera(Camera):
    """Answer an offer itself, like cameras with their own WebRTC support."""

    _attr_supported_features = CameraEntityFeature.STREAM

    def __init__(self, name):
        super().__init__()
        self.entity_id = "camera." + name
        self.log = []

    async def async_camera_image(self, width=None, height=None):
        return b"picture"

    async def async_handle_async_webrtc_offer(self, offer_sdp, session_id, send):
        self.log.append(("offer", session_id, offer_sdp))
        reason = "rtsp://user:secret@192.0.2.1 is offline"
        match offer_sdp.strip():
            case "known":
                raise HomeAssistantError(reason)
            case "unknown":
                raise ConnectionError(reason)
            case "message":
                return send(WebRTCError("offline", reason))
        send(WebRTCAnswer("answer"))
        send(WebRTCCandidate(RTCIceCandidateInit("candidate:1")))

    async def async_on_webrtc_candidate(self, session_id, candidate):
        self.log.append(("candidate", session_id, candidate.candidate))

    def close_webrtc_session(self, session_id):
        self.log.append(("closed", session_id))
        # Like the go2rtc integration of Core 2026.5 for a session it does not know.
        raise KeyError(session_id)


class StillCamera(Camera):
    """Offers pictures only."""

    entity_id = "camera.still"

    async def async_camera_image(self, width=None, height=None):
        return b"picture"


async def denied(request, status):
    try:
        await request
    except Exception as err:
        assert getattr(err, "status", None) == status, repr(err)
    else:
        raise AssertionError("Not denied")


async def check_cameras(camera, call):
    states = (await call("open"))["states"]
    async with ClientSession() as client:
        for eid in ("camera.test", "camera.still"):
            link = states[eid]["a"]["entity_picture"]
            for url, expected in ((link, 200), (link + "0", 403)):
                async with client.get("http://127.0.0.1:8123" + url) as response:
                    assert response.status == expected, response.status
                    body = await response.read()
                    assert body == (b"picture" if expected == 200 else b"")
    info = await call("camera_info", entity="camera.test")
    assert info["frontend_stream_types"] == ["web_rtc"], info
    info = await call("camera_info", entity="camera.still")
    assert info["frontend_stream_types"] == [], info
    config = await call("camera_config", entity="camera.test")
    assert "configuration" in config, config
    offer = "v=0\r\nm=audio 9 X 8\r\na=sendrecv\r\n"
    view = await call("camera_offer", entity="camera.test", offer=offer)
    session = view["session"]
    events = (await call("camera_events", sessions=[session]))["events"][session]
    assert [event["type"] for event in events] == ["answer", "candidate"], events
    candidate = "candidate:2 1 udp 1 8.8.8.8 9 typ host"
    await call(
        "camera_candidate",
        entity="camera.test",
        session=session,
        candidate={"candidate": candidate, "sdpMid": "0"},
    )
    for invalid in (None, [], "text", {}):
        await denied(
            call(
                "camera_candidate",
                entity="camera.test",
                session=session,
                candidate=invalid,
            ),
            400,
        )
    await call("camera_close", session=session)
    assert camera.log == [
        ("offer", session, offer.replace("sendrecv", "recvonly")),
        ("candidate", session, candidate),
        ("closed", session),
    ], camera.log
    for reason in ("known", "unknown", "message"):
        view = await call("camera_offer", entity="camera.test", offer=reason)
        session = view["session"]
        events = (await call("camera_events", sessions=[session]))["events"][session]
        assert events == [{"type": "error", "code": "webrtc_offer_failed"}], events
    await denied(call("camera_offer", entity="camera.still", offer="v=0"), 400)
    print("Camera pictures and live view setup passed.")


async def check_statistics(hass, call):
    """Read last month's consumption like the statistic and statistics-graph cards."""
    this_month = dt_util.start_of_local_day().replace(day=1)
    last_month = (this_month - timedelta(days=1)).replace(day=1)
    async_import_statistics(
        hass,
        {
            "source": "recorder",
            "statistic_id": "sensor.test",
            "name": None,
            "has_sum": True,
            "mean_type": StatisticMeanType.NONE,
            "unit_class": "energy",
            "unit_of_measurement": "kWh",
        },
        [
            {"start": start + timedelta(hours=hour), "state": total, "sum": total}
            for start, hour, total in (
                (last_month, -1, 100),
                (last_month, 5, 110),
                (last_month, 6, 142),
                (this_month, 0, 150),
            )
        ],
    )
    await get_instance(hass).async_block_till_done()

    async def read(**request):
        data = await call("statistics", entities=["sensor.test"], **request)
        return data["result"]

    month = {"calendar": {"period": "month", "offset": -1}, "types": ["change"]}
    assert await read(kind="period", **month) == {"change": 42}
    series = await read(
        kind="series",
        period="month",
        start_time=last_month.isoformat(),
        types=["change"],
        units={"energy": "Wh"},
    )
    rows = series["sensor.test"]
    assert [row["change"] for row in rows] == [42000, 8000], rows
    assert rows[0]["start"] == last_month.timestamp() * 1000, rows
    metadata = await read(kind="metadata")
    assert [row["statistic_id"] for row in metadata] == ["sensor.test"], metadata
    for invalid in (
        {},
        {"kind": "period"},
        {"kind": "period", "calendar": {"period": "decade"}},
        {**month, "kind": "period", "types": ["price"]},
        {**month, "kind": "period", "units": {"energy": "apples"}},
        {"kind": "series", "period": "month"},
        {"kind": "series", "period": "month", "start_time": "2026-02-31 10:00"},
        {"kind": "series", "period": "decade", "start_time": "2026-01-01"},
    ):
        try:
            await read(**invalid)
        except Exception as err:
            assert getattr(err, "status", None) == 400, (invalid, repr(err))
        else:
            raise AssertionError(invalid)
    print("Long-term statistics passed.")


async def run(folder):
    print("Home Assistant", __version__, flush=True)
    hass = HomeAssistant(folder)
    loader.async_setup(hass)
    hass.config.skip_pip = True
    assert await bootstrap.async_from_config_dict(
        {"frontend": {}, "lovelace": {}, "recorder": {}, "camera": {}}, hass
    )
    assert "recorder" in hass.config.components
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
                            {"type": "picture-entity", "entity": "camera.test"},
                            {"type": "picture-entity", "entity": "camera.still"},
                        ],
                    }
                ]
            }
        )
        hass.states.async_set("sensor.test", "21")
        hass.states.async_set("weather.test", "unavailable")
        camera = TestCamera("test")
        await hass.data[DATA_COMPONENT].async_add_entities([camera, StillCamera()])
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
                        "entities": [
                            "sensor.test",
                            "weather.test",
                            "camera.test",
                            "camera.still",
                        ],
                        "edit": "original",
                        "native": True,
                        "whole": True,
                        "history": True,
                        "statistics": True,
                        "camera": True,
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

        async def call(op, **request):
            return await service.guest(
                {"op": op, "board": "storage:test", **request},
                login["token"],
                "localhost",
            )

        await check_statistics(hass, call)
        await check_cameras(camera, call)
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
