# Sonarr v5 with localized titles

**English** · [Deutsch](README.de.md)

Sonarr v5 can load metadata in your language. If an episode has no title in that language, Sonarr shows and saves "TBA", even if TheTVDB has an English title. This project adds the missing fallback: **your language first, English where it is missing.**

It contains one small patch and a workflow that puts it into the image of [linuxserver.io](https://github.com/linuxserver/docker-sonarr). It is not an official Sonarr or linuxserver.io project. Please do not report problems with this image there.

| Episode | In German at TheTVDB | Sonarr v5 | With this patch |
|---|---|---|---|
| Breaking Bad S01E01 | Der Einstieg | Der Einstieg | Der Einstieg |
| An episode without a German title | – | TBA | English title |

## What changes

- The fallback applies only to **episode titles** that are missing, empty, or "TBA".
- It works for every metadata language except English. You choose the language per series in Sonarr, as before. Series in English behave as in the original.
- A second request is sent only if a title is missing.
- If the English request fails, Sonarr keeps the existing titles and tries again at the next refresh.
- Series titles and descriptions stay as Sonarr delivers them.

## Installation

Replace the image, and keep everything else (volumes, ports, variables):

```
ghcr.io/butchooka/sonarr:develop
```

The image is for amd64 only. **Back up your appdata first**, and read the [test plan](docs/TESTPLAN.de.md) (German).

| Tag | Meaning |
|---|---|
| `develop` | latest build |
| `5.0.0.1234` | latest build of this Sonarr version |
| `5.0.0.1234-r7` | exactly this build, never changes |

To go back, enter `ghcr.io/linuxserver/sonarr:develop` again. The patch does not change the database. Do not go back to an older Sonarr version than the one you ran last.

## Convert an existing library

[`scripts/sonarr_titles.py`](scripts/sonarr_titles.py) changes the language of all series and renames the files. It needs Python 3.9 or newer. Every step only shows what it would do until you add `--apply`.

```bash
export SONARR_URL=http://tower:8989
python3 scripts/sonarr_titles.py set-language --language de --apply   # Sonarr backup, language, refresh
python3 scripts/sonarr_titles.py report --language de                 # counts, conflicts, preview as CSV
python3 scripts/sonarr_titles.py rename --apply                       # only the files from the report
```

The script asks for the API key. Files with conflicts, names that are too long, or "TBA" are skipped. Try it with one series first: `--series 12`.

## How the image is built

The [workflow](.github/workflows/build.yml) runs when you start it, or when the patch changes. It

1. pins the current linuxserver image by digest and reads its Sonarr version,
2. gets exactly this version from Sonarr and applies [the patch](patches/0001-episode-title-fallback.patch),
3. runs the Sonarr core tests, including those for the fallback,
4. replaces only `Sonarr.Core.dll` in the image,
5. starts the image, adds a series in German, and compares every title with the source,
6. publishes the image if everything has passed.

## Good to know

- An episode that is new often has only an English title. When the German one follows later, Sonarr shows it after a refresh, but does not rename the file by itself. Run `report` and `rename` from time to time.
- Translated titles can affect how Sonarr detects languages and finds specials: [details](docs/SPRACHERKENNUNG.de.md) (German).

## License

[GPL-3.0](LICENSE), like Sonarr.
