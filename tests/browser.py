"""Local UI smoke test. Use synthetic data, loopback and an isolated browser context."""

import asyncio
import os
from types import SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import TestServer
from playwright.async_api import async_playwright, expect
from support import BASE, NOW, PASSWORD, app, fixture


async def admin_page(request):
    return web.Response(
        content_type="text/html",
        text="""
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <dashboard-share-admin></dashboard-share-admin>
      <script type="module">
        if (location.search) await import("/api/dashboard_share/admin.js");
        document.querySelector("dashboard-share-admin").hass = {
          language: location.search.slice(1) || "de-DE",
          async callApi(method,path,body) {
            const r = await fetch('/api/'+path,{method,headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
            const data = await r.json();
            if (!r.ok) throw new Error(data.message);
            return data;
          }
        };
        if (!location.search) await import("/api/dashboard_share/admin.js");
      </script>
    """,
    )


# A second browser page plays the camera. No picture leaves the test.
CAMERA = """async offer => {
  const canvas = new OffscreenCanvas(320, 180);
  const context = canvas.getContext("2d");
  const track = new MediaStreamTrackGenerator({kind: "video"});
  const writer = track.writable.getWriter();
  setInterval(() => {
    context.fillRect(0, 0, 320, Date.now() % 180);
    writer.write(new VideoFrame(canvas, {timestamp: performance.now() * 1000}));
  }, 50);
  const peer = window.camera = new RTCPeerConnection();
  await peer.setRemoteDescription({type: "offer", sdp: offer});
  for (const media of peer.getTransceivers()) {
    if (media.receiver.track.kind !== "video") continue;
    media.direction = "sendonly";
    await media.sender.replaceTrack(track);
  }
  const found = new Promise(done => peer.onicecandidate = done);
  await peer.setLocalDescription(await peer.createAnswer());
  await found;
  return peer.localDescription.sdp;
}"""


async def check_cameras(source, page, frame):
    """Open standard cards with a picture, a live view and a monthly value."""
    tasks = set()
    running = set()

    def camera_offer(eid, offer, session, send):
        async def answer():
            send({"type": "answer", "answer": await page.evaluate(CAMERA, offer)})

        running.add(session)
        task = asyncio.create_task(answer())
        tasks.add(task)
        task.add_done_callback(tasks.discard)
        return lambda: running.remove(session)

    source.camera_offer = camera_offer
    await frame.get_by_role("tab", name="Cameras").click()
    await expect(frame.locator("hui-statistic-card")).to_contain_text("153")
    await expect(frame.locator("hui-image img")).to_have_js_property(
        "naturalWidth", 256
    )
    video = frame.locator("ha-web-rtc-player video")
    await expect(video).to_have_js_property("videoWidth", 320, timeout=15000)
    assert len(running) == 1, running
    await frame.get_by_role("tab", name="Second").click()
    await expect(video).to_have_count(0)
    async with asyncio.timeout(5):
        while running:
            await asyncio.sleep(0.1)


async def check_save_position(page):
    save = page.locator("form [type=submit]")
    await expect(save).to_have_count(1)
    for width, height in ((375, 810), (1070, 920)):
        await page.set_viewport_size({"width": width, "height": height})
        for fraction in (0, 0.5, 1):
            await page.locator(".page").evaluate(
                "(el, fraction) => el.scrollTop = fraction * (el.scrollHeight - el.clientHeight)",
                fraction,
            )
            box = await save.bounding_box()
            assert box and 0 <= width - box["x"] - box["width"] <= 32, box
            assert 0 <= height - box["y"] - box["height"] <= 32, box
        last = await page.locator(".boards article").last.bounding_box()
        assert last and last["y"] + last["height"] <= box["y"], last
    await page.locator(".page").evaluate("el => el.scrollTop = 0")


