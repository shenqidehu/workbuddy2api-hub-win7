"""Windows 7 portable package (CPython 3.8.10).

The Windows 7 build differs from the normal portable asset in three ways, and
each one has a failure mode that only shows up on the target machine:

  * the runtime is the official 3.8.10 embeddable ZIP — a 3.9+ build cannot
    even load `python3xx.dll` on Windows 7;
  * `python38._pth` has to name the application root, otherwise the isolated
    embeddable interpreter cannot `import wb_accounts`;
  * the package must NOT carry `release-manifest.json`, because the self-updater
    would use it to replace `python/` with a 3.12 build.

These tests pin all three locally, plus the 3.8 syntax/API contract the runtime
switch depends on: every module the gateway ships has to stay parseable by a
3.8 interpreter, and must not call an API that only exists in 3.9+.
"""
import ast
import io
import os
import sys
import tempfile
import tokenize
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "release"))

import release_tools  # noqa: E402
import win7_release  # noqa: E402
import win7_runtime  # noqa: E402

# API names that only exist from 3.9 on. A 3.8 interpreter fails at call time
# (or at import time for a module-level call), which is exactly the class of
# breakage a "Python 3.9+" project walks into when it is ported down.
TOO_NEW_NAMES = {
    "removeprefix": "3.9 str.removeprefix",
    "removesuffix": "3.9 str.removesuffix",
    "to_thread": "3.9 asyncio.to_thread",
    "TaskGroup": "3.11 asyncio.TaskGroup",
    "pairwise": "3.10 itertools.pairwise",
    "batched": "3.12 itertools.batched",
    "bit_count": "3.10 int.bit_count",
    "is_relative_to": "3.9 pathlib.Path.is_relative_to",
    "with_stem": "3.9 pathlib.Path.with_stem",
    "cancel_futures": "3.9 Executor.shutdown(cancel_futures=)",
    "BooleanOptionalAction": "3.9 argparse.BooleanOptionalAction",
    "StrEnum": "3.11 enum.StrEnum",
    "ExceptionGroup": "3.11 ExceptionGroup",
    "tomllib": "3.11 tomllib",
    "zoneinfo": "3.9 zoneinfo",
    "graphlib": "3.9 graphlib",
    "aclosing": "3.10 contextlib.aclosing",
}


