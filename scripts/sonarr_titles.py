#!/usr/bin/env python3
"""Switch an existing Sonarr v5 library to localized episode titles.

Without a command, a menu opens. Commands, in the usual order:

  setup              ask for address and API key once and save them
  set-language       set the metadata language and refresh the series
  report             read only: counts, conflicts, rename preview
  rename             rename exactly the files of the last report
  restore-language   undo set-language

set-language, rename and restore-language only show what they would do until
--apply is added. Needs Python 3.9 or newer, no packages.

Address and API key are saved in config.ini next to the start files. Git
ignores this file. SONARR_URL and SONARR_API_KEY take precedence over it.
"""
import argparse
import configparser
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config.ini"
SKYHOOK = "https://skyhook.sonarr.tv/v2/tvdb"
# id and name in Sonarr, code at SkyHook. More: Language.cs and IsoLanguages.cs in Sonarr.
LANGUAGES = {
    "en": (1, "English", "eng"),
    "fr": (2, "French", "fra"),
    "de": (4, "German", "deu"),
}
MAX_NAME_BYTES = 255


def is_missing(title):
    """Same rule as IsMissingTitle in the patch."""
    return not title or not title.strip() or title.strip().upper() == "TBA"


def http_json(url, method="GET", body=None, headers=None, retries=0):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers={
        "Accept": "application/json", "Content-Type": "application/json",
        "User-Agent": "sonarr-v5-localized-titles", **(headers or {})})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                raw = response.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise RuntimeError("Sonarr does not accept the API key.") from error
            if error.code < 500 or attempt == retries:
                detail = error.read().decode(errors="replace")[:500]
                raise RuntimeError(f"{method} {url.split('?')[0]}: HTTP {error.code} {detail}") from error
        except (OSError, ValueError) as error:
            if attempt == retries:
                raise RuntimeError(f"{method} {url.split('?')[0]}: {error}") from error
        time.sleep(2 * (attempt + 1))


class Sonarr:
    def __init__(self, url, key):
        self.url = url.rstrip("/") + "/api/v5/"
        self.headers = {"X-Api-Key": key}

    def get(self, path, **query):
        suffix = "?" + urllib.parse.urlencode(query) if query else ""
        return http_json(self.url + path + suffix, headers=self.headers, retries=2)

    def send(self, method, path, body):
        return http_json(self.url + path, method, body, self.headers)

    def run(self, name, **body):
        """Start a command and wait until it is finished."""
        command_id = self.send("POST", "command", {"name": name, **body})["id"]
        while True:
            command = self.get(f"command/{command_id}")
            status = str(command["status"]).lower()
            if status == "completed":
                return command
            if status in ("failed", "aborted", "cancelled", "orphaned"):
                raise RuntimeError(f"{name}: {status}. {command.get('exception') or ''}")
            time.sleep(2)


def skyhook_titles(base, code, tvdb_id, season_type):
    show = http_json(f"{base}/shows/{code}/{tvdb_id}/{season_type or 'official'}", retries=3)
    return {e["tvdbId"]: e.get("title") for e in show.get("episodes", [])}


def classify(title, localized):
    """Where does the title in Sonarr come from?"""
    if is_missing(title):
        return "missing"
    if is_missing(localized):
        return "fallback"
    return "localized" if title == localized else "outdated"


def display(path):
    """Short path, also correct if the script runs in a container."""
    return path.relative_to(ROOT) if path.is_relative_to(ROOT) else path


def basename(path):
    return path.replace("\\", "/").rsplit("/", 1)[-1]


def find_problems(previews, all_paths, missing_ids):
    """Return {episodeFileId: [reason]} for the files of one series."""
    problems = defaultdict(list)
    targets = defaultdict(list)
    for item in previews:
        targets[item["newPath"].casefold()].append(item["episodeFileId"])
    owners = {path.casefold(): file_id for file_id, path in all_paths.items()}
    for item in previews:
        file_id, target = item["episodeFileId"], item["newPath"].casefold()
        if len(targets[target]) > 1:
            problems[file_id].append("several files get the same name")
        if owners.get(target, file_id) != file_id:
            problems[file_id].append("name is used by another file")
        if len(basename(item["newPath"]).encode()) > MAX_NAME_BYTES:
            problems[file_id].append("name is too long")
        if file_id in missing_ids:
            problems[file_id].append("episode title is missing (TBA)")
    return dict(problems)


