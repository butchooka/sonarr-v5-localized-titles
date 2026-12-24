# Testplan (Unraid)

Ziel: das Image mit einer Kopie der Daten prüfen, ohne die laufende Instanz oder Mediendateien zu berühren.

## 1. Kopie anlegen

1. Sonarr-Container stoppen, damit die Datenbank vollständig ist.
2. Im Unraid-Terminal, Pfade bei Bedarf anpassen:
   ```bash
   cp -a /mnt/user/appdata/sonarr /mnt/user/appdata/sonarr-test
   cp -a /mnt/user/appdata/sonarr /mnt/user/appdata/sonarr-backup-$(date +%F)
   ```
3. Sonarr-Container wieder starten.

## 2. Testcontainer starten

Medien nur lesend (`:ro`) einbinden, und zwar unter demselben Container-Pfad wie im Original.

```bash
docker run -d --name sonarr-test \
  -e PUID=99 -e PGID=100 -e TZ=Europe/Berlin \
  -p 8990:8989 \
  -v /mnt/user/appdata/sonarr-test:/config \
  -v /mnt/user/<medien>:<pfad-im-container>:ro \
  ghcr.io/butchooka/sonarr:develop
```

## 3. Sofort danach: Testinstanz ruhigstellen

Die Kopie kennt Indexer, Download-Clients und Benachrichtigungen des Originals. In der Testinstanz (`http://unraid:8990`) deaktivieren:

- Settings > Download Clients: alle, dazu „Completed Download Handling“
- Settings > Indexers: RSS, automatische und interaktive Suche
- Settings > Import Lists und Settings > Connect: alle

## 4. Prüfen

| Prüfung | Erwartet |
|---|---|
| System > Status | gleiche oder neuere Version als bisher |
| Serie mit vollständigen deutschen Titeln auf Deutsch stellen, aktualisieren | deutsche Titel |
| Serie mit fehlenden deutschen Titeln (oft Specials) | Lücken auf Englisch, kein „TBA“ |
| Serie auf Englisch | unverändert |
| `sonarr-titles` starten, Adresse mit Port **8990** eintragen, eine Serie auswählen (5), Sprache umstellen (1) | nur diese Serie geändert |
| Bericht erstellen (2) | Zahlen und Vorschau plausibel |
| System > Logs | keine neuen Fehler |

Das Umbenennen (3) schlägt in der Testinstanz fehl, weil die Medien nur lesend eingebunden sind. Das ist gewollt.

## 5. Umstellung

1. Testcontainer löschen: `docker rm -f sonarr-test`
2. Beim echten Container nur das Feld **Repository** ändern.
3. In `sonarr-titles` die Adresse wieder auf Port **8989** ändern (6). Dann 1, 2, Bericht prüfen, 3. Mit einer Serie beginnen.
4. `appdata/sonarr-test` erst löschen, wenn alles läuft. Das Backup behalten.

## Zurück

Container stoppen, appdata aus dem Backup zurückkopieren, altes Image eintragen, starten. Bereits umbenannte Dateien behalten ihren Namen. Sollen sie zurück: **vor** dem Zurückkopieren Menüpunkt 4 ausführen, dann 2 und 3.