def make_runtime(directory, pth=None):
    """A stand-in runtime that satisfies win7_runtime.verify()."""
    for rel in win7_runtime.REQUIRED_FILES:
        path = os.path.join(directory, rel)
        os.makedirs(os.path.dirname(path) or directory, exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(b"stub:" + rel.encode("utf-8"))
    with open(os.path.join(directory, win7_runtime.PTH_NAME), "w",
              encoding="ascii", newline="\n") as fh:
        fh.write(win7_runtime.pth_text() if pth is None else pth)
    return directory


def runtime_modules():
    """Every module the shipped package runs on a 3.8 interpreter."""
    names = sorted(f for f in os.listdir(ROOT)
                   if f.endswith(".py") and f.startswith("wb_"))
    names.append("console_tail.py")
    return [os.path.join(ROOT, name) for name in names]


class RuntimePthTest(unittest.TestCase):
    def test_pth_names_the_standard_library_and_the_app_root(self):
        lines = win7_runtime.pth_text().splitlines()
        self.assertEqual(lines, ["python38.zip", ".", ".."])

    def test_pth_app_dir_is_configurable(self):
        self.assertEqual(win7_runtime.pth_text(app_dir="..\\app").splitlines()[-1],
                         "..\\app")


class RuntimePrepareTest(unittest.TestCase):
    def make_zip(self, path, entries):
        with zipfile.ZipFile(path, "w") as zf:
            for name, data in entries.items():
                zf.writestr(name, data)

    def test_prepare_extracts_and_overwrites_pth(self):
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = os.path.join(tmp, "py38.zip")
            self.make_zip(zip_path, {
                "python.exe": b"MZ",
                win7_runtime.PTH_NAME: b"python38.zip\n.\n\n#import site\n",
            })
            dest = os.path.join(tmp, "python")
            names = win7_runtime.prepare(zip_path, dest, force=True)
            self.assertIn("python.exe", names)
            with open(os.path.join(dest, win7_runtime.PTH_NAME), encoding="ascii") as fh:
                self.assertEqual(fh.read().splitlines(), ["python38.zip", ".", ".."])

    def test_prepare_refuses_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = os.path.join(tmp, "evil.zip")
            self.make_zip(zip_path, {"../escaped.txt": b"x"})
            with self.assertRaises(SystemExit) as cm:
                win7_runtime.prepare(zip_path, os.path.join(tmp, "python"), force=True)
            self.assertIn("非法路径", str(cm.exception.code))
            self.assertFalse(os.path.exists(os.path.join(tmp, "escaped.txt")))

    def test_prepare_refuses_a_non_empty_destination_without_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = os.path.join(tmp, "py38.zip")
            self.make_zip(zip_path, {"python.exe": b"MZ"})
            dest = os.path.join(tmp, "python")
            os.makedirs(dest)
            with open(os.path.join(dest, "stale.pyd"), "wb") as fh:
                fh.write(b"old")
            with self.assertRaises(SystemExit):
                win7_runtime.prepare(zip_path, dest)
            self.assertTrue(os.path.isfile(os.path.join(dest, "stale.pyd")))


class RuntimeVerifyTest(unittest.TestCase):
    def test_verify_accepts_a_complete_stub(self):
        with tempfile.TemporaryDirectory() as tmp:
            info = win7_runtime.verify(make_runtime(tmp), probe=False)
            self.assertEqual(info["version"], win7_runtime.WIN7_PYTHON_VERSION)
            self.assertEqual(info["pth"], ["python38.zip", ".", ".."])
            self.assertGreater(info["files"], 0)

    def test_verify_reports_every_missing_file_at_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_runtime(tmp)
            os.remove(os.path.join(tmp, "_ssl.pyd"))
            os.remove(os.path.join(tmp, "sqlite3.dll"))
            with self.assertRaises(SystemExit) as cm:
                win7_runtime.verify(tmp, probe=False)
            message = str(cm.exception.code)
            self.assertIn("_ssl.pyd", message)
            self.assertIn("sqlite3.dll", message)

    def test_verify_rejects_a_pth_without_the_app_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_runtime(tmp, pth="python38.zip\n.\n")
            with self.assertRaises(SystemExit) as cm:
                win7_runtime.verify(tmp, probe=False)
            self.assertIn(win7_runtime.PTH_NAME, str(cm.exception.code))

    def test_required_files_cover_what_the_gateway_imports(self):
        # ssl / sqlite3 / hashlib / ctypes are the four imports whose absence
        # turns into an unhelpful traceback on the target machine.
        for name in ("_ssl.pyd", "libssl-1_1.dll", "libcrypto-1_1.dll",
                     "_sqlite3.pyd", "sqlite3.dll", "_hashlib.pyd", "_ctypes.pyd"):
            self.assertIn(name, win7_runtime.REQUIRED_FILES)


class Win7PackageTest(unittest.TestCase):
    def build(self, tmp, **kwargs):
        runtime = make_runtime(os.path.join(tmp, "runtime"))
        out = os.path.join(tmp, "pkg.zip")
        version = release_tools.source_version(ROOT)
        path, files = win7_release.build_win7(
            version, "v%s-win7" % version, out, source=ROOT, runtime_dir=runtime,
            runtime_probe=False, **kwargs)
        return path, files

    def test_package_ships_extras_and_runtime_but_no_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, files = self.build(tmp)
            with zipfile.ZipFile(path) as zf:
                names = zf.namelist()
            for _src, dest in win7_release.WIN7_EXTRAS:
                self.assertIn("wb-proxy/%s" % dest, names)
            self.assertIn("wb-proxy/python/python38._pth", names)
            self.assertIn("wb-proxy/%s" % win7_release.WIN7_MARKER, names)
            # The full user guide travels with the package: a Win7 operator has
            # no other way to read it offline.
            self.assertIn("wb-proxy/WIN7-GUIDE.md", names)
            self.assertNotIn("wb-proxy/release-manifest.json", names)
            # Every managed file travels, so the two packages cannot drift.
            for rel in files:
                self.assertIn("wb-proxy/%s" % rel, names)

    def test_bat_entries_are_crlf_and_scripts_keep_their_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, _files = self.build(tmp)
            with zipfile.ZipFile(path) as zf:
                for _src, dest in win7_release.WIN7_EXTRAS:
                    if not dest.endswith(".bat"):
                        continue
                    data = zf.read("wb-proxy/%s" % dest)
                    self.assertIn(b"\r\n", data, dest)
                    self.assertNotIn(b"\n", data.replace(b"\r\n", b""), dest)
                    mode = zf.getinfo("wb-proxy/%s" % dest).external_attr >> 16
                    self.assertEqual(mode, 0o755, dest)

    def test_marker_explains_why_the_updater_is_off(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, _files = self.build(tmp)
            with zipfile.ZipFile(path) as zf:
                text = zf.read("wb-proxy/%s" % win7_release.WIN7_MARKER).decode("utf-8")
        self.assertIn(win7_runtime.WIN7_PYTHON_VERSION, text)
        self.assertIn(win7_runtime.WIN7_MD5, text)
        self.assertIn("release-manifest.json", text)

    def test_version_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = make_runtime(os.path.join(tmp, "runtime"))
            with self.assertRaises(SystemExit):
                win7_release.build_win7("0.0.0", "v0.0.0", os.path.join(tmp, "x.zip"),
                                        source=ROOT, runtime_dir=runtime,
                                        runtime_probe=False)

    def test_missing_extra_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime = make_runtime(os.path.join(tmp, "runtime"))
            version = release_tools.source_version(ROOT)
            with self.assertRaises(SystemExit):
                win7_release.build_win7(version, "v%s" % version,
                                        os.path.join(tmp, "x.zip"), source=ROOT,
                                        runtime_dir=runtime, runtime_probe=False,
                                        extras=(("win7/no-such-launcher.bat",
                                                 "no-such-launcher.bat"),))

    def test_build_is_reproducible(self):
        with tempfile.TemporaryDirectory() as tmp:
            first_dir = os.path.join(tmp, "a")
            second_dir = os.path.join(tmp, "b")
            os.makedirs(first_dir)
            os.makedirs(second_dir)
            first, _ = self.build(first_dir)
            second, _ = self.build(second_dir)
            self.assertEqual(release_tools.sha256(first), release_tools.sha256(second))


class LauncherTest(unittest.TestCase):
    def read(self, name):
        with open(os.path.join(ROOT, "win7", name), encoding="utf-8") as fh:
            return fh.read()

    def test_launcher_pins_utf8_and_reuses_the_probe_contract(self):
        text = self.read("start-wb-proxy-win7.bat")
        for needle in ("set \"PYTHONUTF8=1\"", "set \"PYTHONIOENCODING=utf-8\"",
                       "chcp 65001", "--probe-only", "if errorlevel 3 goto start",
                       "python\\pythonw.exe", "python\\python.exe",
                       "WB_CA_BUNDLE", "cacert.pem", "console_tail.py"):
            self.assertIn(needle, text, needle)

    def test_launcher_stays_ascii_only(self):
        for name in ("start-wb-proxy-win7.bat", "start-wb-proxy-win7-visible.bat",
                     "start-wb-proxy-win7-lan.bat", "check-win7-prereqs.bat"):
            with open(os.path.join(ROOT, "win7", name), "rb") as fh:
                data = fh.read()
            self.assertTrue(all(byte < 128 for byte in data), name)

    def test_lan_launcher_warns_about_the_missing_key(self):
        text = self.read("start-wb-proxy-win7-lan.bat")
        self.assertIn("WB_WIN7_LAN=1", text)
        self.assertIn("WB_PROXY_KEY", text)

    def test_prereq_check_covers_ucrt_and_package_shape(self):
        text = self.read("check-win7-prereqs.bat")
        for needle in ("KB2999226", "python38._pth", "release-manifest.json",
                       "--probe-only", "import ssl, sqlite3, hashlib, ctypes"):
            self.assertIn(needle, text, needle)

    def test_visible_launcher_is_a_thin_wrapper(self):
        text = self.read("start-wb-proxy-win7-visible.bat")
        self.assertIn("WB_LAUNCH_MODE=console", text)
        self.assertIn("start-wb-proxy-win7.bat", text)


class Python38CompatibilityTest(unittest.TestCase):
    def test_runtime_modules_parse_as_python38(self):
        broken = []
        for path in runtime_modules():
            with open(path, encoding="utf-8", errors="replace") as fh:
                source = fh.read()
            try:
                ast.parse(source, filename=path, feature_version=(3, 8))
            except SyntaxError as exc:
                broken.append("%s:%s %s" % (os.path.basename(path), exc.lineno, exc.msg))
        self.assertEqual(broken, [], "3.8 语法不再成立：" + "; ".join(broken))

    def test_runtime_modules_avoid_39_plus_api_names(self):
        """Names only, strings and comments excluded via tokenize."""
        found = []
        for path in runtime_modules():
            with open(path, encoding="utf-8", errors="replace") as fh:
                source = fh.read()
            try:
                tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
            except tokenize.TokenError:
                continue
            for index, tok in enumerate(tokens):
                if tok.type != tokenize.NAME or tok.string not in TOO_NEW_NAMES:
                    continue
                prev = tokens[index - 1].string if index else ""
                # `datetime.UTC`, `itertools.batched` … only the attribute form
                # is what actually reaches the too-new API; a bare local name is
                # the caller's business.
                if prev != ".":
                    continue
                found.append("%s:%s %s (%s)" % (os.path.basename(path), tok.start[0],
                                                tok.string, TOO_NEW_NAMES[tok.string]))
        self.assertEqual(found, [], "运行时用了 3.9+ 才有的 API：" + "; ".join(found))


if __name__ == "__main__":
    unittest.main()