async def main():
    service = fixture()
    view = service.source.config["views"][0]
    view["type"] = "sections"
    section = view["sections"][0]
    section["type"] = "grid"
    section["cards"][0].pop("tap_action")
    section["cards"][-1] = {"type": "custom:demo-test", "title": "Custom works"}
    service.source.config["views"][1] = {
        "title": "Second",
        "cards": [
            {
                "type": "markdown",
                "content": "Hello Lovelace {{ states('sensor.room') }}",
            }
        ],
    }
    service.source.config["views"].append(
        {
            "title": "Floor",
            "cards": [
                {
                    "type": "custom:fp2-floorplan-card-v2",
                    "floorplan": {
                        "elements": [{"type": "state-label", "entity": "sensor.room"}]
                    },
                }
            ],
        }
    )
    service.source.config["views"].append(
        {
            "title": "Cameras",
            "cards": [
                {"type": "picture-entity", "entity": "camera.door"},
                {
                    "type": "picture-entity",
                    "entity": "camera.door",
                    "camera_view": "live",
                },
                {
                    "type": "statistic",
                    "entity": "sensor.heating",
                    "stat_type": "change",
                    "period": {"calendar": {"period": "month"}},
                },
            ],
        }
    )
    for eid, name, features in (
        ("camera.door", "Haustür", 2),
        ("sensor.heating", "Heizung", 0),
    ):
        service.source.states[eid] = SimpleNamespace(
            entity_id=eid,
            state="on",
            last_updated=NOW,
            last_changed=NOW,
            attributes={"friendly_name": name, "supported_features": features},
        )
    test = app(service, admin=True)
    test.router.add_get("/", admin_page)
    async with TestServer(test, host="127.0.0.1") as server, async_playwright() as pw:
        browser = await pw.chromium.launch(
            channel=os.getenv("BROWSER_CHANNEL"),
            headless=True,
            # Both ends of the live view run in this browser.
            args=["--disable-features=WebRtcHideLocalIpsWithMdns"],
        )
        page = await browser.new_page(viewport={"width": 1070, "height": 920})
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.goto(str(server.make_url("/")))
        await expect(page.get_by_text("Deine erste Freigabe")).to_be_visible()
        await expect(page.locator(".guest-url a")).to_have_count(4)
        await expect(page.locator("header img")).to_have_js_property(
            "naturalWidth", 256
        )
        await page.set_viewport_size({"width": 375, "height": 810})
        await page.get_by_role("button", name="Neue Freigabe").click()
        assert await page.locator(".page").evaluate(
            "el => el.scrollWidth <= el.clientWidth && el.scrollTop === 0"
        )
        await page.set_viewport_size({"width": 1070, "height": 920})
        await expect(page.locator(".timezone")).to_contain_text("Europe/Berlin")
        await expect(page.locator("form h2 ha-icon")).to_have_count(3)
        await page.locator("[name=username]").fill("gast")
        await page.locator("[name=password]").fill(PASSWORD)
        await page.get_by_text("Wohnung", exact=True).click()
        whole = page.get_by_role("checkbox", name="Gesamtes Dashboard", exact=False)
        await expect(whole).not_to_be_checked()
        await expect(
            page.get_by_text("Wähle mindestens einen Tab aus.")
        ).to_be_visible()
        await page.get_by_text("Wohnbereich", exact=True).click()
        await expect(
            page.get_by_text("Nur diese Tabs werden freigegeben: Wohnbereich")
        ).to_be_visible()
        await whole.check()
        await expect(page.get_by_text("Ohne Auswahl", exact=False)).to_be_visible()
        fp2 = page.get_by_role("checkbox", name="FP2-Karten", exact=False)
        await expect(fp2).not_to_be_checked()
        await fp2.check()
        await expect(
            page.get_by_text("Wohnbereich / Floor", exact=False)
        ).to_be_visible()
        await fp2.uncheck()
        await expect(
            page.get_by_text("Wohnbereich / Floor", exact=False)
        ).to_have_count(0)
        await page.get_by_text("Alle auswählen").click()
        await expect(page.get_by_text("Ohne Auswahl", exact=False)).to_be_hidden()
        await expect(page.get_by_text("Auswahl aufheben")).to_be_visible()
        await page.get_by_text("Vollständige Lovelace-Konfiguration freigeben").click()
        await page.get_by_text("Schalten und Lichtsteuerung", exact=False).click()
        await page.get_by_text("Kameras mit Bild", exact=False).click()
        await page.get_by_text("Monats- und Jahreswerte", exact=False).click()
        await page.locator("select").select_option("original")
        await page.get_by_text("Entitäten anklickbar", exact=False).click()
        await check_save_position(page)
        await page.locator("[type=submit]").click()
        await expect(page.locator(".save-action")).to_have_count(0)
        await expect(page.get_by_text("Sperren")).to_be_visible()
        await expect(page.get_by_text("Monatswerte · Kameras")).to_be_visible()
        await expect(page.get_by_text("Link kopieren")).to_have_count(4)
        await expect(
            page.get_by_text("Freigabe gespeichert.", exact=False)
        ).to_be_visible()
        await page.set_viewport_size({"width": 375, "height": 810})
        await page.get_by_text("Eigene Remote-URL hinzufügen").click()
        await page.locator(".link-editor input").fill("https://tunnel.example.org/")
        service.source.apps = [("cloudflare", "https://auto.example.org")]
        await page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        await expect(page.get_by_text("Cloudflare Tunnel", exact=True)).to_be_visible()
        await expect(page.locator(".link-editor input")).to_have_value(
            "https://tunnel.example.org/"
        )
        service.source.apps = []
        await page.get_by_text("Adresse hinzufügen", exact=True).click()
        link = page.get_by_role(
            "link", name="https://tunnel.example.org/api/dashboard_share/guest"
        )
        await expect(link).to_be_visible()
        assert await page.locator(".page").evaluate(
            "el=>el.scrollWidth <= el.clientWidth"
        )
        await page.reload()
        await expect(link).to_be_visible()
        await page.context.grant_permissions(["clipboard-read", "clipboard-write"])
        await page.get_by_role(
            "button", name="Link kopieren · Eigene externe Adresse"
        ).click()
        assert (
            await page.evaluate("navigator.clipboard.readText()")
            == "https://tunnel.example.org/api/dashboard_share/guest"
        )
        page.once("dialog", lambda dialog: asyncio.create_task(dialog.accept()))
        await page.get_by_role("button", name="Entfernen", exact=True).click()
        await expect(link).to_have_count(0)
        await page.set_viewport_size({"width": 1070, "height": 920})
        guest = await browser.new_page(
            has_touch=True, viewport={"width": 375, "height": 810}
        )
        guest.set_default_timeout(6000)
        guest.on("pageerror", lambda e: errors.append(str(e)))

        for tag, want in (
            ("zz", "en"),
            ("deceptive", "en"),
            ("de-AT", "de"),
            ("EN_us", "en"),
        ):
            await guest.goto(str(server.make_url(BASE + "/guest?lang=" + tag)))
            await expect(guest.locator("#lang")).to_have_value(want)
            await expect(guest.locator("h1")).to_have_text(
                "Guest access" if want == "en" else "Gastzugang"
            )
        await expect(guest.locator("header img")).to_have_js_property(
            "naturalWidth", 256
        )
        await guest.locator("#lang").select_option("de")
        await expect(guest.locator("#login button")).to_have_text("Anmelden")

        rest = []
        guest.on(
            "request",
            lambda r: (
                rest.append(r.url)
                if "/api/" in r.url and BASE + "/" not in r.url
                else None
            ),
        )

        async def sign_in(locale):
            await guest.goto(str(server.make_url(BASE + "/guest?lang=" + locale)))
            await guest.locator("[name=username]").fill("gast")
            await guest.locator("[name=password]").fill(PASSWORD)
            await guest.get_by_text(
                "Anmelden" if locale == "de" else "Sign in", exact=True
            ).click()
            frame = guest.frame_locator("iframe")
            await expect(frame.locator("hui-tile-card")).to_be_visible(timeout=18000)
            for entry in ("sidebar-notifications", "sidebar-profile"):
                item = frame.locator(f"ha-sidebar #{entry}")
                await expect(item).to_have_count(1)
                await expect(item).to_have_css("display", "none")
            await expect(frame.locator("hui-entities-card")).to_be_visible()
            await expect(frame.get_by_text("Custom works")).to_be_visible()
            if locale == "de":
                await expect(
                    frame.get_by_role("tab", name="Wohnbereich")
                ).to_be_visible()
            else:
                await expect(frame.get_by_role("tab", name="Second")).to_have_count(0)
            await expect(
                frame.locator('demo-test[data-checked="true"]')
            ).to_be_visible()
            await expect(guest.locator("dialog")).to_be_hidden()
            await expect(guest.locator("#status")).to_be_empty()
            await frame.get_by_text("Custom works").click()
            await expect(guest.locator("dialog")).to_be_hidden()
            await expect(guest.locator("#status")).to_be_empty()
            assert await guest.frames[1].evaluate(
                """document.querySelector("home-assistant").hass
                .callApi("GET", "states").then(() => false, () => true)"""
            )
            assert not rest, rest
            # Like Core, name the start of saved states. Live ones have none.
            saved = await guest.frames[1].evaluate(
                """start_time => new Promise(done =>
                document.querySelector("home-assistant").hass.connection
                .subscribeMessage(done, {type: "history/stream", start_time,
                    entity_ids: ["sensor.room"]}))""",
                NOW.isoformat(),
            )
            assert saved.get("start_time") == NOW.timestamp(), saved
            clicked = await frame.locator("demo-test").get_attribute("data-clicked")
            assert clicked == ("true" if locale == "de" else None)
            return frame

        frame = await sign_in("de")
        service.source.states["sensor.room"].state = "23.5"
        await expect(frame.get_by_text("23,5", exact=False).first).to_be_visible(
            timeout=9000
        )
        await frame.get_by_role("switch").first.press("Space")
        await guest.wait_for_timeout(500)
        assert service.source.called[0] == "light", service.source.called
        await frame.locator("hui-tile-card").click()
        await expect(frame.get_by_role("dialog")).to_be_visible()
        await frame.get_by_role("button", name="Schließen").first.click()
        await frame.get_by_role("tab", name="Second").click()
        await expect(frame.get_by_text("Hello Lovelace 23.5")).to_be_visible()
        await check_cameras(service.source, page, frame)
        assert BASE + "/guest" in guest.url
        await guest.locator("#options").click()
        await expect(guest.get_by_text("Umbenennen")).to_be_visible()
        await guest.get_by_text("Abmelden").click()
        await page.goto(str(server.make_url("/?zz")))
        await page.get_by_role("button", name="Edit", exact=True).click()
        await page.get_by_role(
            "checkbox", name="Share entire dashboard", exact=False
        ).uncheck()
        await page.get_by_text("Wohnbereich", exact=True).click()
        await page.get_by_text("Share selected tab configurations", exact=False).click()
        await page.locator("select").select_option("none")
        await page.get_by_text("Clickable entities", exact=False).click()
        await page.get_by_text("Allow switching", exact=False).click()
        await page.get_by_text("Select all", exact=True).click()
        await check_save_position(page)
        await page.locator("[type=submit]").click()
        await expect(page.locator(".save-action")).to_have_count(0)
        await expect(page.get_by_text("Disable", exact=True)).to_be_visible()
        frame = await sign_in("zz")
        assert (
            await guest.frames[1].evaluate(
                "document.querySelector('home-assistant').hass.language"
            )
            == "en"
        )
        await frame.locator("hui-tile-card").click()
        await frame.locator("hui-tile-card").tap()
        await frame.locator("demo-test").hover()
        await expect(frame.locator("demo-test")).to_have_css("cursor", "default")
        await frame.locator("demo-test").tap()
        assert await frame.locator("demo-test").get_attribute("data-clicked") is None
        service.source.called = None
        await frame.get_by_role("switch").first.press("Space")
        await frame.locator("hui-entities-card span.switch").first.click()
        await expect(frame.get_by_role("switch").first).to_be_checked()
        await guest.wait_for_timeout(600)
        assert service.source.called is None
        await expect(guest.locator("dialog")).to_be_hidden()
        await guest.locator("#options").click()
        await expect(guest.locator("dialog")).to_be_visible()
        await guest.locator("#close").click()
        await expect(frame.get_by_role("dialog")).to_have_count(0)
        await page.get_by_text("Disable", exact=True).click()
        await expect(guest.locator("#login")).to_be_visible(timeout=14000)
        await expect(guest.locator("#mount")).to_be_empty()
        assert not errors, errors
        await browser.close()
        print(
            "DE/EN admin and guest, native Lovelace, custom resource, cameras, statistics, details, navigation, revocation passed."
        )


if __name__ == "__main__":
    asyncio.run(main())
