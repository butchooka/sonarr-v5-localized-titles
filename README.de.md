# Sonarr v5 mit lokalisierten Titeln

[English](README.md) · **Deutsch**

Sonarr v5 kann Metadaten in deiner Sprache laden. Fehlt ein Folgentitel in dieser Sprache, zeigt und speichert Sonarr „TBA“, auch wenn es bei TheTVDB einen englischen Titel gibt. Dieses Projekt ergänzt den fehlenden Fallback: **zuerst deine Sprache, sonst Englisch.**

Es besteht aus einem kleinen Patch und einem Workflow, der ihn in das Image von [linuxserver.io](https://github.com/linuxserver/docker-sonarr) einbaut. Es ist kein offizielles Projekt von Sonarr oder linuxserver.io. Probleme mit diesem Image bitte nicht dort melden.

| Folge | Deutsch bei TheTVDB | Sonarr v5 | Mit diesem Patch |
|---|---|---|---|
| Breaking Bad S01E01 | Der Einstieg | Der Einstieg | Der Einstieg |
| Folge ohne deutschen Titel | – | TBA | englischer Titel |

## Was sich ändert

- Der Fallback gilt nur für **Folgentitel**, die fehlen, leer sind oder „TBA“ lauten.
- Er gilt für jede Metadaten-Sprache außer Englisch. Die Sprache wählst du wie bisher pro Serie in Sonarr. Serien auf Englisch verhalten sich wie im Original.
- Eine zweite Anfrage wird nur gesendet, wenn ein Titel fehlt.
- Schlägt die englische Anfrage fehl, behält Sonarr die vorhandenen Titel und versucht es bei der nächsten Aktualisierung erneut.
- Serientitel und Beschreibungen bleiben so, wie Sonarr sie liefert.

## Installation

Nur das Image austauschen, alles andere (Pfade, Ports, Variablen) bleibt:

```
ghcr.io/butchooka/sonarr:develop
```

In Unraid: Container bearbeiten, Feld **Repository** ändern, **Apply**. Das Image gibt es nur für amd64. **Vorher appdata sichern** und den [Testplan](docs/TESTPLAN.de.md) lesen.

| Tag | Bedeutung |
|---|---|
| `develop` | neuester Build |
| `5.0.0.1234` | neuester Build dieser Sonarr-Version |
| `5.0.0.1234-r7` | genau dieser Build, ändert sich nie |

Zurück zum Original: wieder `ghcr.io/linuxserver/sonarr:develop` eintragen. Der Patch ändert die Datenbank nicht. Nicht auf eine ältere Sonarr-Version zurückgehen als die zuletzt genutzte.

## Bestehende Bibliothek umstellen

Dieses Repository herunterladen (**Code** > **Download ZIP**), entpacken und starten:

| System | Datei |
|---|---|
| Windows | Doppelklick auf `sonarr-titles.bat` |
| Linux | `sh sonarr-titles.sh` |
| Unraid | `sh sonarr-titles.sh` im Terminal |

Fehlt Python, bietet die Datei die Installation an: unter Windows mit winget, unter Linux mit der Paketverwaltung. Auf Unraid wird nichts installiert, dort läuft stattdessen ein temporärer Python-Container.

Der erste Start fragt Adresse, API-Schlüssel und Sprache ab, prüft die Verbindung und speichert alles in `config.ini`. **Diese Datei enthält deinen API-Schlüssel.** Git ignoriert sie, sie wird also nicht versehentlich hochgeladen.

Danach durch das Menü (auf Englisch):

1. **Set the title language and refresh the series:** Sprache umstellen und Serien aktualisieren. Vorher wird ein Sonarr-Backup erstellt.
2. **Create a report:** Zahlen, Konflikte und eine Vorschau aller neuen Namen als CSV im Ordner `reports`. Ändert nichts.
3. **Rename the files from the report:** genau diese Dateien umbenennen, erst nach Bestätigung.

Dateien mit Namenskonflikt, zu langem Namen oder „TBA“ werden übersprungen. Am besten zuerst mit einer Serie testen (Menüpunkt 5). Alle Schritte gibt es auch als Befehle, siehe `--help`.

## So entsteht das Image

Der [Workflow](.github/workflows/build.yml) läuft, wenn du ihn startest oder der Patch sich ändert. Er

1. legt das aktuelle linuxserver-Image per Digest fest und liest dessen Sonarr-Version,
2. holt genau diese Version von Sonarr und wendet [den Patch](patches/0001-episode-title-fallback.patch) an,
3. führt die Core-Tests von Sonarr aus, auch die für den Fallback,
4. ersetzt im Image nur `Sonarr.Core.dll`,
5. startet das Image, fügt eine Serie auf Deutsch hinzu und vergleicht jeden Titel mit der Quelle,
6. veröffentlicht das Image, wenn alles bestanden ist.

## Gut zu wissen

- Neue Folgen haben oft zunächst nur einen englischen Titel. Kommt der deutsche später, zeigt Sonarr ihn nach einer Aktualisierung an, benennt die Datei aber nicht selbst um. Dafür ab und zu Menüpunkt 2 und 3 ausführen.
- Übersetzte Titel können beeinflussen, wie Sonarr Sprachen erkennt und Specials findet: [Details](docs/SPRACHERKENNUNG.de.md).
- Pflege und Updates: [docs/PFLEGE.de.md](docs/PFLEGE.de.md).

## Lizenz

[GPL-3.0](LICENSE), wie Sonarr.
