# Dashboard Share

Für alle Aufgaben in diesem Repository gilt ab sofort Everything Claude Code (ECC)
als Arbeitsweise. Beachte die übergeordneten Projektanweisungen sowie README.md,
CONTRIBUTING.md und SECURITY.md.

- Nutze die installierten ECC-Regeln aus `~/.codex/ECC/rules/common/` und je nach
  Aufgabe die passenden Regeln aus `python/` und `web/`. Wende `ecc-conventions`
  für die Entwicklung und kurze Conventional Commits an.
- Kläre vor Änderungen den Umfang und die betroffenen Schnittstellen. Halte
  Änderungen klein und prüfe den Diff auf unbeabsichtigte Auswirkungen.
- Verwende bei UI-Aufgaben zusätzlich `ui-ux-pro-max`. Berücksichtige Tastatur,
  schmale Displays, Hell- und Dunkelmodus sowie deutsche und englische Texte.
- Nutze bei Änderungen an Gastzugang, Sitzungen, Datenfreigaben oder Rechten
  `security-review`. Neue Rechte erfordern eine ausdrückliche Freigabe und
  serverseitige Prüfung.
- Halte alle Tests mit synthetischen Daten unabhängig von Home Assistant.
  Verwende für cxquality `./check-quality.ps1` bzw. `./check-quality.ps1 -Staged`,
  damit Node die Browserdateien auf der Standardeingabe als ES-Module prüft.
  Beachte für die Testausführung die übergeordneten Projektanweisungen und
  dokumentiere tatsächlich ausgeführte Prüfungen sowie offene Punkte.
