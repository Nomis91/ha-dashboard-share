# Dashboard Share

Gäste erhalten mit Benutzername und Kennwort Zugriff auf ausgewählte Home-Assistant-Dashboards. Die Integration zeigt eine eigene Kachelansicht mit aktuellen Zuständen. Die Verwaltung erscheint für Administratoren unter **Freigaben** in der Seitenleiste.

## Installation

1. Lade das private Repository als ZIP herunter und entpacke es. Kopiere daraus den Ordner `custom_components/dashboard_share` einschließlich `www` und `translations` nach `/config/custom_components/dashboard_share`. Bei einem separaten Installations-ZIP mit dem Ordner `custom_components` auf oberster Ebene kannst du diesen direkt mit dem Konfigurationsordner zusammenführen.
2. Prüfe, dass `/config/custom_components/dashboard_share/manifest.json` existiert. Starte Home Assistant neu.
3. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen → Dashboard Share**. Bestätige die Einrichtung und lade gegebenenfalls die Seite neu.
4. Öffne **Freigaben → + Gastkonto**. Verwende ein eigenes Kennwort mit mindestens 12 Zeichen. Ein Gastkonto ist unabhängig von Home-Assistant-Benutzern.
5. Lege Zeitraum, Wochentage und Sitzungsdauer fest. Wähle je Dashboard die Entitäten und Rechte. Prüfe alle sichtbaren Zustände vor dem Speichern.
6. Kopiere den Gastlink im Panel. Er öffnet `/api/dashboard_share/guest` auf dem aktuellen Home-Assistant-Host. Verwende eine für die Gäste erreichbare HTTPS-Adresse. Teste den Link in einem privaten Browserfenster. Übermittle das Kennwort getrennt.

Die Integration öffnet keine Ports und legt keine Beispielkonten an. Verwende HTTPS oder einen vertrauenswürdigen VPN-Zugang und ein eigenes Browserprofil auf gemeinsam genutzten Geräten. Ein bereits angemeldetes Home-Assistant-Konto im selben Browser behält seine eigenen Rechte.

## Rechte pro Dashboard

| Einstellung | Wirkung |
| --- | --- |
| Nur ansehen | Zeigt Name, Zustand und Einheit der ausgewählten Entitäten. |
| Gastansicht bearbeiten | Der Gast kann Kacheln umsortieren und umbenennen. Änderungen werden für dieses Konto gespeichert. |
| Karten im Original bearbeiten | Ändert die Beschriftung ausgewählter ✎-Karten für alle Benutzer. Unmittelbar benachbarte, freigegebene ✎-Karten derselben Kartenliste lassen sich tauschen. Nur bei gespeicherten, über die UI verwalteten Dashboards verfügbar. |
| Entitäten anklickbar | Öffnet einen Detaildialog mit Entitäts-ID, Änderungszeiten und ausgewählten Attributen. Funktioniert unabhängig vom Bearbeitungsrecht. |

**Änderungen am Original** sind auf Namen und Reihenfolge eindeutig zuordenbarer Karten der Typen `tile`, `entity`, `button`, `gauge`, `sensor` und `light` beschränkt. Sichere die Dashboard-Konfiguration vor der ersten Freigabe mit Schreibrecht. Vermeide paralleles Bearbeiten. Zum Rückgängigmachen die Karten zurücktauschen und den vorherigen Namen im Karteneditor wiederherstellen oder den Namen entfernen. Sperren und Löschen eines Kontos setzen Änderungen am Original nicht zurück.

## Zeitregeln

Die Serverprüfung verwendet die in Home Assistant eingestellte Zeitzone. Leere Datumsfelder lassen die jeweilige Grenze offen. Beide Uhrzeiten leer bedeuten ganztägig. Der Anfang ist eingeschlossen, das Ende ausgeschlossen. Die Sitzungsdauer beträgt 1 bis 1.440 Minuten.

