# Sicherheit / Security

## Deutsch

### Einsatzgrenzen

Dashboard Share stellt unter `/api/dashboard_share/guest` eine zusätzliche Anmeldeseite bereit. Verwende HTTPS oder einen vertrauenswürdigen VPN-Zugang und ein separates Browserprofil ohne aktive HA-Anmeldung. Verteile individuelle Kennwörter getrennt vom Link. Im Reverse Proxy dürfen weder Anfragetexte noch der Header `X-Guest-Session` protokolliert werden.

Bei Tab-Auswahl filtert der Server die Ansichten und ihre Entitäten. Gemeinsame Einstellungen und Verweise innerhalb der gewählten Tabs bleiben sichtbar. Gib freigegebene Pfade oder Ersatztitel nicht an private Tabs weiter. Ein komplett freigegebenes Dashboard enthält seine vollständige Konfiguration, auch versteckte Ansichten, Links, Ressourcen und später ergänzte Inhalte. Prüfe sie vor dem Freigeben und nach Änderungen auf vertrauliche Daten. Die Integration filtert Zustände und Aktionen serverseitig. Gelieferte Daten kann ein Gast lesen und kopieren. Die Einstellung für Details begrenzt den regulären HA-Dialog und zusätzliche Attribute. Bereits angezeigte Werte bleiben zugänglich.

Lovelace und Custom Cards laufen im selben Ursprung wie Home Assistant. Vertraue nur geprüften lokalen Ressourcen. Eine Custom Card kann eigenen JavaScript-Code ausführen. Die Gastansicht erlaubt keine dynamische Codeauswertung über `unsafe-eval`. Karten, die sie benötigen, können ausfallen. Freigegebene Schalter und Helfer können bestehende Automationen auslösen. Prüfe deren Auswirkungen vor der Steuerfreigabe. Verwende das Original-Schreibrecht nur für vertrauenswürdige Gäste.

Kameras sind ein eigenes Recht und in bestehenden Freigaben ausgeschaltet. Standbilder kommen über signierte Links. Ein Link öffnet eine Kamera, läuft nach höchstens zehn Minuten ab und endet mit der Gastsitzung. Bei der Live-Ansicht vermittelt Home Assistant den Aufbau, das Bild läuft direkt zwischen Kamera oder go2rtc und dem Gastbrowser. Dieser erhält dafür die ICE-Server von Home Assistant, bei Home Assistant Cloud mit befristeten TURN-Zugangsdaten, und sieht Netzwerkadressen der Gegenstelle. Ohne Steuerung nimmt die Kamera keinen Ton vom Gast an. Adressen im Heimnetz, die ein Gast als Gegenstelle nennt, gibt die Integration nicht an Kamera oder go2rtc weiter.

Abmelden, Sperren und das Ende der Zugriffszeit schließen die Live-Ansicht in Home Assistant, und die Gastseite trennt die Verbindung. go2rtc sendet jedoch, solange die Gegenstelle verbunden bleibt. Ein manipulierter Client kann eine laufende Live-Ansicht deshalb offen halten, aber keine neue öffnen. Ein Neustart von go2rtc beendet sie. Gib nur Kameras frei, deren Bild der Gast auch aufzeichnen dürfte.

### Automatische Prüfungen

- [Kompatibilität](.github/workflows/test.yml) läuft bei Push, Pull Request und montags um 04:23 UTC. Sie umfasst Hassfest, die Mindestversion aus `hacs.json`, das aktuelle stabile Core-Image, die Berechtigungen, Übersetzungen, Chrome sowie die statischen Python-Prüfungen mit Ruff und Bandit.
- [Bekannte Schwachstellen](.github/workflows/security.yml) läuft bei Push, Pull Request und täglich um 03:41 UTC. Der erste Job prüft die installierte Python-Testumgebung einschließlich indirekter Abhängigkeiten. Der zweite gleicht Core, Frontend und ausgewählte Pakete aus dem offiziellen Stable-Image mit den PyPI-Meldungen ab. Beide Workflows können zusätzlich manuell gestartet werden.
- Die Versionsliste kommt aus dem Testcontainer. Sie beschreibt keine individuelle HA-Installation. Die Prüfung deckt weder das gesamte Betriebssystem noch alle gebündelten JavaScript-Pakete oder installierten Custom Cards ab. Dependabot erfasst den GitHub-Abhängigkeitsgraphen des Repos.

