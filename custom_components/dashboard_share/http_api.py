"""HTTP boundary shared with integration tests."""

import json

from aiohttp import web

from .access import Denied, check

EN = {
    "Dashboard ist nicht mehr verfügbar.": "Dashboard unavailable.",
    "Keine gespeicherte Dashboard-Konfiguration verfügbar.": "No saved dashboard configuration available.",
    "Dashboard wurde geändert.": "Dashboard changed.",
    "Änderung konnte nicht bestätigt werden.": "Could not verify the change.",
    "Eintrag wurde geändert. Bitte neu laden.": "Entry changed. Please reload.",
    "Benutzer existiert bereits oder wurde geändert. Bitte neu laden.": "Account already exists or was changed. Please reload.",
    "Bitte Dashboard auswählen.": "Select a dashboard.",
    "Kennwort mit mindestens 12 Zeichen wählen.": "Choose a password with at least 12 characters.",
    "Ansicht wurde geändert. Bitte neu laden.": "View changed. Please reload.",
    "Entität nicht verfügbar.": "Entity unavailable.",
    "Nur benachbarte freigegebene Karten lassen sich tauschen.": "Only adjacent approved cards can be moved.",
    "Je Dashboard 0–500 gültige Entitäten auswählen.": "Select up to 500 valid entities per dashboard.",
    "Keine direkt bearbeitbaren Karten im ausgewählten Storage-Dashboard.": "No editable cards selected on this storage dashboard.",
    "Bitte die Freigabe der vollständigen Dashboard-Konfiguration bestätigen.": "Confirm sharing the complete dashboard configuration.",
    "Einfachen Kartennamen wählen.": "Choose a simple card name.",
    "Karte wurde verändert. Bitte neu laden.": "Card changed. Please reload.",
    "Zugriff verweigert.": "Access denied.",
    "Ungültige Eingabe.": "Invalid input.",
    "Benutzername braucht 2–48 Zeichen (a–z, 0–9, Punkt, _ oder -).": "Username must contain 2–48 characters (a–z, 0–9, period, _ or -).",
    "Sitzung muss 1–1440 Minuten dauern.": "Session must last 1–1440 minutes.",
    "Bitte Wochentage auswählen.": "Select one or more weekdays.",
    "Ungültiges Datum.": "Invalid date.",
    "Der Zeitraum ist umgekehrt.": "The end date precedes the start date.",
    "Beide Uhrzeiten angeben oder beide leer lassen.": "Set two different times or leave both blank.",
    "Zu viele Versuche. Bitte in einer Minute erneut versuchen.": "Too many attempts. Try again in a minute.",
    "Anmeldung fehlgeschlagen oder außerhalb der Freigabezeit.": "Invalid credentials or outside permitted hours.",
    "Die Sitzung ist beendet. Bitte erneut anmelden.": "Session ended. Please sign in again.",
    "Administratorrechte erforderlich.": "Administrator access required.",
    "Integration ist deaktiviert.": "Integration disabled.",
    "Ungültige JSON-Daten.": "Invalid JSON.",
}

BASE = "/api/dashboard_share"
HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
}


async def respond(request, service, *, admin=False, dumps=json.dumps):
    lang = "de"
    try:
        if admin:
            user = request.get("hass_user")
            check(user and user.is_admin, "Administratorrechte erforderlich.", 403)
        check(service is not None, "Integration ist deaktiviert.", 503)
        check(request.content_type == "application/json", status=415)
        limit = 256 * 1024 if admin else 64 * 1024
        check(not request.content_length or request.content_length <= limit, status=413)
        payload = bytearray()
        async for part in request.content.iter_chunked(8192):
            payload.extend(part)
            check(len(payload) <= limit, status=413)
        try:
            data = json.loads(payload.decode())
        except (ValueError, RecursionError) as err:
            raise Denied("Ungültige JSON-Daten.", 400) from err
        check(isinstance(data, dict))
        lang = data.get("lang", "de")
        if admin:
            result = await service.admin(data)
        else:
            result = await service.guest(
                data, request.headers.get("X-Guest-Session", ""), request.remote
            )
        return web.json_response(result, headers=HEADERS, dumps=dumps)
    except Denied as err:
        return web.json_response(
            {
                "message": EN.get(str(err), "Request failed.")
                if lang == "en"
                else str(err)
            },
            status=err.status,
            headers=HEADERS,
        )


PANEL_CSP = (
    "default-src 'self'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob: https:; font-src 'self' data:; media-src 'self' blob: https:; "
    "worker-src 'self' blob:; frame-src 'self' https:; frame-ancestors 'self'; base-uri 'none'; form-action 'none'"
)