def select_series(api, args):
    series = sorted(api.get("series"), key=lambda s: s["sortTitle"])
    if args.series:
        wanted = set(args.series)
        series = [s for s in series if s["id"] in wanted]
        unknown = wanted - {s["id"] for s in series}
        if unknown:
            raise RuntimeError(f"Unknown series id: {sorted(unknown)}")
    return series


def cmd_report(api, args):
    language_id, _, code = LANGUAGES[args.language]
    if not api.get("settings/naming")["renameEpisodes"]:
        raise RuntimeError("'Rename Episodes' is off in Sonarr, so there is no preview.")
    total, rows, renames, notes = Counter(), [], [], []
    series_list = select_series(api, args)
    for number, series in enumerate(series_list, 1):
        print(f"\r{number}/{len(series_list)}", end="", file=sys.stderr, flush=True)
        name = f"{series['title']} (id {series['id']})"
        if series["language"]["id"] != language_id:
            total["series in another language"] += 1
        try:
            localized = skyhook_titles(args.skyhook_url, code, series["tvdbId"], series.get("seasonType"))
        except RuntimeError as error:
            total["series without a check"] += 1
            notes.append(f"{name}: not checked, not renamed. {error}")
            continue
        episodes = api.get("episode", seriesId=series["id"])
        kinds, missing_ids = Counter(), set()
        for episode in episodes:
            kind = classify(episode.get("title"), localized.get(episode["tvdbId"]))
            kinds[kind] += 1
            if kind == "missing" and episode.get("episodeFileId"):
                missing_ids.add(episode["episodeFileId"])
        total.update(kinds)
        if kinds["outdated"] and series["language"]["id"] == language_id:
            notes.append(f"{name}: {kinds['outdated']} titles differ from the source, refresh the series.")
        previews = api.get("rename", seriesId=series["id"])
        files = api.get("episodefile", seriesId=series["id"]) if previews else []
        problems = find_problems(previews, {f["id"]: f["relativePath"] for f in files}, missing_ids)
        for item in previews:
            reasons = "; ".join(problems.get(item["episodeFileId"], []))
            entry = {"seriesId": series["id"], "series": series["title"], "fileId": item["episodeFileId"],
                     "old": item["existingPath"], "new": item["newPath"], "problem": reasons}
            renames.append(entry)
        rows.append({"id": series["id"], "series": series["title"], "language": series["language"]["name"],
                     "episodes": len(episodes), **{k: kinds[k] for k in ("localized", "fallback", "missing", "outdated")},
                     "renames": len(previews), "problems": len(problems)})
    print(file=sys.stderr)

    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "series.csv", rows)
    write_csv(args.out / "renames.csv", renames)
    (args.out / "report.json").write_text(json.dumps(
        {"created": datetime.now().isoformat(timespec="seconds"), "url": api.url, "language": args.language,
         "renames": renames}, ensure_ascii=False, indent=1), encoding="utf-8")

    blocked = [r for r in renames if r["problem"]]
    print(f"Series:                        {len(series_list)}")
    print(f"  not set to '{args.language}':            {total['series in another language']}")
    print(f"  could not be checked:        {total['series without a check']}")
    print(f"Episodes with '{args.language}' title:     {total['localized']}")
    print(f"Episodes with English fallback: {total['fallback']}")
    print(f"Episodes without title (TBA):  {total['missing']}")
    print(f"Episodes with other title:     {total['outdated']}")
    print(f"Files to rename:               {len(renames) - len(blocked)}")
    print(f"Files with problems (skipped): {len(blocked)}")
    for reason, count in Counter(p for r in blocked for p in r["problem"].split("; ")).items():
        print(f"  {reason}: {count}")
    for note in notes:
        print(f"Note: {note}")
    print(f"\nDetails: {display(args.out / 'series.csv')} and {display(args.out / 'renames.csv')}")


def write_csv(path, rows):
    # utf-8-sig and ';' so that a German Excel opens the file correctly.
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        if rows:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]), delimiter=";")
            writer.writeheader()
            writer.writerows(rows)


def hint(args, pending):
    """End a dry run. Returns how much there is to do."""
    if not pending:
        print("Nothing to do.")
    elif not args.interactive:
        print("Nothing changed. Add --apply to run it.")
    return pending


