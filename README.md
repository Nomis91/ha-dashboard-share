# Dashboard Share

[Deutsch](#deutsch) · [English](#english) · [Tests](https://github.com/Nomis91/ha-dashboard-share/actions)

## Deutsch

**Version 0.3.0** · [Sicherheit und offene Meldungen](SECURITY.md#deutsch) · [Neue Sprachen und Funktionen](CONTRIBUTING.md#deutsch)

Bei unbekannter Sprache oder fehlenden Texten verwendet Dashboard Share Englisch. Regionale Varianten wie `de-AT` verwenden die Basissprache, sofern es keinen eigenen Katalog gibt. Ohne Linkvorgabe verwendet die Gastanmeldung die Browsersprache.

Dashboard Share stellt ausgewählte Lovelace-Dashboards über eigene Gastkonten bereit. Seit Version 0.2.0 lädt der Gastbrowser die Lovelace-Oberfläche aus deiner Home-Assistant-Installation, die gespeicherte Originalkonfiguration, die Themes und die registrierten lokalen Dashboard-Ressourcen. Lovelace selbst platziert Ansichten, Abschnitte, Stapel, Badges und Karten. Dadurch gelten auch die üblichen Unterschiede zwischen Mobilgerät und Desktop.

**Vor einer Freigabe prüfen**

Gäste erhalten die **vollständige Dashboard-Konfiguration** einschließlich ausgeblendeter Ansichten, Entitäts-IDs, Kartentexte, Links, Ressourcen und späterer Änderungen. Die Auswahl der Entitäten begrenzt die Live-Daten und Bedienrechte. Hinterlege keine Geheimnisse in den freigegebenen Dashboards. Verwende nur vertrauenswürdige Ressourcen. Eine Karte kann eigenen JavaScript-Code ausführen und eigene Dialoge öffnen.

**Update von 0.1.0**

Die alte Gastansicht entfällt. Alte Freigaben bleiben gesperrt, bis du das Konto unter **Freigaben → Bearbeiten** öffnest, die vollständige Freigabe pro Dashboard bestätigst und speicherst. Gastnamen und Reihenfolgen aus der früheren separaten Darstellung werden nicht übernommen.

### Installation und Einrichtung

1. Kopiere aus dem ZIP den Ordner `custom_components/dashboard_share` mit allen Unterordnern nach `/config/custom_components/dashboard_share`. Bei einem Update den bisherigen Integrationsordner ersetzen. Starte Home Assistant neu.
2. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen → Dashboard Share**. Bei einem Update lade den Browser neu.
3. Gehe als Administrator zu **Freigaben → + Gastkonto**. Verwende einen eigenen Benutzernamen und ein unabhängiges Kennwort mit mindestens 12 Zeichen. Die Verwaltung verwendet die Sprache des HA-Profils. Der Seitenleisteneintrag orientiert sich an der Systemsprache.
4. Lege Zeitraum, Wochentage und Sitzungsdauer fest. Wähle die Dashboards aus. Bestätige die Freigabe der Konfiguration und wähle für jedes Dashboard die benötigten Live-Entitäten aus. Schalte weitere Rechte einzeln frei.
5. Kopiere den Gastlink und teste ihn in einem separaten Browserprofil. Standardpfad ist `/api/dashboard_share/guest`. Gäste wählen Deutsch oder Englisch. Mit `?lang=de` oder `?lang=en` kannst du die Sprache vorbelegen. Eigene Texte und Entitätsnamen bleiben wie im Original.
6. Im Gastfenster öffnet **☰** unten rechts die Dashboard-Auswahl, die zulässigen Bearbeitungsfunktionen und die Abmeldung.

### Rechte und Kompatibilität

| Einstellung | Wirkung |
| --- | --- |
| Entitäten | Aktueller Zustand und für Karten ausgewählte Attribute. Neue Entitäten müssen ausdrücklich freigegeben werden. Ohne Freigabe kann eine Karte „Entität nicht verfügbar“ anzeigen. |
| Zusätzliche Attribute | Unter jeder ausgewählten Entität kannst du einzelne zusätzliche Text- und Zahlenwerte für Widgets zulassen. Auch bei gesperrtem Detaildialog sind diese Werte sichtbar. Prüfe ihren Inhalt vorab. |
| Details | Erlaubt den regulären HA-Detaildialog. Bei ausgeschalteten Details sperrt die Integration die Standarddialoge und hält zusätzliche Detailfelder zurück. Bereits für die Darstellung gelieferte Werte bleiben einsehbar. |
| Verlauf | Bei aktivem Recorder bis zu 24 Stunden Zustandsverlauf je ausgewählter Entität, auch für Zeiten vor der Anmeldung. Maximal 4.000 Einträge pro Entität. |
| Steuerung | Erlaubt das Schalten von Licht, Steckdosen, Ventilatoren und booleschen Helfern sowie ausgewählte Lichtparameter, Zahlen- und Auswahlhelfer. Aktionen zielen jeweils auf eine freigegebene Entität. |
| Original bearbeiten | Bei Storage-Dashboards dürfen Gäste ausgewählte ✎-Karten umbenennen und direkt benachbarte freigegebene Karten in derselben Liste tauschen. Das betrifft alle Benutzer. Unterstützt werden eindeutige Karten der Typen `tile`, `entity`, `button`, `gauge`, `sensor` und `light`. |

Sichere vor Schreibfreigaben die Originalkonfiguration. Zum Zurücksetzen die Karten zurücktauschen und den bisherigen Namen im Karteneditor wiederherstellen. Sperren oder Löschen eines Kontos macht Änderungen am Original nicht rückgängig.

**Grenzen der Kartenunterstützung**

Das Original-Layout bedeutet keine uneingeschränkte HA-Sitzung. Dashboard Share liefert nur freigegebene Zustände, ausgewählte Attribute und begrenzte Schnittstellen. Native Karten sowie lokale Custom Cards, die damit auskommen, können im Original laufen. Unterstützt sind unter anderem einfache Markdown-Texte mit `{{ states('sensor.room') }}` / `{{ state_attr('sensor.room', 'heat_index') }}`, Wettervorhersagen und einfache Verlaufsabfragen. Frei programmierbare serverseitige Templates, beliebige Dienste, Kamera-Streams, Energie- und Langzeitstatistiken, externe Skripte und integrationsspezifische APIs können fehlen. Bei dynamisch erzeugten Karten können Entitätsverweise unerkannt bleiben. Teste jedes Dashboard mit einem Gastkonto. Es gibt keine Ersatzdarstellung.

### Zeitregeln und Betrieb

Die Zeitzone von Home Assistant gilt. Leere Datumsfelder lassen die jeweilige Grenze offen. Zwei leere Zeitfelder bedeuten ganztägig. Der Anfang ist eingeschlossen, das Ende ausgeschlossen. Freitag 22:00 bis 06:00 läuft bis Samstagmorgen, sofern Freitag nicht zugleich das letzte erlaubte Datum ist. In diesem Fall endet der Zugriff um Mitternacht.

Der Server prüft jede Anfrage. Im aktiven Browser kommen neue Werte etwa alle vier Sekunden an. Eine Sitzung dauert maximal 1–1.440 Minuten gemäß Einstellung. Sperren, Ändern oder Löschen des Kontos beendet Sitzungen. Schon übertragene Daten können auf dem Endgerät verbleiben. Das Entfernen der Integration löscht die Konten. Ein Neuladen der Gastseite erfordert eine neue Anmeldung.

Verwende HTTPS oder einen vertrauenswürdigen VPN-Zugang, ein separates Browserprofil ohne angemeldeten HA-Benutzer und individuelle Gastkennwörter. Bereits vorhandene Home-Assistant-Konten behalten ihre eigenen Zugriffsrechte. Die Integration speichert Kennwörter als scrypt-Hash mit individuellem Salt und hält Sitzungstokens im Arbeitsspeicher. Es gelten sechs Anmeldeversuche je IP und 40 insgesamt pro Minute, einschließlich erfolgreicher Anmeldungen.

## English

**Version 0.3.0** · [Security and open advisories](SECURITY.md#english) · [Adding languages and features](CONTRIBUTING.md#english)

Dashboard Share falls back to English for unknown languages and missing messages. Regional variants such as `de-AT` use the base language if no exact catalog exists. Guest sign-in uses the browser language unless the link specifies a language.

Dashboard Share provides separate guest accounts for selected Lovelace dashboards. Starting with 0.2.0 the guest browser loads the Lovelace frontend from your Home Assistant installation, the saved original configuration, themes and registered local dashboard resources. Lovelace arranges views, sections, stacks, badges and cards. Its normal responsive layout applies on desktop and mobile.

**Before sharing**

Guests receive the **complete dashboard configuration**, including hidden views, entity IDs, card text, links, resources and future changes. Entity selection limits live data and control permissions. Keep secrets out of shared configurations. Only use trusted resources. Cards can run their own JavaScript and open their own dialogs.

**Upgrading from 0.1.0**

The separate guest layout has been retired. Existing shares remain blocked until you open **Shares → Edit**, confirm full configuration sharing for each dashboard and save the account. Custom names and ordering from the old guest layout are discarded.

### Installation and setup

1. From the ZIP, copy `custom_components/dashboard_share` and all its subfolders to `/config/custom_components/dashboard_share`. Replace the previous integration folder on upgrade. Restart Home Assistant.
2. Open **Settings → Devices & services → Add integration → Dashboard Share**. On upgrade, refresh the browser.
3. As an administrator, open **Shares → + Guest account**. Use a separate username and a unique password of at least 12 characters. The admin panel follows your HA profile language. The sidebar label follows the system language.
4. Set the date range, weekdays, time window and session length. Select dashboards, confirm configuration sharing and select the required live entities for each dashboard. Enable additional permissions individually.
5. Copy the guest link and test it in a separate browser profile. The default path is `/api/dashboard_share/guest`. Guests can select English or German. Append `?lang=en` or `?lang=de` to preselect a language. Your dashboard text and entity names stay as configured.
6. Use **☰** at the bottom right to switch dashboards, access permitted editing tools or sign out.

### Permissions and compatibility

| Option | Effect |
| --- | --- |
| Entities | Current states and selected attributes needed by cards. New entities require explicit approval. Cards without a selected entity may show an unavailable state. |
| Additional attributes | Expand a selected entity to approve individual additional text and numeric values for widgets. These are visible even when details are disabled. Check their contents first. |
| Details | Enables the standard HA more-info dialog. When disabled, the integration blocks standard dialogs and withholds additional detail fields. Guests can still inspect data delivered for rendering. |
| History | With Recorder enabled, allows up to 24 hours of state history per selected entity, including periods before sign-in. Limited to 4,000 entries per entity. |
| Controls | Switch lights, switches, fans and boolean helpers, adjust selected light parameters, number and select helpers. Actions target a single approved entity. |
| Edit original | On storage dashboards, guests may rename selected ✎ cards and swap adjacent approved cards in the same list. This affects everyone. Supported unique card types are `tile`, `entity`, `button`, `gauge`, `sensor` and `light`. |

Back up the original before enabling write access. To undo edits, swap cards back and restore their previous names in the card editor. Disabling or deleting an account leaves previous edits in place.

**Card compatibility limits**

The original layout runs with a restricted guest data connection. Dashboard Share supplies only approved states, selected attributes and limited APIs. Built-in and local custom cards that can use those interfaces can run in place. Supported features include plain Markdown with simple `{{ states('sensor.room') }}` / `{{ state_attr('sensor.room', 'heat_index') }}` substitutions, weather forecasts and basic history requests. Arbitrary server-side templates, unrestricted services, camera streams, energy and long-term statistics, external scripts and integration-specific APIs may be unavailable. Dynamically generated cards may have undetected entity references. Test each dashboard with a guest account. There is no fallback layout.

### Time rules and operation

Home Assistant's time zone applies. Blank dates leave the corresponding boundary open. Two blank time fields mean all day. Start times are inclusive and end times exclusive. Friday 22:00 to 06:00 extends into Saturday morning unless Friday is the last permitted date. In that case access ends at midnight.

The server checks every request. Active browsers refresh states about every four seconds. Sessions last 1–1,440 minutes as configured. Disabling, changing or deleting an account ends its sessions. Previously delivered data can remain on the device. Removing the integration deletes the accounts. Refreshing the guest page requires signing in again.

Use HTTPS or a trusted VPN, a dedicated browser profile without a signed-in HA account and individual guest passwords. Existing HA accounts retain their own access. Passwords are hashed with scrypt and a unique salt. Session tokens are kept in memory. Login limits are six attempts per IP and 40 overall per minute, including successful attempts.

## Entwicklung / Development

[Automatisierte Tests / Automated tests](.github/workflows/test.yml) · [Home Assistant Core](tests/core_smoke.py) · [Browser](tests/browser.py)

Die Browser-Tests verwenden das offizielle Frontend und synthetische Daten. Der Core-Test verwendet eine temporäre Instanz im offiziellen Container. Prüfe beide nach Updates des Frontends und der internen Lovelace-Schnittstellen.

Browser tests use the official frontend and synthetic data. The Core test runs a temporary instance in the official container. Run both after updates to the frontend or internal Lovelace APIs.
