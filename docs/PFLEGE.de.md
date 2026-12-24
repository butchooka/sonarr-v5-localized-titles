# Pflege

## Update auf eine neue Sonarr-Version

GitHub > **Actions** > **Build image** > **Run workflow**. Danach in Unraid den Container aktualisieren. Es gibt bewusst keinen Zeitplan.

Das reicht, solange der Patch passt. Schlägt „Apply the patches“ fehl, hat Sonarr die Stelle geändert, und der Patch muss angepasst werden. Das bisherige Image bleibt dabei unverändert.

## Prompt für Claude

```
Pflege mein Repo butchooka/sonarr-v5-localized-titles:
1. Lies README.de.md und docs/PFLEGE.de.md.
2. Prüfe, ob Sonarr v5 inzwischen selbst einen Fallback für Folgentitel hat
   (Issue #9115, SkyHookProxy.cs). Wenn ja: nichts bauen, sondern den Abschnitt
   "Ablösung" abarbeiten und mir das Ergebnis melden.
3. Prüfe, ob patches/*.patch auf den Tag passt, der zum aktuellen
   linuxserver-develop-Image gehört. Wenn nicht: Patch mit gleicher Wirkung neu
   erstellen, sonst nichts ändern.
4. Starte den Workflow "Build image" und melde Version, Tests und Tag.
```

## Patch neu erstellen

```bash
git clone --branch v<VERSION> --depth 1 https://github.com/Sonarr/Sonarr.git upstream
cd upstream
git apply --3way ../patches/0001-episode-title-fallback.patch
# Konflikte lösen
git add -A && git diff --cached > ../patches/0001-episode-title-fallback.patch
```

## Ablösung, wenn Sonarr den Fallback selbst bekommt

1. appdata sichern.
2. Image wieder auf `ghcr.io/linuxserver/sonarr:develop` stellen. Die Version muss mindestens so neu sein wie die bisherige.
3. Neue Einstellung in Sonarr setzen, falls es eine gibt, und alle Serien aktualisieren.
4. `python scripts/sonarr_titles.py report` ausführen. „Episodes without title (TBA)“ darf nicht gestiegen sein.

Eine Datenmigration ist nicht nötig: Der Patch speichert Titel und Sprache in den normalen Feldern von Sonarr.