def change_language(api, groups):
    for language, ids in groups.items():
        for start in range(0, len(ids), 50):
            api.send("PUT", "series/editor", {"seriesIds": ids[start:start + 50],
                                              "language": {"id": language[0], "name": language[1]}})
    ids = [i for group in groups.values() for i in group]
    for start in range(0, len(ids), 20):
        chunk = ids[start:start + 20]
        print(f"Refreshing {start + 1}-{start + len(chunk)} of {len(ids)}", flush=True)
        api.run("RefreshSeries", seriesIds=chunk)


def cmd_set_language(api, args):
    language_id, language_name, _ = LANGUAGES[args.language]
    todo = [s for s in select_series(api, args) if s["language"]["id"] != language_id]
    print(f"{len(todo)} series change to {language_name}.")
    if not todo or not args.apply:
        return hint(args, len(todo))
    print("Creating a Sonarr backup", flush=True)
    api.run("Backup")
    # Keep the first known language of each series, so that restore works after several runs.
    args.out.mkdir(parents=True, exist_ok=True)
    state_file = args.out / "languages-before.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    for series in todo:
        state.setdefault(str(series["id"]), series["language"])
    state_file.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    change_language(api, {(language_id, language_name): [s["id"] for s in todo]})
    print("Done. Next step: report")


def cmd_restore_language(api, args):
    state_file = args.out / "languages-before.json"
    if not state_file.exists():
        raise RuntimeError("The language was not changed with this script yet.")
    state = json.loads(state_file.read_text(encoding="utf-8"))
    groups = defaultdict(list)
    for series in select_series(api, args):
        old = state.get(str(series["id"]))
        if old and old["id"] != series["language"]["id"]:
            groups[(old["id"], old["name"])].append(series["id"])
    print(f"{sum(map(len, groups.values()))} series get their previous language back.")
    if not groups or not args.apply:
        return hint(args, len(groups))
    change_language(api, groups)
    print("Done. File names do not change by this. For that, run report and rename.")


def cmd_rename(api, args):
    report_file = args.out / "report.json"
    if not report_file.exists():
        raise RuntimeError("There is no report yet. Run report first and check it.")
    report = json.loads(report_file.read_text(encoding="utf-8"))
    if report["url"] != api.url:
        raise RuntimeError(f"The report belongs to {report['url']}.")
    selected = {s["id"] for s in select_series(api, args)}
    approved = defaultdict(dict)
    for item in report["renames"]:
        if not item["problem"] and item["seriesId"] in selected:
            approved[item["seriesId"]][item["fileId"]] = (item["old"], item["new"])
    print(f"Report from {report['created']}: {sum(map(len, approved.values()))} files in {len(approved)} series.")
    if not approved or not args.apply:
        return hint(args, len(approved))
    changed, failed = 0, []
    for number, (series_id, files) in enumerate(approved.items(), 1):
        current = {p["episodeFileId"]: (p["existingPath"], p["newPath"]) for p in api.get("rename", seriesId=series_id)}
        same = [file_id for file_id, paths in files.items() if current.get(file_id) == paths]
        changed += len(files) - len(same)
        if not same:
            continue
        print(f"{number}/{len(approved)}: {len(same)} files", flush=True)
        api.run("RenameFiles", seriesId=series_id, files=same)
        remaining = {p["episodeFileId"] for p in api.get("rename", seriesId=series_id)}
        failed += [files[file_id][0] for file_id in same if file_id in remaining]
    if changed:
        print(f"{changed} files skipped, they changed since the report. Run report again.")
    for path in failed:
        print(f"Not renamed, see the Sonarr log: {path}")
    if failed:
        raise RuntimeError(f"{len(failed)} files were not renamed.")
    print("Done.")


def load_config():
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(CONFIG, encoding="utf-8")
    return dict(parser["sonarr"]) if parser.has_section("sonarr") else {}


