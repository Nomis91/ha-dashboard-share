"""Local UI smoke test. Use synthetic data, loopback and an isolated browser context."""

import asyncio
import os

from aiohttp import web
from aiohttp.test_utils import TestServer
from playwright.async_api import async_playwright, expect
from support import BASE, LAMP, PASSWORD, app, fixture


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


async def check_save_position(page):
    save = page.locator(".save-bar [type=submit]")
    await expect(save).to_have_count(1)
    await expect(page.locator(".save-bar button:visible")).to_have_count(3)
    for width, height in ((320, 640), (375, 810), (810, 375), (1070, 920)):
        await page.set_viewport_size({"width": width, "height": height})
        for fraction in (0, 0.5, 1):
            await page.locator(".page").evaluate(
                "(el, fraction) => el.scrollTop = fraction * (el.scrollHeight - el.clientHeight)",
                fraction,
            )
            box = await save.bounding_box()
            assert box and 0 <= width - box["x"] - box["width"] <= 32, box
            assert 0 <= height - box["y"] - box["height"] <= 32, box
            for action in await page.locator(".save-bar button:visible").all():
                await expect(action).to_be_in_viewport(ratio=1)
                bounds = await action.bounding_box()
                assert bounds["height"] >= 44 and bounds["width"] >= 44
            assert await page.locator(".save-bar").evaluate(
                "el => el.scrollWidth <= el.clientWidth"
            )
        assert await page.locator(".page").evaluate(
            "el=>el.scrollWidth <= el.clientWidth"
        )
        viewport = await page.locator(".page").bounding_box()
        footer = await page.locator(".save-bar").bounding_box()
        assert viewport["y"] + viewport["height"] <= footer["y"]
        last = await page.locator(".boards article").last.bounding_box()
        assert last and last["y"] + last["height"] <= box["y"], last
    panel = page.locator("dashboard-share-admin")
    await panel.evaluate(
        "el => el.style.cssText = 'height:360px;width:375px;margin-top:64px'"
    )
    await page.locator(".page").evaluate("el => el.scrollTop = el.scrollHeight")
    container = await panel.bounding_box()
    footer = await page.locator(".save-bar").bounding_box()
    assert footer["y"] + footer["height"] == container["y"] + container["height"]
    for action in await page.locator(".save-bar button:visible").all():
        await expect(action).to_be_in_viewport(ratio=1)
        await action.focus()
        await expect(action).to_be_focused()
    await panel.evaluate("el => el.removeAttribute('style')")
    await page.locator(".page").evaluate("el => el.scrollTop = 0")


async def check_untrusted_title(page, service):
    """Treat dashboard names as text, even when filtering and refreshing."""
    title = "<em>Private</em>" + "x" * 150
    catalog = service.source.catalog()
    catalog["house"]["title"] = title
    service.source.catalog = lambda: catalog
    await page.set_viewport_size({"width": 320, "height": 640})
    await page.get_by_role("searchbox").fill("PRIVATE")
    await page.get_by_role("button", name="Refresh", exact=True).click()
    await expect(page.locator(".grant-summary strong")).to_have_text(title)
    await expect(page.locator(".grant-summary em")).to_have_count(0)
    await expect(page.get_by_role("searchbox")).to_have_value("PRIVATE")
    assert await page.locator(".page").evaluate("el=>el.scrollWidth <= el.clientWidth")


async def check_schedule(page):
    await page.get_by_role("button", name="Wochenende").click()
    await expect(page.locator(".days input:checked")).to_have_count(2)
    await page.get_by_role("button", name="Mo bis Fr").click()
    await expect(page.locator(".days input:checked")).to_have_count(5)
    await page.locator("[name=permanent]").check()
    await expect(page.locator("[name=minutes]")).to_be_disabled()
    await page.locator("[name=permanent]").uncheck()
    await page.locator("[name=start]").fill("10:00")
    await page.locator(".save-action").click()
    await expect(page.locator("[name=end]")).to_be_focused()
    await expect(page.get_by_role("alert")).to_contain_text("Uhrzeiten")
    await page.locator("[name=start]").fill("")
    await page.locator("[name=first]").fill("2026-12-15")
    await page.locator("[name=last]").fill("2026-12-14")
    await page.locator(".save-action").click()
    await expect(page.locator("[name=last]")).to_be_focused()
    await expect(page.get_by_role("alert")).to_contain_text("Enddatum")
    await page.locator("[name=first]").fill("")
    await page.locator("[name=last]").fill("")
    for box in await page.locator(".days input").all():
        await box.uncheck()
    await page.locator(".save-action").click()
    await expect(page.get_by_role("alert")).to_contain_text("Wochentag")
    await page.get_by_role("button", name="Mo bis Fr").click()
    await expect(page.locator(".time-error")).to_be_empty()


