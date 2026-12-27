# Entwicklung / Development

## Deutsch

### Eine Sprache hinzufügen

1. Kopiere `custom_components/dashboard_share/locale/en.json` in dasselbe Verzeichnis. Verwende als Dateinamen den BCP-47-Sprachcode in Kleinbuchstaben, etwa `fr.json` oder `pt-br.json`.
2. Übersetze den Anzeigenamen `name`, die Oberfläche unter `ui` und die API-Meldungen unter `errors`. Schlüssel und Platzhalter wie `{count}` bleiben unverändert. Verwende reinen Text. Noch offene Übersetzungen kannst du weglassen.
3. Kopiere für die Einrichtung in Home Assistant separat `translations/en.json` nach `translations/fr.json` und übersetze die Werte. Siehe die [Vorgaben für benutzerdefinierte Integrationen](https://contributors.home-assistant.io/core/integrations/translations/#custom-integrations).
4. Starte die Testinstanz neu. Die Sprachwahl liest die vorhandenen Kataloge automatisch ein. Prüfe den Gastlink mit `?lang=fr`, die Verwaltung mit dem französischen HA-Profil und ein unbekanntes Kürzel wie `?lang=zz`.

Die Auflösung folgt der Reihenfolge vollständiger Sprachcode, Basissprache und Englisch. Fehlt im gewählten Katalog nur eine Meldung, wird dafür der englische Text verwendet. Die HA-Einrichtung verwendet die Übersetzungslogik von Core. Für die Standardsprache bleibt `en.json` vollständig.

### Eine Funktion ergänzen

- Definiere die neue Berechtigung und ihre Validierung in `boards.py`. Alte Freigaben müssen ohne den neuen Schlüssel gesperrt bleiben, soweit es die neue Funktion betrifft.
- Prüfe das Recht und die betroffenen Entitäten in `service.py` vor dem Zugriff und nach längeren Leseoperationen. Nimm eine explizite Aktion in die erlaubten Operationen auf. Halte die konkreten HA-Aufrufe in `__init__.py` und die Filter für Zustände und Aktionen in `native.py`.
- Verwende stabile Schlüssel für Fehlermeldungen und UI-Texte. Ergänze Englisch und Deutsch. Gib Anmeldedaten, Sitzungstokens, persönliche Daten und Originalkonfigurationen niemals in Testprotokollen aus.
- Teste erlaubte und gesperrte Zugriffe, Abmeldung, Entzug, Zeitgrenzen und die bisherige Konfiguration. Verwende synthetische Daten. Erweitere bei geänderten Schnittstellen die lokalen Adapter- und Browser-Fixtures. Alle Tests müssen ohne Home Assistant und ohne dessen Frontend-Paket laufen.
- Pflege die Mindestversion in `hacs.json`. Ändere die Version in `manifest.json` bei einer Veröffentlichung. Prüfe Änderungen an den festgelegten Paketversionen und GitHub-Action-Commits.

## English

### Add a language

1. Copy `custom_components/dashboard_share/locale/en.json` in the same directory. Name the file using a lowercase BCP 47 code such as `fr.json` or `pt-br.json`.
2. Translate the native language name in `name`, interface text in `ui` and API messages in `errors`. Preserve keys and placeholders such as `{count}`. Use plain text. Omit unfinished messages.
3. For Home Assistant setup, separately copy `translations/en.json` to `translations/fr.json` and translate its values. Follow the [custom integration translation guidelines](https://contributors.home-assistant.io/core/integrations/translations/#custom-integrations).
4. Restart the test instance. The language selector discovers catalogs automatically. Check the guest link with `?lang=fr`, the administration panel with a French HA profile and an unknown code such as `?lang=zz`.

Language resolution tries the full language tag, the base language, then English. A missing message in a selected catalog uses its English equivalent. HA setup follows Core's translation rules. Keep the English catalogs complete.

### Add a feature

- Define a permission and its validation in `boards.py`. Existing grants must default to no access to the new feature.
- Verify permission and entity membership in `service.py` before access and recheck authorization after lengthy reads. Explicitly allow the operation. Keep Core calls in `__init__.py` and state and action filters in `native.py`.
- Use stable keys for API errors and interface messages. Add English and German translations. Never log credentials, session tokens, personal information or real dashboard configurations.
- Cover permitted and denied operations, logout, revocation, time limits and previous configurations. Use synthetic data. Update the local adapter and browser fixtures when interfaces change. All tests must run without Home Assistant or its frontend package.
- Maintain the minimum version in `hacs.json`. Update `manifest.json` for releases. Review package pins and action commit updates.

## Lokale Tests / Local tests

Python 3.14 · Chrome · Linux

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements-test.txt -r requirements-checks.txt
.venv/bin/python -m unittest discover -s tests -v
BROWSER_CHANNEL=chrome .venv/bin/python tests/browser.py
.venv/bin/ruff check custom_components tests
.venv/bin/ruff format --check custom_components tests
.venv/bin/ruff check --select S custom_components
.venv/bin/bandit -q -r custom_components
.venv/bin/pip-audit --local --strict
```

[Core und Hassfest / Core and Hassfest](.github/workflows/test.yml) · [Sicherheitsprüfungen / Security checks](.github/workflows/security.yml)
