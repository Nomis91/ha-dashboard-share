"""Local UI smoke test. Use synthetic data, loopback and an isolated browser context."""

import asyncio
import os

from aiohttp import web
from aiohttp.test_utils import TestServer
from playwright.async_api import async_playwright, expect
from support import BASE, PASSWORD, app, fixture


async def admin_page(request):
    return web.Response(
        content_type="text/html",
        text="""
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <dashboard-share-admin></dashboard-share-admin>
      <script type="module">
        import "/api/dashboard_share/admin.js";
        document.querySelector("dashboard-share-admin").hass = {
          async callApi(method,path,body) {
            const r = await fetch('/api/'+path,{method,headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
            const data = await r.json();
            if (!r.ok) throw new Error(data.message);
            return data;
          }
        };
      </script>
    """,
    )


async def main():
    service = fixture()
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
        await page.get_by_text("+ Gastkonto").click()
        await page.locator("[name=username]").fill("gast")
        await page.locator("[name=password]").fill(PASSWORD)
        await page.get_by_text("Wohnung", exact=True).click()
        await page.get_by_text("Alle / keine").click()
        await page.locator("select").select_option("guest")
        await page.get_by_text("Entitäten anklickbar", exact=False).click()
        await page.locator("[type=submit]").click()
        await expect(page.get_by_text("Sperren")).to_be_visible()
        guest = await browser.new_page(viewport={"width": 375, "height": 810})
        guest.set_default_timeout(6000)
        guest.on("pageerror", lambda e: errors.append(str(e)))
        await guest.goto(str(server.make_url(BASE + "/guest")))

        async def sign_in():
            await guest.locator("[name=username]").fill("gast")
            await guest.locator("[name=password]").fill(PASSWORD)
            await guest.get_by_text("Anmelden", exact=True).click()
            await expect(
                guest.get_by_text("Raumtemperatur", exact=True)
            ).to_be_visible()

        await sign_in()
        await guest.locator(".contents").first.click()
        await expect(guest.locator("dialog")).to_contain_text("sensor.room")
        await guest.get_by_text("Schließen").click()
        await guest.get_by_text("Bearbeiten").click()
        await guest.locator("#tiles input").first.fill("Lounge")
        await guest.get_by_text("↓").first.click()
        await guest.get_by_text("Speichern").click()
        await expect(guest.locator(".contents").last).to_contain_text("Lounge")
        assert await guest.evaluate(
            "document.documentElement.scrollWidth <= innerWidth"
        )
        await guest.get_by_text("Abmelden").click()
        await page.reload()
        await page.get_by_role("button", name="Bearbeiten").click()
        await page.locator("select").select_option("none")
        await page.get_by_text("Entitäten anklickbar", exact=False).click()
        await page.locator("[type=submit]").click()
        await expect(page.get_by_text("Sperren")).to_be_visible()
        await sign_in()
        await expect(guest.locator("button.contents, #tools button")).to_have_count(0)
        await page.get_by_text("Sperren").click()
        await expect(guest.locator("#login")).to_be_visible(timeout=14000)
        await expect(guest.locator("#tiles")).to_be_empty()
        assert not errors, errors
        await browser.close()
        print("Admin, mobile guest, details, layout, read-only and revocation passed.")


if __name__ == "__main__":
    asyncio.run(main())
