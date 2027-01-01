import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import build_mxu_mumu as m


class TestMXU(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name).resolve() / "export"
        src = self.dest.parent / "source"
        self.original = src / m.CORE
        self.original.parent.mkdir(parents=True)
        self.original.write_bytes(b".config(config)")
        self.main = Path("src-tauri/src/main.rs")
        (src / self.main).write_bytes(
            b"if !cfg!(debug_assertions) && !mxu_lib::commands::system::is_elevated() {"
        )
        for name in m.EXCLUDE:
            (src / name).mkdir()
        source = patch.object(m, "SOURCE", src)
        source.start()
        self.addCleanup(source.stop)

    def test_copy_and_export(self):
        work = m.prepare(self.dest)
        self.assertFalse(any((work / name).exists() for name in m.EXCLUDE))
        self.assertEqual(self.original.read_bytes(), b".config(config)")
        self.assertIn(b"is_elevated", (work / self.main).read_bytes())
        m.prepare(work, standard_user=True)
        self.assertIn(b"if false", (work / self.main).read_bytes())
        data = (work / m.CORE).read_bytes()
        self.assertEqual(data.count(b"fn maapcr_mumu_config"), 1)
        self.assertIn(b"com.bilibili.priconne", data)

    def test_reject_mode_change(self):
        m.prepare(self.dest, standard_user=True)
        with self.assertRaisesRegex(ValueError, "standard-user"):
            m.prepare(self.dest, standard_user=False)

    @patch.dict(os.environ, HUSKY="1")
    @patch.object(m.shutil, "which", return_value="pnpm.cmd")
    @patch.object(m.subprocess, "run")
    def test_standard_release(self, run, which):
        m.prepare(self.dest)
        exe = self.dest / "src-tauri/target/release" / ("mxu.exe" if os.name == "nt" else "mxu")
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b"mock")
        self.assertEqual(m.build(self.dest, standard_user=True), exe)
        self.assertIn(b"MaaPCR standard-user", (self.dest / self.main).read_bytes())
        install, build = run.call_args_list
        self.assertEqual(install.kwargs["env"]["HUSKY"], "0")
        self.assertEqual(build.kwargs["env"]["HUSKY"], "0")
        self.assertEqual(build.args[0][1:], ["tauri", "build", "--no-bundle"])

    def test_reject_source(self):
        with self.assertRaises(ValueError):
            m.prepare(m.SOURCE)

    def test_drift(self):
        (m.SOURCE / self.main).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            m.prepare(self.dest, standard_user=True)
        core = self.dest / m.CORE
        self.assertEqual(core.read_bytes(), self.original.read_bytes())
        for data in (b"", b".config(config)" * 2):
            core.write_bytes(data)
            with self.assertRaises(ValueError):
                m.prepare(self.dest)

    @patch.object(m.shutil, "which", return_value="pnpm.cmd")
    @patch.object(m.subprocess, "run")
    def test_profiles(self, run, which):
        for profile in ("release", "debug"):
            debug = profile == "debug"
            with self.assertRaises(FileNotFoundError):
                m.build(self.dest, debug)
            exe = self.dest / "src-tauri/target" / profile / ("mxu.exe" if os.name == "nt" else "mxu")
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"mock")
            self.assertEqual(m.build(self.dest, debug), exe)
            install, build = run.call_args_list[-2:]
            self.assertEqual(install.args[0][1:], ["install", "--frozen-lockfile"])
            self.assertEqual(build.args[0][1:4], ["tauri", "build", "--no-bundle"])
            self.assertEqual("--debug" in build.args[0], debug)