async def check_live_selection(page):
    search = page.get_by_role("searchbox", name="Name, Tab")
    await search.fill("SENSOR.room")
    await search.press("Enter")
    await expect(page.locator(".entity:visible")).to_have_count(1)
    await page.get_by_text("Treffer auswählen").click()
    await expect(page.get_by_text("1 von 2 ausgewählt")).to_be_visible()
    await expect(page.locator(".summary")).to_have_text(
        "Dashboards · 1 / Entitäten · 1"
    )
    await search.fill("Stehlampe")
    await page.get_by_text("Treffer auswählen").click()
    await page.locator(".entity:visible summary").click()
    await page.get_by_role("checkbox", name="color_name").check()
    await page.get_by_text("Treffer abwählen").click()
    await expect(page.get_by_text("1 von 2 ausgewählt")).to_be_visible()
    await search.fill("unbekannt")
    await expect(page.get_by_text("Keine Treffer.", exact=False)).to_be_visible()
    await expect(page.get_by_text("Treffer auswählen")).to_be_hidden()
    await search.fill("")
    await expect(page.get_by_role("checkbox", name="Raumtemperatur")).to_be_checked()
    await expect(page.get_by_role("checkbox", name="Stehlampe")).not_to_be_checked()
    await page.get_by_text("Alle auswählen").click()
    await expect(page.get_by_text("Ohne Auswahl", exact=False)).to_be_hidden()
    await expect(page.get_by_text("Auswahl aufheben")).to_be_visible()


async def check_guest_links(page, service):
    await expect(page.locator(".guest-links")).to_be_visible()
    for link in await page.locator(".guest-url a").all():
        url = await link.get_attribute("href")
        assert "gast" not in url and PASSWORD not in url and "?" not in url
    await expect(page.get_by_text("Sperren")).to_be_hidden()
    await expect(page.get_by_text("Link kopieren")).to_have_count(4)
    await expect(page.get_by_text("Freigabe gespeichert.", exact=False)).to_be_visible()
    await page.set_viewport_size({"width": 375, "height": 810})
    assert service.accounts["gast"]["days"] == list(range(5))
    assert not service.accounts["gast"]["grants"]["house"]["attributes"]
    picker = page.get_by_label("Sprache der Gastanmeldung")
    await picker.select_option("en")
    await expect(page.locator(".guest-url a[href$='?lang=en']")).to_have_count(4)
    await picker.select_option("")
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
    assert await page.locator(".page").evaluate("el=>el.scrollWidth <= el.clientWidth")
    await page.reload()
    await page.get_by_role("button", name="Gastlinks", exact=True).click()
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


async def check_large_board(page):
    """Check page limits, complete search, scoped selection and attributes."""
    await page.evaluate("""() => {
      const host = document.querySelector("dashboard-share-admin");
      const api = host._hass.callApi;
      host._hass.callApi = async (method,path,data)=>{
        if (data.op!=="preview") return api(method,path,data);
        const items=Array.from({length:5000},(_,i)=>({
          name:"Demo "+i,view:"Test",entity:"sensor.demo_"+i,ordinary:true,
          tabs:["title:Test"],ordinary_tabs:["title:Test"],attributes:["demo_attr"]
        }));
        return {items,tabs:[{key:"title:Test",title:"Test"}],issues:[],cards:[],history_available:true};
      };
      host.form(null,false);
    }""")
    await page.locator(".board-heading input").first.check()
    await page.locator(".boards .tab-list").first.wait_for()
    await page.locator(".board-heading + div > .tick input").first.check()
    rows = page.locator(".entity")
    await expect(rows).to_have_count(24)
    await expect(page.locator(".pager")).to_contain_text("1–24 von 5000")
    await rows.first.locator("label").first.click()
    await rows.first.locator("summary").click()
    await page.get_by_role("checkbox", name="demo_attr").check()
    await page.locator(".pager button").last.click()
    await expect(rows.first).to_contain_text("sensor.demo_24")
    search = page.locator(".boards input[type=search]").first
    await search.fill("sensor.demo_4999")
    await expect(rows).to_have_count(1)
    await rows.first.locator("label").first.click()
    await search.fill("sensor.demo_4")
    await page.get_by_text("Treffer auswählen", exact=True).click()
    await expect(page.get_by_text("1112 von 5000 ausgewählt")).to_be_visible()
    await page.get_by_text("Treffer abwählen", exact=True).click()
    await search.fill("")
    await expect(rows.first.locator("label input").first).to_be_checked()
    await rows.first.locator("summary").click()
    await expect(page.get_by_role("checkbox", name="demo_attr")).to_be_checked()


