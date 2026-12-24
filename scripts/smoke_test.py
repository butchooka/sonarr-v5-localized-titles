#!/usr/bin/env python3
"""Start the image, add a series in German and compare all titles with the source."""
import re
import subprocess
import sys
import time
import urllib.request

from sonarr_titles import SKYHOOK, Sonarr, is_missing, skyhook_titles

NAME, PORT, TVDB_ID = "sonarr-smoke", 18989, 81189


def docker(*args):
    return subprocess.run(["docker", *args], check=True, capture_output=True, text=True).stdout


def wait_for(what, check, seconds=180):
    end = time.time() + seconds
    while time.time() < end:
        try:
            result = check()
            if result:
                return result
        except (OSError, RuntimeError, subprocess.CalledProcessError):
            pass
        time.sleep(3)
    raise SystemExit(f"Timeout: {what}")


def main(image):
    docker("run", "-d", "--name", NAME, "-e", "PUID=1000", "-e", "PGID=1000", "-p", f"{PORT}:8989", image)
    try:
        url = f"http://localhost:{PORT}"
        wait_for("Sonarr starts", lambda: urllib.request.urlopen(url + "/ping", timeout=5).status == 200)
        config = docker("exec", NAME, "cat", "/config/config.xml")
        api = Sonarr(url, re.search("<ApiKey>(.+?)</ApiKey>", config).group(1))
        print("Version:", api.get("system/status")["version"])

        docker("exec", NAME, "sh", "-c", "mkdir -p /tv && chown 1000:1000 /tv")
        api.send("POST", "rootfolder", {"path": "/tv"})
        series = api.get("series/lookup", term=f"tvdb:{TVDB_ID}", language=4)[0]
        series.update(qualityProfileId=api.get("qualityprofile")[0]["id"], rootFolderPath="/tv", monitored=False,
                      language={"id": 4, "name": "German"}, seasonType="official", seasonFolder=True,
                      addOptions={"monitor": "none", "searchForMissingEpisodes": False})
        api.send("POST", "series", series)
        series_id = wait_for("series is added", lambda: api.get("series"))[0]["id"]
        episodes = wait_for("episodes are loaded", lambda: api.get("episode", seriesId=series_id))

        german = skyhook_titles(SKYHOOK, "deu", TVDB_ID, "official")
        english = skyhook_titles(SKYHOOK, "eng", TVDB_ID, "official")
        filled = 0
        for episode in episodes:
            tvdb_id = episode["tvdbId"]
            expected = english.get(tvdb_id) if is_missing(german.get(tvdb_id)) else german[tvdb_id]
            filled += is_missing(german.get(tvdb_id))
            if not is_missing(expected) and episode["title"] != expected:
                raise SystemExit(f"Episode {tvdb_id}: expected {expected!r}, got {episode['title']!r}")
        if not filled or filled == len(episodes):
            raise SystemExit("The test series no longer has both German and missing titles, choose another one.")
        print(f"OK: {len(episodes)} episodes, {filled} of them with the English fallback")
    except BaseException:
        print(subprocess.run(["docker", "logs", "--tail", "80", NAME], capture_output=True, text=True).stdout)
        raise
    finally:
        subprocess.run(["docker", "rm", "-f", "-v", NAME], capture_output=True)


if __name__ == "__main__":
    main(sys.argv[1])
