"""Run the script against a small fake Sonarr and SkyHook."""
import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import sonarr_titles as script  # noqa: E402

EN, DE = {"id": 1, "name": "English"}, {"id": 4, "name": "German"}


class Fake:
    def __init__(self):
        self.series = [{"id": 1, "title": "Show", "sortTitle": "show", "tvdbId": 10, "language": dict(EN)},
                       {"id": 2, "title": "Zoo", "sortTitle": "zoo", "tvdbId": 20, "language": dict(DE)}]
        self.source = {"deu": {101: "Eins", 102: None, 103: None, 201: "Tier", 202: "Tier"},
                       "eng": {101: "One", 102: "Two", 103: "TBA", 201: "Animal", 202: "Animal"}}
        self.tvdb = {10: [101, 102, 103], 20: [201, 202]}
        self.titles = {101: "One", 102: "Two", 103: "TBA", 201: "Tier", 202: "Tier"}
        self.files = {101: "One S01E01.mkv", 102: "Two S01E02.mkv", 103: "old.mkv", 201: "a.mkv", 202: "b.mkv"}
        self.calls = []

    def new_name(self, i):
        return f"{self.titles[i]} S01E01.mkv" if i > 200 else f"{self.titles[i]} S01E0{i - 100}.mkv"

    def handle(self, method, path, query, body):
        if path.startswith("/sky/shows/"):
            _, _, _, code, tvdb, _ = path.split("/")
            return {"episodes": [{"tvdbId": i, "title": self.source[code][i]} for i in self.tvdb[int(tvdb)]]}
        path = path.removeprefix("/api/v5/")
        if method != "GET":
            self.calls.append((path, body))
        if path == "series/editor":
            for s in self.series:
                if s["id"] in body["seriesIds"]:
                    s["language"] = body["language"]
            return []
        if path == "command":
            if body["name"] == "RefreshSeries":
                for s in self.series:
                    if s["id"] in body["seriesIds"]:
                        code = "deu" if s["language"]["id"] == 4 else "eng"
                        for i in self.tvdb[s["tvdbId"]]:
                            self.titles[i] = self.source[code][i] or self.source["eng"][i]
            if body["name"] == "RenameFiles":
                for i in body["files"]:
                    self.files[i] = self.new_name(i)
            return {"id": 5}
        if path == "command/5":
            return {"status": "completed"}
        if path == "series":
            return self.series
        if path == "system/status":
            return {"version": "5.0.0.1"}
        if path == "settings/naming":
            return {"renameEpisodes": True}
        ids = self.tvdb[int(query["seriesId"][0]) * 10]
        if path == "episode":
            return [{"tvdbId": i, "title": self.titles[i], "episodeFileId": i} for i in ids]
        if path == "episodefile":
            return [{"id": i, "relativePath": self.files[i]} for i in ids]
        if path == "rename":
            return [{"episodeFileId": i, "existingPath": self.files[i], "newPath": self.new_name(i)}
                    for i in ids if self.files[i] != self.new_name(i)]
        raise AssertionError(path)