async def main():
    service = fixture()
    service.source.states[LAMP].attributes["color_name"] = "blue"
    view = service.source.config["views"][0]
    view["type"] = "sections"
    section = view["sections"][0]
    section["type"] = "grid"
    section["cards"][0].pop("tap_action")
    section["cards"][-1] = {"type": "custom:demo-test", "title": "Custom works"}
    section["cards"].append(
        {"type": "custom:demo-data", "title": "Data resource works"}
    )
    section["cards"].append(
        {"type": "custom:missing-widget", "secret": "private value"}
    )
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
    test = app(service, admin=True)
    test.router.add_get("/", admin_page)
    async with TestServer(test, host="127.0.0.1") as server, async_playwright() as pw:
        browser = await pw.chromium.launch(
            channel=os.getenv("BROWSER_CHANNEL"), headless=True
        )
        page = await browser.new_page(viewport={"width": 1070, "height": 920})
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.goto(str(server.make_url("/")))
        await expect(page.get_by_text("Deine erste Freigabe")).to_be_visible()
        await expect(page.locator(".guest-links")).to_be_hidden()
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
        await expect(page.locator(".stages [aria-current=step]")).to_contain_text(
            "Gastkonto"
        )
        await expect(page.get_by_text("Schritt 1 von 3")).to_be_visible()
        await expect(page.locator(".save-bar button:visible")).to_have_text(
            ["Abbrechen", "Weiter"]
        )
        await expect(page.locator(".timezone")).to_be_hidden()
        await expect(page.get_by_role("button", name="Speichern")).to_have_count(0)
        await page.get_by_role("button", name="Weiter").click()
        await expect(page.locator("[name=username]")).to_be_focused()
        await page.locator("[name=username]").fill("vorlage")
        await page.get_by_role("button", name="Assistent überspringen").click()
        await expect(page.locator("[name=username]")).to_have_value("vorlage")
        reset = page.get_by_role("button", name="Zurücksetzen", exact=True)
        page.once("dialog", lambda d: asyncio.create_task(d.dismiss()))
        await reset.click()
        await expect(page.locator("[name=username]")).to_have_value("vorlage")
        page.once("dialog", lambda d: asyncio.create_task(d.accept()))
        await reset.click()
        await expect(page.locator("[name=username]")).to_have_value("")
        await page.locator("[name=username]").fill("vorlage")
        await expect(page.locator(".save-action")).to_have_text("Speichern")
        await page.locator(".save-action").click()
        await expect(page.locator("[name=password]")).to_be_focused()
        await expect(page.locator("form > section:visible")).to_have_count(3)
        await page.locator(".save-bar").get_by_role("button", name="Abbrechen").click()
        await expect(page.locator(".save-bar")).to_have_count(0)
        assert not service.accounts
        await page.get_by_role("button", name="Neue Freigabe").click()
        await expect(page.locator("form h2 ha-icon")).to_have_count(3)
        await expect(page.locator("[name=username]")).to_be_focused()
        await page.locator("[name=username]").fill("gast")
        await page.locator("[name=password]").fill(PASSWORD)
        await page.locator("[name=username]").fill("ungültig!")
        await page.locator("[name=password]").press("Enter")
        await expect(page.locator("[name=username]")).to_be_focused()
        await page.locator("[name=username]").fill("gast")
        await page.locator("[name=password]").press("Enter")
        await expect(page.get_by_text("Schritt 2 von 3")).to_be_visible()
        await expect(page.locator(".save-bar button:visible")).to_have_text(
            ["Abbrechen", "Zurück", "Weiter"]
        )
        await expect(page.locator(".timezone")).to_contain_text("Europe/Berlin")
        await check_schedule(page)
        await page.get_by_role("button", name="Zurück").click()
        await expect(page.locator("[name=username]")).to_have_value("gast")
        await page.get_by_role("button", name="Weiter").click()
        await expect(page.locator(".days input:checked")).to_have_count(5)
        await page.get_by_role("button", name="Weiter").click()
        await expect(page.locator(".stages [aria-current=step]")).to_contain_text(
            "Dashboards"
        )
        await expect(page.get_by_text("Schritt 3 von 3")).to_be_visible()
        await expect(page.locator(".boards")).to_be_visible()
        assert not service.accounts
        await page.get_by_text("Wohnung", exact=True).click()
        await expect(page.locator(".boards .diagnostics")).to_be_visible()
        view["sections"][0]["cards"].append(
            {"type": "tile", "entity": "sensor.missing"}
        )
        await page.get_by_role("button", name="Inhalt aktualisieren").click()
        await expect(
            page.get_by_text("Inhalt neu geladen.", exact=False)
        ).to_be_visible()
        await page.get_by_text("Wohnbereich", exact=True).click()
        await expect(page.locator(".diagnostics")).to_contain_text("sensor.missing")
        view["sections"][0]["cards"].pop()
        await page.get_by_role("button", name="Inhalt aktualisieren").click()
        await expect(page.locator(".boards .tab-list")).to_be_visible()
        await expect(page.locator(".diagnostics")).not_to_contain_text("sensor.missing")
        await page.get_by_text("Wohnbereich", exact=True).click()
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
        await check_live_selection(page)
        for tag in ("demo-test", "demo-data"):
            row = page.locator(".snapshot").filter(has_text="custom:" + tag)
            await row.locator("input[type=checkbox]").check()
        row = page.locator(".snapshot").filter(has_text="custom:missing-widget")
        image = await page.locator("header img").screenshot()
        await row.locator("input[type=file]").set_input_files(
            {"name": "demo.png", "mimeType": "image/png", "buffer": image}
        )
        await expect(row.locator("img")).to_be_visible()
        await row.get_by_role("button", name="Screenshot entfernen").click()
        await expect(row.locator("img")).to_be_hidden()
        await row.locator("input[type=file]").set_input_files(
            {"name": "demo.png", "mimeType": "image/png", "buffer": image}
        )
        await expect(row.locator("img")).to_be_visible()
        await row.get_by_role("button", name="Screenshot entfernen").click()
        await page.evaluate("""() => {
          navigator.mediaDevices.getDisplayMedia = async () => {
            const canvas = document.createElement("canvas");
            canvas.width = canvas.height = 100;
            const ctx = canvas.getContext("2d");
            ctx.fillStyle = "red";
            ctx.fillRect(0,0,100,100);
            ctx.fillStyle = "green";
            ctx.fillRect(10,10,60,60);
            const stream = canvas.captureStream(10);
            window.testTrack = stream.getVideoTracks()[0];
            return stream;
          };
        }""")
        await row.get_by_role("button", name="Screenshot aufnehmen").click()
        crop = page.locator(".crop canvas")
        await expect(crop).to_be_visible()
        assert await page.evaluate("window.testTrack.readyState") == "ended"
        accept = page.get_by_role("button", name="Ausschnitt übernehmen")
        await expect(accept).to_be_disabled()
        rect = await crop.bounding_box()
        await page.mouse.move(rect["x"] + 20, rect["y"] + 20)
        await page.mouse.down()
        await page.mouse.move(rect["x"] + 56, rect["y"] + 56)
        await page.mouse.up()
        await accept.click()
        await expect(row.locator("img")).to_have_js_property("naturalWidth", 36)
        await page.get_by_text("Vollständige Lovelace-Konfiguration freigeben").click()
        await page.get_by_role("button", name="Inhalt aktualisieren").click()
        approval = page.get_by_role(
            "checkbox", name="Vollständige Lovelace-Konfiguration"
        )
        await expect(approval).not_to_be_checked()
        await expect(page.locator(".entity > .tick input:checked")).to_have_count(2)
        await approval.check()
        await expect(page.locator(".permissions")).not_to_have_attribute("open", "")
        await page.locator(".permissions summary").press("Enter")
        await page.get_by_text("Schalten und Lichtsteuerung", exact=False).click()
        await page.locator("select").select_option("original")
        await page.get_by_text("Entitäten anklickbar", exact=False).click()
        await page.get_by_role("button", name="Zurück").click()
        await page.get_by_role("button", name="Weiter").click()
        await expect(page.locator(".entity input:checked")).to_have_count(2)
        assert not service.accounts
        await expect(page.locator(".review")).to_contain_text("Steuerung erlaubt")
        await expect(page.locator(".review")).to_contain_text("2 Entitäten")
        await check_save_position(page)
        await page.locator("[type=submit]").click()
        await expect(page.locator(".save-action")).to_have_count(0)
        await check_guest_links(page, service)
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
            await expect(
                frame.locator('img[src^="data:image/jpeg;base64,"]')
            ).to_have_js_property("naturalWidth", 36)
            await expect(frame.locator("missing-widget")).to_have_count(0)
            await expect(frame.get_by_text("Custom works")).to_be_visible()
            await expect(frame.get_by_text("Data resource works")).to_be_visible()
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
        assert BASE + "/guest" in guest.url
        await guest.locator("#options").click()
        await expect(guest.get_by_text("Umbenennen")).to_be_visible()
        await guest.get_by_text("Abmelden").click()
        await page.goto(str(server.make_url("/?zz")))
        query = page.get_by_role("searchbox")
        await query.fill("kein Treffer")
        await expect(page.locator(".account")).to_be_hidden()
        await query.fill("WoHnUnG")
        await expect(page.locator(".account")).to_be_visible()
        status = page.get_by_role("combobox", name="Filter accounts")
        await status.select_option("disabled")
        await expect(page.locator(".account")).to_be_hidden()
        await status.select_option("write")
        await page.get_by_role("button", name="Edit", exact=True).click()
        await expect(page.locator(".guide")).to_have_count(0)
        await expect(page.locator(".save-bar button:visible")).to_have_text(
            ["Cancel", "Reset", "Save"]
        )
        await page.locator("[name=minutes]").fill("30")
        page.once("dialog", lambda d: asyncio.create_task(d.accept()))
        await page.locator(".save-bar").get_by_role("button", name="Reset").click()
        await expect(page.locator("[name=minutes]")).to_have_value("60")
        await expect(page.locator("[name=username]")).to_have_value("gast")
        await page.get_by_role(
            "checkbox", name="Share entire dashboard", exact=False
        ).uncheck()
        await page.get_by_text("Wohnbereich", exact=True).click()
        await expect(page.locator(".snapshot img:visible")).to_have_count(1)
        await page.get_by_text("Share selected tab configurations", exact=False).click()
        await page.locator("select").select_option("none")
        await page.get_by_text("Clickable entities", exact=False).click()
        await page.get_by_text("Allow switching", exact=False).click()
        await expect(page.get_by_text("0 of 2 selected")).to_be_visible()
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
        await page.get_by_role("button", name="Refresh", exact=True).click()
        await expect(page.get_by_text("Sessions · 1")).to_be_visible()
        page.once("dialog", lambda dialog: asyncio.create_task(dialog.dismiss()))
        await page.get_by_role("button", name="End sessions").click()
        await expect(page.get_by_text("Sessions · 1")).to_be_visible()
        assert len(service.sessions.tokens) == 1
        page.once("dialog", lambda dialog: asyncio.create_task(dialog.accept()))
        await page.get_by_role("button", name="End sessions").click()
        await expect(page.get_by_text("Sessions · 0")).to_be_visible()
        await expect(guest.locator("#login")).to_be_visible(timeout=14000)
        await expect(guest.locator("#mount")).to_be_empty()
        await sign_in("en")
        await page.get_by_text("Disable", exact=True).click()
        await expect(guest.locator("#login")).to_be_visible(timeout=14000)
        await expect(guest.locator("#mount")).to_be_empty()
        await check_untrusted_title(page, service)
        await page.goto(str(server.make_url("/")))
        await expect(page.locator(".views")).to_be_visible()
        await check_large_board(page)
        assert not errors, errors
        await browser.close()
        print(
            "DE/EN admin and guest, simulated frontend, custom resource, details, navigation, revocation passed."
        )


if __name__ == "__main__":
    asyncio.run(main())