**Befund vom 16.12.2026**
Im offiziellen Image mit Home Assistant 2026.12.2 weist der Scan für `orjson 3.13.0` vier Meldungen aus. PyPI nannte zum Prüfzeitpunkt keine korrigierte Version. Dashboard Share 0.3.0 verwendet für seine HTTP-Antworten und seinen eigenen Kontenspeicher den Python-JSON-Encoder. Die internen Abläufe und Abhängigkeiten von HA Core bleiben davon unabhängig. Die CI meldet den Fund weiterhin als Fehler. Prüfe die Meldungen und eine korrigierte offizielle Core-Version vor der externen Freigabe. Ersetze keine Pakete im verwalteten HA-Container auf eigene Faust.

## English

### Operating boundaries

Dashboard Share exposes an additional sign-in page at `/api/dashboard_share/guest`. Use HTTPS or a trusted VPN and a separate browser profile without an active HA login. Share unique passwords separately from the link. Exclude request bodies and the `X-Guest-Session` header from reverse proxy logs.

For selected tabs, the server filters views and their entities. Shared settings and references inside selected tabs remain visible. Never reuse shared paths or fallback titles for private tabs. Sharing a whole dashboard includes the complete configuration, hidden views, links, resources and future additions. Review for confidential content before sharing and after edits. The integration filters states and actions on the server. Guests can inspect and copy delivered data. The details permission controls the standard HA dialog and additional attributes. Data already displayed remains accessible.

Lovelace and custom cards run on the Home Assistant origin. Use only trusted local resources. Custom cards can execute their own JavaScript. The guest frontend disallows dynamic code evaluation via `unsafe-eval`. Cards that require it may fail. Controls and helpers can trigger existing automations. Review their effects before granting access. Limit original editing rights to trusted guests.

Cameras are a separate permission and disabled for existing shares. Still pictures use signed links. A link opens one camera, expires after ten minutes at most and ends with the guest session. For live views, Home Assistant relays the setup while video flows directly between the camera or go2rtc and the guest browser. The browser therefore receives Home Assistant's ICE servers, with temporary TURN credentials when using Home Assistant Cloud, and sees network addresses of the other end. Without controls, a camera accepts no sound from guests. Addresses inside the home that a guest names as its own never reach the camera or go2rtc.

Signing out, disabling the account and the end of the access window close the live view in Home Assistant, and the guest page disconnects. However, go2rtc keeps sending while its peer stays connected. A modified client can therefore hold a running live view open, but cannot start a new one. Restarting go2rtc ends it. Only share cameras whose pictures the guest may also record.

### Automated checks

- [Compatibility](.github/workflows/test.yml) runs on pushes, pull requests and Mondays at 04:23 UTC. It checks Hassfest, the minimum version from `hacs.json`, the current stable Core image, permissions, translations, Chrome and static Python checks with Ruff and Bandit.
- [Known vulnerabilities](.github/workflows/security.yml) runs on pushes, pull requests and daily at 03:41 UTC. The first job audits the installed Python test environment, including indirect dependencies. The second compares Core, the frontend and selected packages from the official stable image with PyPI advisories. Both workflows can also be started manually.
- The package list comes from the test container. It does not describe any individual HA installation. The checks do not cover the entire operating system, all bundled JavaScript packages or installed custom cards. Dependabot monitors GitHub's repository dependency graph.

**Finding on 2026-12-16**
The official Home Assistant 2026.12.2 image contained `orjson 3.13.0`, flagged by four advisories. At the time of the check PyPI listed no fixed version. Dashboard Share 0.3.0 uses Python's JSON encoder for HTTP responses and its own account store. HA Core internals and dependencies remain separate. CI continues to report this finding as a failure. Review the advisories and a corrected official Core release before allowing external access. Avoid manually replacing managed HA packages.

### Meldungen / Advisories

[PYSEC-2026-4403](https://osv.dev/vulnerability/PYSEC-2026-4403) · [PYSEC-2026-4404](https://osv.dev/vulnerability/PYSEC-2026-4404) · [PYSEC-2026-4405](https://osv.dev/vulnerability/PYSEC-2026-4405) · [PYSEC-2026-4406](https://osv.dev/vulnerability/PYSEC-2026-4406)