class ScriptTest(unittest.TestCase):
    def setUp(self):
        fake = self.fake = Fake()

        class Handler(BaseHTTPRequestHandler):
            def answer(self):
                url = urlparse(self.path)
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length)) if length else None
                data = json.dumps(fake.handle(self.command, url.path, parse_qs(url.query), body)).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = answer

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)
        self.config = self.out / "config.ini"
        patcher = mock.patch.object(script, "CONFIG", self.config)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_script(self, *args):
        url = f"http://127.0.0.1:{self.server.server_port}"
        argv = ["x", *args, "--url", url, "--skyhook-url", url + "/sky", "--out", str(self.out)]
        output = io.StringIO()
        with mock.patch.object(sys, "argv", argv), \
                mock.patch.dict(os.environ, {"SONARR_API_KEY": "k", "no_proxy": "*"}), \
                contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            script.main()
        return output.getvalue()

    def report(self):
        self.run_script("report")
        data = json.loads((self.out / "report.json").read_text(encoding="utf-8"))
        return {r["fileId"]: r for r in data["renames"]}

    def test_nothing_is_changed_without_apply(self):
        self.run_script("report")
        self.run_script("set-language")
        self.run_script("rename")
        self.assertEqual(self.fake.calls, [])

    def test_complete_run(self):
        self.run_script("set-language", "--apply")
        self.assertEqual([c[1].get("name") for c in self.fake.calls], ["Backup", None, "RefreshSeries"])
        self.assertEqual(self.fake.calls[1][1]["seriesIds"], [1])
        renames = self.report()
        self.assertEqual(renames[101]["new"], "Eins S01E01.mkv")
        self.assertEqual(renames[101]["problem"], "")
        self.assertNotIn(102, renames)
        self.assertIn("TBA", renames[103]["problem"])
        self.assertIn("same name", renames[201]["problem"])
        self.run_script("rename", "--apply")
        self.assertEqual(self.fake.files, {101: "Eins S01E01.mkv", 102: "Two S01E02.mkv", 103: "old.mkv",
                                           201: "a.mkv", 202: "b.mkv"})

    def test_files_that_changed_since_the_report_are_skipped(self):
        self.run_script("set-language", "--apply")
        self.report()
        self.fake.titles[101] = "Neu"
        output = self.run_script("rename", "--apply")
        self.assertIn("1 files skipped", output)
        self.assertEqual(self.fake.files[101], "One S01E01.mkv")

    def test_restore_language(self):
        self.run_script("set-language", "--apply")
        self.run_script("restore-language", "--apply")
        self.assertEqual([s["language"]["id"] for s in self.fake.series], [1, 4])

    def run_menu(self, *answers):
        url = f"http://127.0.0.1:{self.server.server_port}"
        output = io.StringIO()
        with mock.patch.object(sys, "argv", ["x", "--skyhook-url", url + "/sky", "--out", str(self.out)]), \
                mock.patch.dict(os.environ, {"no_proxy": "*"}), \
                mock.patch("builtins.input", side_effect=answers), \
                contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            for name in ("SONARR_URL", "SONARR_API_KEY"):
                os.environ.pop(name, None)
            script.main()
        return output.getvalue()

    def test_menu_with_setup(self):
        address = f"127.0.0.1:{self.server.server_port}"
        # wrong address first, then setup, set language, report, rename, exit
        output = self.run_menu("127.0.0.1:1", "secret", "", address, "", "", "1", "yes", "2", "3", "yes", "0")
        self.assertIn("No connection", output)
        self.assertNotIn("secret", output)
        self.assertEqual(script.load_config(), {"url": f"http://{address}", "api_key": "secret", "language": "de"})
        if os.name == "posix":
            self.assertEqual(self.config.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.fake.files[101], "Eins S01E01.mkv")

    def test_menu_changes_nothing_without_confirmation(self):
        script.save_config({"url": f"http://127.0.0.1:{self.server.server_port}", "api_key": "k", "language": "de"})
        self.run_menu("5", "sho", "1", "", "4", "0")
        self.assertEqual(self.fake.calls, [])

    def test_classify(self):
        self.assertEqual(script.classify("Eins", "Eins"), "localized")
        self.assertEqual(script.classify("One", None), "fallback")
        self.assertEqual(script.classify("TBA", None), "missing")
        self.assertEqual(script.classify("One", "Eins"), "outdated")

    def test_problems(self):
        def item(i, new):
            return {"episodeFileId": i, "newPath": new}
        result = script.find_problems([item(1, "B.mkv"), item(2, "ä" * 130 + ".mkv"), item(3, "d.mkv")],
                                      {1: "a.mkv", 2: "x.mkv", 3: "D.mkv", 4: "b.mkv"}, set())
        self.assertEqual(result, {1: ["name is used by another file"], 2: ["name is too long"]})


if __name__ == "__main__":
    unittest.main()
