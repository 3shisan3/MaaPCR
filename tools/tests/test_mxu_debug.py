import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import build_and_install as b


class MxuDebugTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = self.root = Path(temp.name)
        patches = patch.multiple(b, ROOT=root, BUILD=root / "build", INSTALL=None, INSTALL_MXU=None, INSTALL_CLI=None)
        patches.start()
        self.addCleanup(patches.stop)
        self.mxu_root = root / "third_party" / "MXU"
        self.dst = b.portable_target("v1.2")

    def put(self, name, text="fixture"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def debug_exe(self, text="debug-binary"):
        return self.put(f"third_party/MXU/src-tauri/target/debug/{b.mxu_exe_name()}", text)

    def make_portable_fixture(self):
        self.put("third_party/MXU/package.json", "{}")
        for name in (
            "assets/logo.png",
            "LICENSE",
            "docs/QUICKSTART.md",
            "third_party/MXU/LICENSE",
            "third_party/MaaFramework/LICENSE.md",
            "build/cpp-agent/Release/cpp-agent.exe",
            "deps/share/MaaAgentBinary/LICENSE",
            "deps/share/MaaAgentBinary/maatouch/universal/maatouch",
        ):
            self.put(name)
        for name in b.CONFIG_FILES:
            self.put("config/" + name)
        for name in b.PORTABLE_DLLS:
            self.put(f"deps/bin/{name}.dll")
        for name in ("det.onnx", "rec.onnx", "keys.txt"):
            self.put("assets/resource/model/ocr/" + name)
        self.put("assets/interface.json", json.dumps({
            "import": ["tasks/a.json"],
            "agent": [{"child_exec": "agent/cpp-agent"}],
        }))
        self.put("assets/tasks/a.json", json.dumps({"A": {"action": "Click"}}))

    def portable_argv(self, *extra):
        return ["build", "--portable", "--debug-mxu", "--skip-build", "--version", "v1.2", *extra]

    def assert_no_install_touched(self):
        for name in ("install", "install-cli"):
            self.assertFalse((self.root / name).exists())

    def test_build_debug_uses_debug_command_and_target(self):
        self.put("third_party/MXU/package.json", "{}")
        debug_exe = self.debug_exe()
        self.put(f"third_party/MXU/src-tauri/target/release/{b.mxu_exe_name()}", "release-binary")
        with patch.object(b.shutil, "which", return_value="tool"), patch.object(b, "run") as run:
            result = b.build_mxu_from_source("Debug")
        self.assertEqual(result, debug_exe)
        commands = [c.args[0] for c in run.call_args_list]
        self.assertIn(["pnpm", "tauri", "build", "--debug", "--no-bundle"], commands)
        self.assertNotIn(["pnpm", "tauri", "build"], commands)
        self.assertTrue(all(c.kwargs.get("cwd") == self.mxu_root for c in run.call_args_list))

    def test_build_debug_missing_artifact_fails_without_release_fallback(self):
        self.put("third_party/MXU/package.json", "{}")
        self.put(f"third_party/MXU/src-tauri/target/release/{b.mxu_exe_name()}", "release-binary")
        with patch.object(b.shutil, "which", return_value="tool"), patch.object(b, "run") as run:
            with self.assertRaises(FileNotFoundError):
                b.build_mxu_from_source("Debug")
        commands = [c.args[0] for c in run.call_args_list]
        self.assertIn(["pnpm", "tauri", "build", "--debug", "--no-bundle"], commands)
        self.assertNotIn(["pnpm", "tauri", "build"], commands)

    def test_debug_mxu_requires_portable(self):
        with patch("sys.argv", ["build", "--debug-mxu"]), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                b.main()

    def test_debug_mxu_conflicts(self):
        conflicts = (
            ["--mxu-install", str(self.root / "mxu.exe")],
            ["--download-mxu"],
            ["--build-mxu"],
            ["--skip-mxu"],
        )
        for extra in conflicts:
            with self.subTest(extra=extra):
                argv = ["build", "--portable", "--debug-mxu", *extra]
                with patch("sys.argv", argv), \
                        contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit):
                        b.main()

    @unittest.skipUnless(b.os.name == "nt", "Windows layout")
    def test_portable_debug_mxu_uses_only_debug_build(self):
        self.make_portable_fixture()
        self.debug_exe()
        self.put(f"third_party/MXU/src-tauri/target/release/{b.mxu_exe_name()}", "release-package")
        self.put("deps/mxu/mxu.exe", "old-deps-package")
        self.put("install-mxu/MaaPCR.exe", "old-install-package")
        with patch("sys.argv", self.portable_argv()), \
                patch.object(b, "detect_mxu_release_asset", return_value=("MXU-win-x86_64-", ".zip")), \
                patch.object(b.shutil, "which", return_value="tool"), \
                patch.object(b, "run") as run, \
                patch.object(b, "detect_deps_mxu", side_effect=AssertionError("old deps package must not be used")), \
                patch.object(b, "download_mxu_release", side_effect=AssertionError("download fallback must not run")), \
                contextlib.redirect_stdout(io.StringIO()):
            b.main()
        commands = [c.args[0] for c in run.call_args_list]
        self.assertIn(["pnpm", "tauri", "build", "--debug", "--no-bundle"], commands)
        self.assertNotIn(["pnpm", "tauri", "build"], commands)
        self.assertTrue(all(c.kwargs.get("cwd") == self.mxu_root for c in run.call_args_list))
        self.assertEqual((self.dst / "MaaPCR.exe").read_text(encoding="utf-8"), "debug-binary")
        self.assertTrue(Path(f"{self.dst}.zip").is_file())
        self.assertEqual((self.root / "install-mxu/MaaPCR.exe").read_text(encoding="utf-8"), "old-install-package")
        self.assertEqual((self.root / "deps/mxu/mxu.exe").read_text(encoding="utf-8"), "old-deps-package")
        self.assert_no_install_touched()

    @unittest.skipUnless(b.os.name == "nt", "Windows layout")
    def test_portable_debug_missing_toolchain_terminates_without_fallback(self):
        self.make_portable_fixture()
        self.debug_exe()
        with patch("sys.argv", self.portable_argv()), \
                patch.object(b.shutil, "which", return_value=None), \
                patch.object(b, "run") as run, \
                patch.object(b, "download_mxu_release", side_effect=AssertionError("download fallback must not run")), \
                patch.object(b, "detect_deps_mxu", side_effect=AssertionError("old deps package must not be used")), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                b.main()
        run.assert_not_called()
        self.assertFalse(self.dst.exists())
        self.assertFalse(Path(f"{self.dst}.zip").exists())
        self.assertFalse((self.root / "install-mxu").exists())
        self.assert_no_install_touched()

    @unittest.skipUnless(b.os.name == "nt", "Windows layout")
    def test_portable_debug_missing_artifact_terminates_without_fallback(self):
        self.make_portable_fixture()
        self.put(f"third_party/MXU/src-tauri/target/release/{b.mxu_exe_name()}", "release-package")
        self.put("deps/mxu/mxu.exe", "old-deps-package")
        with patch("sys.argv", self.portable_argv()), \
                patch.object(b, "detect_mxu_release_asset", return_value=("MXU-win-x86_64-", ".zip")), \
                patch.object(b.shutil, "which", return_value="tool"), \
                patch.object(b, "run") as run, \
                patch.object(b, "download_mxu_release", side_effect=AssertionError("download fallback must not run")), \
                patch.object(b, "detect_deps_mxu", side_effect=AssertionError("old deps package must not be used")), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(FileNotFoundError):
                b.main()
        commands = [c.args[0] for c in run.call_args_list]
        self.assertIn(["pnpm", "tauri", "build", "--debug", "--no-bundle"], commands)
        self.assertNotIn(["pnpm", "tauri", "build"], commands)
        self.assertFalse(self.dst.exists())
        self.assertFalse(Path(f"{self.dst}.zip").exists())
        self.assertFalse((self.root / "install-mxu").exists())
        self.assert_no_install_touched()


if __name__ == "__main__":
    unittest.main()
