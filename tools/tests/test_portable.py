import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from tools import build_and_install as b


class PortableTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = self.root = Path(temp.name)
        patches = patch.multiple(b, ROOT=root, BUILD=root / "build", INSTALL=None, INSTALL_MXU=None, INSTALL_CLI=None)
        patches.start()
        self.addCleanup(patches.stop)
        self.dst = b.portable_target("v1.2")

    def put(self, name, text="fixture"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_version(self):
        for version in ("", "../x", r"x\y", "x:y", "..", "a/b"):
            with self.assertRaises(ValueError):
                b.portable_target(version)

    def test_conflicts(self):
        self.dst.mkdir(parents=True)
        with self.assertRaises(FileExistsError):
            b.portable_target("v1.2")
        self.dst.rmdir()
        self.put(str(self.dst) + ".zip")
        with self.assertRaises(FileExistsError):
            b.portable_target("v1.2")

    @unittest.skipUnless(b.os.name == "nt", "Windows layout")
    def test_isolated_layout(self):
        for name in ("assets/logo.png", "LICENSE", "docs/QUICKSTART.md", "third_party/MXU/LICENSE",
                     "third_party/MaaFramework/LICENSE.md", "build/cpp-agent/Release/cpp-agent.exe",
                     "deps/share/MaaAgentBinary/LICENSE", "deps/share/MaaAgentBinary/maatouch/universal/maatouch",
                     "config/accounts/local.json", "deps/bin/msvc-debug/test.dll", "deps/bin/tool.exe",
                     "agent/python-tools/test.py"):
            self.put(name)
        for name in b.CONFIG_FILES:
            self.put("config/" + name)
        for name in b.PORTABLE_DLLS:
            self.put(f"deps/bin/{name}.dll")
        for name in ("det.onnx", "rec.onnx", "keys.txt"):
            self.put("assets/resource/model/ocr/" + name)
        self.put("assets/interface.json", json.dumps({
            "import": ["tasks/a.json"], "agent": [{"child_exec": "agent/cpp-agent"}]
        }))
        self.put("assets/tasks/a.json", json.dumps({"A": {"action": "Click"}}))
        argv = ["build", "--portable", "--skip-build", "--version", "v1.2", "--mxu-install", str(self.root / "client.exe")]
        with patch("sys.argv", argv):
            with self.assertRaises(FileNotFoundError):
                b.main()
            self.assertFalse(self.dst.exists())
            self.put("client.exe")
            b.main()
        with zipfile.ZipFile(f"{self.dst}.zip") as archive:
            names = archive.namelist()
            self.assertIn(self.dst.name + "/MaaPCR.exe", names)
            pi = json.loads(archive.read(self.dst.name + "/interface.json"))
            self.assertEqual(pi["agent"][0]["child_exec"], "maafw/cpp-agent.exe")
            self.assertIn(self.dst.name + "/maafw/cpp-agent.exe", names)
            self.assertIn(self.dst.name + "/maafw/plugins/", names)
            self.assertIn(self.dst.name + "/third_party/MaaFramework/LICENSE", names)
            self.assertFalse(any("local.json" in n or "test." in n or "tool.exe" in n for n in names))
        regular = self.root / "regular"
        regular.mkdir()
        b.copy_common_project_files(regular)
        self.assertFalse((regular / "config/accounts/local.json").exists())
