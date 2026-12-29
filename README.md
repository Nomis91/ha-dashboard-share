# <img src="custom_components/dashboard_share/brand/icon.png" width="48" height="48" alt=""> Dashboard Share

<!-- HACS-ignore-start -->
[![Im Marketplace öffnen / Open in Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Nomis91&repository=ha-dashboard-share&category=integration)
<!-- HACS-ignore-end -->

[Deutsch](#deutsch) · [English](#english) · [Tests](https://github.com/Nomis91/ha-dashboard-share/actions)

## Deutsch

**Version 0.7.1** · [Sicherheit und offene Meldungen](SECURITY.md#deutsch) · [Neue Sprachen und Funktionen](CONTRIBUTING.md#deutsch)

Gib Gästen Zugriff auf einzelne Dashboards, ohne ein Home-Assistant-Konto für sie anzulegen. Zum Beispiel kann eine Ferienwohnung am Anreisetag ab 15 Uhr ein eigenes Dashboard mit Raumtemperatur und Lichtsteuerung anbieten.

**Schon eingerichtet?** Öffne als Administrator **Seitenleiste → Dashboard Share → Neue Freigabe**. Auf dem Dashboard selbst erscheint kein zusätzliches Symbol. Fehlt der Eintrag, öffne auf deiner Home-Assistant-Adresse den Pfad `/dashboard-share`. Prüfe deine Adminrechte und die ausgeblendeten Einträge der Seitenleiste.

### Installation

1. Öffne [Dashboard Share im Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Nomis91&repository=ha-dashboard-share&category=integration), bestätige bei Bedarf das Hinzufügen des Repositorys und installiere die Integration. Falls die Suche nichts findet, füge `https://github.com/Nomis91/ha-dashboard-share` als benutzerdefiniertes Repository der Kategorie **Integration** hinzu. Alternativ kopiere den Ordner `custom_components/dashboard_share` mit allen Unterordnern nach `/config/custom_components/dashboard_share`.
2. Starte Home Assistant neu. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen → Dashboard Share** und schließe die Einrichtung ab. Bei einem Update genügt nach dem Neustart ein Neuladen der Seite.
3. Öffne **Dashboard Share** in der Seitenleiste. In Version 0.3.0 heißt die Schaltfläche noch **+ Gastkonto**.

### Erste Freigabe anlegen

Der Assistent führt dich durch Gastkonto, Zugriffszeiten und Rechte. Du kannst ihn jederzeit überspringen und im vollständigen Formular weiterarbeiten. Die Schaltflächen bleiben beim Scrollen am unteren Rand sichtbar. **Abbrechen** schließt das Formular. **Zurücksetzen** verwirft nach Bestätigung deine Eingaben und stellt beim Bearbeiten die gespeicherten Werte wieder her.

1. **Gastkonto** · Wähle **Neue Freigabe**. Vergib einen Benutzernamen und ein eigenes Kennwort mit mindestens 12 Zeichen. Lass **Konto aktiviert** eingeschaltet, wenn der Zugang im gewählten Zeitraum funktionieren soll.
2. **Zugriffszeiten** · Wähle die erlaubten Tage. Leere Datums- und Zeitfelder erlauben ganztägigen Zugriff an diesen Tagen. Die Sitzungsdauer begrenzt die Zeit bis zur nächsten Anmeldung.
3. **Dashboards und Rechte** · Klicke den Dashboard-Namen an. Wähle das gesamte Dashboard oder einzelne Tabs und bestätige die angezeigte Freigabe. Wähle unter **Live-Daten** die benötigten Entitäten aus. Für reinen Lesezugriff lass Steuerung und Bearbeitung ausgeschaltet.
4. **Speichern und testen** · Klicke **Speichern → Link kopieren**. Öffne den Link in einem privaten Browserfenster und teste die Rechte. Übermittle das Kennwort separat.

### Nur einzelne Tabs teilen

Unter **Dashboard Share → Bearbeiten → Dashboards und Rechte** kannst du zum Beispiel den Tab „Wohnzimmer“ freigeben und „Büro“ privat lassen.

1. Markiere „Wohnzimmer“. Bei einer bestehenden Gesamtfreigabe entferne zuerst den Haken bei **Gesamtes Dashboard einschließlich versteckter und zukünftiger Tabs freigeben**. Prüfe vor dem Speichern die angezeigte Tab-Liste. Wähle benötigte Unteransichten ebenfalls aus.
2. Bestätige die Freigabe der Tab-Konfiguration. Prüfe die gefilterte Entitätsliste und speichere. Teste auch Links zwischen Karten und Ansichten.
3. Neue Freigaben starten ohne ausgewählte Tabs. Neue Tabs bleiben bei Einzelwahl ausgeschlossen. Bestehende Freigaben ohne Tab-Auswahl umfassen weiterhin das ganze Dashboard.

Die Auswahl folgt dem URL-Pfad des Tabs, ersatzweise seinem Titel. Verwende eindeutige, dauerhafte Pfade und nutze freigegebene Pfade oder Titel nie für private Inhalte. Die Reihenfolge darf sich ändern. Fehlt eine Kennung oder wird sie mehrdeutig, sperrt der Server den Zugriff auf dieses Dashboard bis zur Korrektur. Bei ausgegrauten Tabs vergib in Lovelace einen eindeutigen URL-Pfad. Automatisch per Strategie erzeugte Dashboards unterstützen keine Tab-Auswahl.

**FP2 und mehrfach verwendete Sensoren ab 0.4.3**

Alle Karten in den freigegebenen Tabs eines Dashboards teilen dieselben zugelassenen Live-Daten. Für vollständig getrennte Datenbereiche verwende getrennte Dashboards. Der Server ersetzt Karten mit dem Typ `custom:fp2-…` auch bei bestehenden Freigaben standardmäßig durch ein Schloss. Unter **Bearbeiten → Dashboards und Rechte** kannst du FP2 pro Dashboard ausdrücklich aktivieren. Dann werden auch Grundriss, Geräte- und Raumkonfiguration übertragen. Wähle die erlaubten Grundrisswerte unter **Live-Daten** aus. Andere Custom Cards und statische Bilder können eigene Inhalte anzeigen.

**Vor einer Freigabe prüfen**

Bei Tab-Auswahl sendet der Server nur die gewählten Ansichten und gemeinsame Einstellungen. Diese können weiterhin Links, Namen und Entitäts-IDs enthalten. Bei Freigabe des gesamten Dashboards erhalten Gäste die **vollständige Dashboard-Konfiguration** einschließlich ausgeblendeter Ansichten, Entitäts-IDs, Kartentexte, Links, Ressourcen und späterer Änderungen. Die Auswahl der Entitäten begrenzt die Live-Daten und Bedienrechte. Hinterlege keine Geheimnisse in den freigegebenen Dashboards. Verwende nur vertrauenswürdige Ressourcen. Eine Karte kann eigenen JavaScript-Code ausführen und eigene Dialoge öffnen.

### Gastzugang verwalten

Für eine reine Messwertanzeige deaktiviere die Optionen für Details, Steuerung und Verlauf. Sind Details und Steuerung ausgeschaltet, reagieren Karten und Badges nicht auf Eingaben. Die Dashboard-Tabs und das Gastmenü bleiben bedienbar.

Unter **Gastkonten** kannst du nach Benutzernamen oder Dashboard suchen und nach Kontostatus, gültigen Sitzungen oder Steuer- und Bearbeitungsrechten filtern. **Aktualisieren** lädt die Sitzungszahlen neu. Bei mindestens einer gültigen Sitzung beendet **Sitzungen beenden** nach Bestätigung alle Sitzungen dieses Kontos. Eine erneute Anmeldung ist während der erlaubten Zeiten möglich. Wähle **Sperren**, wenn du auch die Anmeldung verhindern möchtest.

Im Formular setzt **Täglich**, **Mo bis Fr** oder **Wochenende** die Wochentage. Du kannst sie danach einzeln anpassen. Unter **Live-Daten** filterst du nach Name, Tab oder Entitäts-ID. **Treffer auswählen** und **Treffer abwählen** betreffen nur die Suchergebnisse. Abwählen entfernt auch die zusätzlich ausgewählten Attribute. Klappe **Zusätzliche Rechte** für Verlauf, Steuerung, Details oder Bearbeitung auf. Die Leiste unten zählt die Entitäten pro Dashboard zusammen.

Unter **Gastlinks** kannst du die Anmeldesprache festlegen. Die Links enthalten keine Anmeldedaten. Unter **Links zur Gastanmeldung** siehst du die aktuelle Adresse, lokale Adressen, die externe HTTPS-Adresse, aktive Home-Assistant-Cloud-Adressen und erkannte Domains der laufenden Apps Cloudflared und NGINX Home Assistant SSL proxy. Die Liste aktualisiert sich beim Öffnen, bei Rückkehr zum Browser-Tab und jede Minute. Jede Adresse erscheint einmal. Bei Cloudflared werden zusätzliche Hosts nur mit eindeutigem Ziel Home Assistant übernommen. Domains, die nur beim Anbieter hinterlegt sind, etwa bei einem per Token verwalteten Tunnel, kannst du über **Eigene Remote-URL hinzufügen** ergänzen. Trage nur die HTTPS-Basisadresse deiner Instanz ein, zum Beispiel `https://ha.example.org`. Dashboard Share ergänzt `/api/dashboard_share/guest`. Kopiere den passenden Link und teste ihn über Mobilfunk. Eine Anmeldung bei Cloudflare Access kann zusätzlich erforderlich sein.

Die Linkliste ist nur für Administratoren sichtbar. Hinzufügen und Entfernen ändern weder den Fernzugriff noch die Berechtigungen.

Über **☰** unten rechts wechseln Gäste das Dashboard oder melden sich ab. Unter **Dashboard Share → Bearbeiten** kannst du weitere Dashboards zum Konto hinzufügen. **Sperren** beendet aktive Sitzungen sofort. Zum Entsperren wähle **Bearbeiten → Konto aktiviert → Speichern**.

**Update von 0.1.0**

Die alte Gastansicht entfällt. Alte Freigaben bleiben gesperrt, bis du das Konto unter **Dashboard Share → Bearbeiten** öffnest, die vollständige Freigabe pro Dashboard bestätigst und speicherst. Gastnamen und Reihenfolgen aus der früheren separaten Darstellung werden nicht übernommen.

Bei unbekannter Sprache oder fehlenden Texten verwendet Dashboard Share Englisch. Regionale Varianten wie `de-AT` verwenden die Basissprache, sofern es keinen eigenen Katalog gibt. Ohne Linkvorgabe verwendet die Gastanmeldung die Browsersprache. Mit `?lang=de` oder `?lang=en` kannst du die Sprache vorbelegen.

Dashboard Share stellt ausgewählte Lovelace-Dashboards über eigene Gastkonten bereit. Seit Version 0.2.0 lädt der Gastbrowser die Lovelace-Oberfläche aus deiner Home-Assistant-Installation, die gespeicherte Originalkonfiguration, die Themes und die registrierten lokalen Dashboard-Ressourcen. Lovelace selbst platziert Ansichten, Abschnitte, Stapel, Badges und Karten. Dadurch gelten auch die üblichen Unterschiede zwischen Mobilgerät und Desktop.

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

**Dashboard-Inhalte aktualisieren**

Beim Auswählen eines Dashboards lädt die Verwaltung seine Tabs, Entitäten und Funktionen. **Inhalt aktualisieren** liest dieses Dashboard erneut ein. Prüfe danach die Auswahl und bestätige die Freigabe erneut. Unter **Hinweise zum Dashboard** findest du zunächst für alle Tabs und nach der Tab-Auswahl für die gewählten Tabs fehlende oder nicht verfügbare Entitäten, fehlende Dienste, gesperrte Gastaktionen und bekannte Einschränkungen. Custom Cards sind als Prüfhinweise gekennzeichnet. Die Prüfung führt keine Aktionen aus. Dynamische Templates und der Funktionsumfang externer Karten lassen sich so nur teilweise erkennen.

Beim Öffnen lädt der Gast die aktuelle Konfiguration. Der regelmäßige Abruf erkennt Änderungen an Layout, Ressourcen und freigegebenen Entitäten. Neu hinzugefügte Entitäten benötigen weiterhin eine ausdrückliche Auswahl.

**Screenshot für eine Custom Card**

Öffne **Dashboards und Rechte** und wähle den Tab der Karte. Unter **Custom Cards und Screenshots** steht jede Karte mit Tab, Typ und Position. Die Erkennung bezieht sich auf den Admin-Browser. Prüfe bei fehlender oder ungeeigneter Karte das Original in einem zweiten Fenster. Klicke **Screenshot aufnehmen**, wähle das Fenster im Browser und ziehe einen Rahmen um die Karte. Bestätige mit **Ausschnitt übernehmen**. Alternativ kannst du einen zugeschnittenen Screenshot auswählen oder im Kartenbereich mit Strg+V einfügen. Prüfe die Vorschau, bestätige die Freigabe und speichere.

Der Gast sieht das Bild an der Kartenposition. Alle sichtbaren Bildinhalte sind auch ohne Entitätsrechte lesbar. Das Bild bleibt bis zum Austausch statisch. Nach Änderungen an Typ, Konfiguration oder Position prüfe die Zuordnung erneut. Karten ohne Bild oder ausdrückliche Live-Freigabe erscheinen auch bei bestehenden Konten als Schloss. Für FP2 gilt weiterhin die separate Freigabe.

**Grenzen der Kartenunterstützung**

Das Original-Layout bedeutet keine uneingeschränkte HA-Sitzung. Dashboard Share liefert nur freigegebene Zustände, ausgewählte Attribute und begrenzte Schnittstellen. Native Karten sowie lokale Custom Cards, die damit auskommen, können im Original laufen. Unterstützt sind unter anderem einfache Markdown-Texte mit `{{ states('sensor.room') }}` / `{{ state_attr('sensor.room', 'heat_index') }}`, Wettervorhersagen und einfache Verlaufsabfragen. Frei programmierbare serverseitige Templates, beliebige Dienste, Kamera-Streams, Energie- und Langzeitstatistiken, externe Skripte und integrationsspezifische APIs können fehlen. Bei dynamisch erzeugten Karten können Entitätsverweise unerkannt bleiben. Teste jedes Dashboard mit einem Gastkonto.

### Zeitregeln und Betrieb

Die Zeitzone von Home Assistant gilt. Leere Datumsfelder lassen die jeweilige Grenze offen. Zwei leere Zeitfelder bedeuten ganztägig. Der Anfang ist eingeschlossen, das Ende ausgeschlossen. Freitag 22:00 bis 06:00 läuft bis Samstagmorgen, sofern Freitag nicht zugleich das letzte erlaubte Datum ist. In diesem Fall endet der Zugriff um Mitternacht.

Der Server prüft jede Anfrage. Im aktiven Browser kommen neue Werte etwa alle vier Sekunden an. Sitzungen dauern je nach Einstellung 1 bis 1.440 Minuten. **Permanent** hebt das Zeitlimit der Sitzung auf. Die Zugriffszeiten gelten weiterhin. Sperren, Ändern oder Löschen des Kontos beendet Sitzungen. Schon übertragene Daten können auf dem Endgerät verbleiben. Das Entfernen der Integration löscht die Konten. Ein Neuladen der Gastseite erfordert eine neue Anmeldung.

Verwende HTTPS oder einen vertrauenswürdigen VPN-Zugang, ein separates Browserprofil ohne angemeldeten HA-Benutzer und individuelle Gastkennwörter. Bereits vorhandene Home-Assistant-Konten behalten ihre eigenen Zugriffsrechte. Die Integration speichert Kennwörter als scrypt-Hash mit individuellem Salt und hält Sitzungstokens im Arbeitsspeicher. Es gelten sechs Anmeldeversuche je IP und 40 insgesamt pro Minute, einschließlich erfolgreicher Anmeldungen.

## English

**Version 0.7.1** · [Security and open advisories](SECURITY.md#english) · [Adding languages and features](CONTRIBUTING.md#english)

Give guests access to selected dashboards without creating Home Assistant accounts for them. For example, a holiday rental can offer guests a dashboard with room temperature and lighting controls starting at 3 pm on arrival day.

**Already set up?** As an administrator, open **Sidebar → Dashboard Share → New share**. There is no extra icon on the dashboard itself. If the entry is missing, open `/dashboard-share` on your Home Assistant host. Check your admin privileges and hidden sidebar items.

### Installation

1. Open [Dashboard Share in Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Nomis91&repository=ha-dashboard-share&category=integration), confirm adding the repository if prompted and install the integration. If the search returns no results, add `https://github.com/Nomis91/ha-dashboard-share` as a custom repository in the **Integration** category. Alternatively, copy the entire `custom_components/dashboard_share` folder to `/config/custom_components/dashboard_share`.
2. Restart Home Assistant. Open **Settings → Devices & services → Add integration → Dashboard Share** and complete setup. For an update, refresh the page after restarting.
3. Open **Dashboard Share** in the sidebar. In version 0.3.0 the button is still called **+ Guest account**.

### Create your first share

The wizard guides you through the guest account, access times and permissions. You can skip it at any time and continue in the full form. The action buttons stay visible at the bottom as you scroll. **Cancel** closes the form. **Reset** asks for confirmation before discarding your input and restores saved values when editing.

1. **Guest account** · Select **New share**. Choose a username and a unique password of at least 12 characters. Leave **Account enabled** checked for access during the selected period.
2. **Access times** · Select the allowed days. Leave dates and times blank for all-day access on those days. Session length determines when guests must sign in again.
3. **Dashboards and permissions** · Click the dashboard name. Choose the whole dashboard or individual tabs and confirm the displayed scope. Under **Live data**, select the required entities. For read-only access, leave controls and editing disabled.
4. **Save and test** · Select **Save → Copy link**. Open the link in a private browser window to verify access. Send the password separately.

### Share individual tabs

Under **Dashboard Share → Edit → Dashboards and permissions**, you can share a Living room tab while keeping an Office tab private.

1. Select Living room. For an existing whole-dashboard share, first clear **Share entire dashboard including hidden and future tabs**. Check the displayed tab list before saving. Include any required subviews explicitly.
2. Confirm sharing the selected tab configurations. Review the filtered list of entities and save. Test links between cards and views.
3. New shares start with no tabs selected. New tabs stay excluded when sharing individual tabs. Existing shares without a tab selection continue to include the entire dashboard.

Selection follows the tab URL path or, if absent, its title. Use stable, unique paths and never reuse a shared path or title for private content. Reordering is safe. If an identifier disappears or becomes ambiguous, the server blocks access to that dashboard until corrected. For disabled tabs, assign a unique URL path in Lovelace. Strategy-generated dashboards do not support tab selection.

**FP2 and shared sensors since 0.4.3**

All cards across shared tabs on one dashboard have access to the same approved live data. Use separate dashboards for independent data permissions. The server replaces `custom:fp2-…` cards with a lock by default, including existing shares. Enable FP2 explicitly per dashboard under **Edit → Dashboards and permissions** to share floor plans, devices and room configuration. Choose the permitted floor plan values under **Live data**. Other custom cards and static images can display their own content.

**Before sharing**

With tab selection, the server sends only selected views and shared dashboard settings. These can still contain links, names and entity IDs. Sharing the entire dashboard sends the **complete dashboard configuration**, including hidden views, entity IDs, card text, links, resources and future changes. Entity selection limits live data and control permissions. Keep secrets out of shared configurations. Only use trusted resources. Cards can run their own JavaScript and open their own dialogs.

### Manage guest access

For a display-only dashboard, disable details, controls and history. With both details and controls disabled, cards and badges ignore input. Dashboard tabs and the guest menu remain available.

Under **Guest accounts**, search by username or dashboard and filter by account status, valid sessions or control and editing permissions. **Refresh** updates the session counts. When sessions exist, **End sessions** asks for confirmation and signs that account out everywhere. The guest can sign in again during permitted hours. Use **Disable** to prevent sign-in as well.

Use **Every day**, **Mon to Fri** or **Weekend** to set weekdays and then adjust individual days. Search **Live data** by name, tab or entity ID. **Select matches** and **Deselect matches** only affect the search results. Deselecting an entity clears its additional attributes. Expand **Additional permissions** for history, controls, details or editing. The bottom bar sums the entity counts across dashboards.

Choose the sign-in language under **Guest links**. Links contain no credentials. **Guest sign-in links** shows the current address, local addresses, external HTTPS URL, active Home Assistant Cloud addresses and domains detected from running Cloudflared and NGINX Home Assistant SSL proxy apps. The list refreshes on opening, on returning to the browser tab and every minute. Each address appears once. Additional Cloudflared hosts must explicitly target Home Assistant. For domains known only to your provider, such as a token-managed tunnel, choose **Add a custom remote URL**. Enter only the HTTPS origin of your own instance, such as `https://ha.example.org`. Dashboard Share appends `/api/dashboard_share/guest`. Copy the appropriate link and test it over mobile data. Cloudflare Access may require a separate sign-in.

Only administrators see the link list. Adding or removing URLs does not change remote access or guest permissions.

Guests can switch dashboards or sign out using **☰** at the bottom right. Use **Dashboard Share → Edit** to add dashboards to an existing account. **Disable** ends active sessions immediately. To restore access, choose **Edit → Account enabled → Save**.

**Upgrading from 0.1.0**

The separate guest layout has been retired. Existing shares remain blocked until you open **Dashboard Share → Edit**, confirm full configuration sharing for each dashboard and save the account. Custom names and ordering from the old guest layout are discarded.

Dashboard Share falls back to English for unknown languages and missing messages. Regional variants such as `de-AT` use the base language if no exact catalog exists. Guest sign-in uses the browser language unless the link specifies a language. Append `?lang=en` or `?lang=de` to preselect a language.

Dashboard Share provides separate guest accounts for selected Lovelace dashboards. Starting with 0.2.0 the guest browser loads the Lovelace frontend from your Home Assistant installation, the saved original configuration, themes and registered local dashboard resources. Lovelace arranges views, sections, stacks, badges and cards. Its normal responsive layout applies on desktop and mobile.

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

**Refresh dashboard content**

Selecting a dashboard loads its tabs, entities and features. **Refresh content** reloads that dashboard. Review and confirm the share again. Findings cover all tabs until you select individual tabs. They distinguish missing or unavailable entities, missing services, guest restrictions and custom cards requiring manual verification. The check runs no actions. Dynamic templates and third-party card behavior can only be assessed in part.

Guests load the current configuration on open. Polling picks up layout, resource and approved entity membership changes. New entities still require explicit selection.

**Screenshot for a custom card**

Under **Dashboards and permissions**, select the relevant tab. **Custom cards and screenshots** lists each card by tab, type and position. Detection reflects registration in the admin browser. Open the original in another window. Select **Take screenshot**, choose the window and drag a rectangle around the card. Confirm with **Use selection**. You can also choose a cropped image or paste one with Ctrl+V inside the card area. Review the preview, confirm sharing and save.

Guests see a static image in the card slot. Everything visible in it can be read even without entity permissions. Replace the image to update it. Recheck the assignment after changing the card type, configuration or position. Cards without a screenshot or explicit live approval show a lock, including existing shares. FP2 retains its separate approval.

**Card compatibility limits**

The original layout runs with a restricted guest data connection. Dashboard Share supplies only approved states, selected attributes and limited APIs. Built-in and local custom cards that can use those interfaces can run in place. Supported features include plain Markdown with simple `{{ states('sensor.room') }}` / `{{ state_attr('sensor.room', 'heat_index') }}` substitutions, weather forecasts and basic history requests. Arbitrary server-side templates, unrestricted services, camera streams, energy and long-term statistics, external scripts and integration-specific APIs may be unavailable. Dynamically generated cards may have undetected entity references. Test each dashboard with a guest account.

### Time rules and operation

Home Assistant's time zone applies. Blank dates leave the corresponding boundary open. Two blank time fields mean all day. Start times are inclusive and end times exclusive. Friday 22:00 to 06:00 extends into Saturday morning unless Friday is the last permitted date. In that case access ends at midnight.

The server checks every request. Active browsers refresh states about every four seconds. Sessions last 1–1,440 minutes as configured. **Permanent** removes the session timeout. Access schedules still apply. Disabling, changing or deleting an account ends its sessions. Previously delivered data can remain on the device. Removing the integration deletes the accounts. Refreshing the guest page requires signing in again.

Use HTTPS or a trusted VPN, a dedicated browser profile without a signed-in HA account and individual guest passwords. Existing HA accounts retain their own access. Passwords are hashed with scrypt and a unique salt. Session tokens are kept in memory. Login limits are six attempts per IP and 40 overall per minute, including successful attempts.

## Entwicklung / Development

[Automatisierte Tests / Automated tests](.github/workflows/test.yml) · [Adapter](tests/test_adapter.py) · [Browser](tests/browser.py) · [Sitzungen / Sessions](tests/test_sessions.py)

Die Tests laufen mit Python ab 3.12 und Chromium ohne Home Assistant, Frontend-Paket, Docker oder Zugangsdaten. Führe die Befehle in einer aktivierten virtuellen Umgebung im Projektordner aus. Zum Installieren der Pakete und des Browsers wird Internet benötigt. Die Tests selbst verwenden nur synthetische Daten und lokale HTTP-Server auf der Loopback-Adresse.

Use Python 3.12+ and Chromium in an activated virtual environment in the project directory. Installation needs internet access. Tests use synthetic data and loopback HTTP servers. They require no Home Assistant instance, frontend package, Docker or credentials.

```sh
python -m pip install -r requirements-test.txt
python -m playwright install chromium
python -m unittest discover -s tests -v
python tests/browser.py
```

Mit bereits installiertem Chrome kannst du den Browserdownload überspringen und vor dem Browsertest die Umgebungsvariable `BROWSER_CHANNEL=chrome` setzen (PowerShell `$env:BROWSER_CHANNEL = "chrome"`). Die Tests prüfen die echte Verwaltung, Gastseite, HTTP-API und Gastverbindung. [frontend.js](tests/frontend.js) simuliert nur die benötigten Lovelace-Aufrufe. Die Tests belegen keine Kompatibilität mit bestimmten Core-Versionen oder echten Karten.

With installed Chrome, skip the browser download and set `BROWSER_CHANNEL=chrome` before the browser test. The tests exercise the real admin panel, guest page, HTTP API and guest connection. [frontend.js](tests/frontend.js) simulates the required Lovelace calls. These tests cannot establish compatibility with specific Core versions or real cards.