def save_config(values):
    parser = configparser.ConfigParser(interpolation=None)
    parser["sonarr"] = values
    # Only the owner may read the file, it contains the API key. Windows ignores the mode.
    descriptor = os.open(CONFIG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with open(descriptor, "w", encoding="utf-8") as handle:
        handle.write("# Contains your API key. Do not share this file. Git ignores it.\n")
        parser.write(handle)


def ask(text, default=""):
    answer = input(f"{text} [{default}]: " if default else f"{text}: ").strip()
    return answer or default


def confirm(text):
    return ask(f"{text} (yes/no)", "no").lower() in ("y", "yes", "j", "ja")


def setup(config):
    """Ask until the connection works, then save."""
    print("Setup. You find the API key in Sonarr under Settings > General.\n")
    url = config.get("url") or os.environ.get("SONARR_DEFAULT_URL") or "http://unraid:8989"
    key = config.get("api_key", "")
    while True:
        url = ask("Sonarr address", url).rstrip("/")
        if "://" not in url:
            url = "http://" + url
        # Do not show a saved key, only that there is one.
        key = ask("API key (empty: keep the saved one)" if key else "API key") or key
        language = ask(f"Title language ({', '.join(LANGUAGES)})", config.get("language", "de")).lower()
        if language not in LANGUAGES:
            print("This language is not available.\n")
            continue
        try:
            version = Sonarr(url, key).get("system/status")["version"]
        except (RuntimeError, KeyError, TypeError) as error:
            print(f"\nNo connection to Sonarr v5: {error}\nPlease check your input.\n")
            continue
        config = {"url": url, "api_key": key, "language": language}
        save_config(config)
        print(f"\nConnected to Sonarr {version}. Saved in {CONFIG.name}.")
        return config


def choose_series(api):
    text = ask("Part of the title (empty: all series)").casefold()
    if not text:
        return None
    found = [s for s in api.get("series") if text in s["title"].casefold()]
    for series in found:
        print(f"  {series['title']} ({series['language']['name']})")
    if not found:
        print("No series found. All series stay selected.")
        return None
    return [s["id"] for s in found]


def menu(args, config):
    if not config.get("url") or not config.get("api_key"):
        config = setup(config)
    args.interactive = True
    steps = {"1": cmd_set_language, "2": cmd_report, "3": cmd_rename, "4": cmd_restore_language}
    while True:
        args.language = config.get("language", "de")
        api = Sonarr(config["url"], config["api_key"])
        selection = f"{len(args.series)} selected" if args.series else "all"
        print(f"""
Sonarr: {config['url']}   Language: {args.language}   Series: {selection}

  1  Set the title language and refresh the series
  2  Create a report (changes nothing)
  3  Rename the files from the report
  4  Restore the previous language
  5  Select series, e.g. for a test
  6  Change address, API key or language
  0  Exit
""")
        choice = ask("Choice")
        print()
        try:
            if choice == "0":
                return
            if choice == "5":
                args.series = choose_series(api)
            elif choice == "6":
                config = setup(config)
            elif choice in steps:
                args.apply = False
                if steps[choice](api, args) and confirm("Run it now?"):
                    args.apply = True
                    steps[choice](api, args)
        except RuntimeError as error:
            print(f"Error: {error}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = {"report": cmd_report, "set-language": cmd_set_language,
                "rename": cmd_rename, "restore-language": cmd_restore_language}
    parser.add_argument("command", nargs="?", choices=["setup", *commands])
    parser.add_argument("--url", help="instead of the saved address")
    parser.add_argument("--language", choices=LANGUAGES, help="instead of the saved language")
    parser.add_argument("--series", type=int, nargs="+", metavar="ID", help="only these Sonarr series ids")
    parser.add_argument("--out", type=Path, default=ROOT / "reports", help="folder for the reports")
    parser.add_argument("--apply", action="store_true", help="really make the change")
    parser.add_argument("--skyhook-url", default=SKYHOOK, help=argparse.SUPPRESS)
    args = parser.parse_args()
    args.interactive = False
    config = load_config()
    config.update({name: value for name, value in {
        "url": args.url or os.environ.get("SONARR_URL"), "api_key": os.environ.get("SONARR_API_KEY"),
        "language": args.language}.items() if value})
    try:
        if args.command is None:
            menu(args, config)
        elif args.command == "setup":
            setup(config)
        else:
            if not config.get("url") or not config.get("api_key"):
                raise RuntimeError("Address or API key is missing. Run setup first.")
            args.language = config.get("language", "de")
            if args.language not in LANGUAGES:
                raise RuntimeError(f"Unknown language in {CONFIG.name}: {args.language}")
            commands[args.command](Sonarr(config["url"], config["api_key"]), args)
    except RuntimeError as error:
        sys.exit(f"Error: {error}")
    except (EOFError, KeyboardInterrupt):
        sys.exit("\nCancelled.")


if __name__ == "__main__":
    main()