Ein Zeitfenster von Freitag 22:00 bis 06:00 läuft bis Samstagmorgen. Ist Freitag gleichzeitig das letzte erlaubte Datum, endet der Zugriff bereits um Mitternacht. Bei der Zeitumstellung gilt die lokale Uhrzeit auch in einer doppelt vorkommenden Stunde.

Die Gastansicht aktualisiert sich alle zehn Sekunden. Das Backend prüft den Zugriff bei jeder Anfrage. **Sperren**, Ändern oder Löschen eines Kontos entzieht dessen Sitzungen den Zugang. Bereits empfangene Informationen können auf dem Endgerät verbleiben. Erneutes Laden der Seite verlangt eine neue Anmeldung.

## Welche Dashboard-Inhalte Gäste sehen

- Die Integration liest gespeicherte Lovelace-Konfigurationen über Home Assistant. Sie berücksichtigt direkte Entitätsangaben, Entitätslisten, Stapel, Abschnitte und Badges. Wiederholte Entitäten erscheinen einmal, unter dem ersten erkannten Ansichtstitel.
- Die Darstellung fasst Entitäten als Kacheln zusammen. Original-Layout, Custom-Card-Code, Vorlagen, Kamera-Streams, Diagramme, Steueraktionen und der freie Lovelace-Editor bleiben außen vor. Ein reines Strategie-Dashboard ohne gespeicherte Entitätskarten liefert keine Auswahl.
- Ansichten mit eingeschränkter Sichtbarkeit, Unteransichten sowie bedingte Karten werden übersprungen. Die Auswahl im Panel ist maßgeblich. Eine Karte mit eigenem Anzeigeformat kann im Original etwas anderes zeigen als der tatsächliche Zustand der Entität.
- Neue Entitäten brauchen eine ausdrückliche Auswahl. Entfernte Entitäten oder Dashboards liefern keine Daten mehr. Prüfe Freigaben nach einem Austausch oder einer Wiederverwendung von Entitäts-IDs. Bei fehlenden Entitäten kann die Reihenfolge erst nach erneuter Auswahl und Speicherung geändert werden.
- Die Zugriffsbeschränkung gilt für den Gastlink. Bestehende HA-Konten und deren normale Dashboard-URLs bleiben unverändert.

## Betrieb und Entwicklung

Kennwörter werden mit individuellem Salt und scrypt gehasht. Sitzungen verwenden zufällige Tokens im Arbeitsspeicher. Es gibt ein Anmeldelimit von sechs Versuchen je IP und 40 insgesamt pro Minute, einschließlich erfolgreicher Anmeldungen. Hinter einem Proxy ist die von Home Assistant ermittelte Client-IP maßgeblich. Das Gast-Frontend erhält weder HA-Zugangsdaten noch vollständige Lovelace-Konfigurationen. Vermeide das Protokollieren von HTTP-Nutzdaten und Sitzungsheadern.

Die Konfiguration liegt im privaten Home-Assistant-Store der Integration. Deaktivieren beendet Sitzungen. Entfernen der Integration löscht Gastkonten und Freigaben. Nach einem Neustart ohne Integration entfallen auch die registrierten HTTP-Routen.

Für lokale Tests in einer virtuellen Python-Umgebung ab Python 3.12:

```sh
python -m pip install aiohttp tzdata playwright
python -m unittest discover -s tests -v
python -m playwright install chromium
python tests/browser.py
```

Der Browser-Test verwendet einen lokalen Testserver mit synthetischen Daten. Der [Workflow](.github/workflows/test.yml) prüft zusätzlich die Einrichtung, das Laden und Schreiben eines Test-Dashboards und das erneute Laden der Integration im offiziellen Home-Assistant-Container. Die Anbindung an interne Lovelace-Schnittstellen liegt in [__init__.py](custom_components/dashboard_share/__init__.py). Nach Core-Updates sollten die Tests erneut laufen.
