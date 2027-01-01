import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools import run_task as cli


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.fw, self.ac, self.tk = Mock(), Mock(), Mock()
        self.fw.MaaResourceWait.return_value = 3000
        self.fw.MaaStringListBufferSize.return_value = 1
        self.fw.MaaStringBufferGet.return_value = b"entry"
        self.tasks = {"task": {"entry": "entry"}}
        for p in (patch.object(cli.ctypes, "CDLL", side_effect=[self.fw, self.ac, self.tk]),
                  patch.object(cli, "load_interface_tasks", return_value=self.tasks),
                  patch.object(cli, "find_adb", side_effect=AssertionError)):
            p.start()
            self.addCleanup(p.stop)

    def check(self, *flags):
        args = ["cli", "--install", str(self.root), "--log-dir", str(self.root), "--check", *flags]
        with patch.object(sys, "argv", args), patch.object(cli.subprocess, "Popen") as proc:
            result = cli.main()
        self.tk.MaaToolkitAdbDeviceFind.assert_not_called()
        self.fw.MaaAdbControllerCreate.assert_not_called()
        self.fw.MaaResourceDestroy.assert_called_once()
        return result, proc

    def test_flat_agent(self):
        result, proc = self.check()
        self.assertEqual(result, 0)
        self.ac.MaaAgentClientConnect.assert_called_once()
        self.assertTrue(proc.call_args.kwargs["env"]["PATH"].startswith(str(self.root)))
        proc.return_value.wait.assert_called_once()

    def test_mxu_uses_original_environment(self):
        runtime = self.root / "maafw"
        runtime.mkdir()
        (runtime / "MaaFramework.dll").touch()
        (runtime / "cpp-agent.exe").touch()
        result, proc = self.check()
        self.assertEqual(result, 0)
        self.assertIsNone(proc.call_args.kwargs["env"])
        self.assertEqual(Path(proc.call_args.args[0][0]), runtime / "cpp-agent.exe")

    def test_nested_no_agent(self):
        runtime = self.root / "maafw"
        runtime.mkdir()
        (runtime / "MaaFramework.dll").touch()
        with patch.object(cli.ctypes, "CDLL", side_effect=[self.fw, self.ac, self.tk]) as load:
            result, proc = self.check("--no-agent")
        self.assertEqual(result, 0)
        self.assertEqual(Path(load.call_args.args[0]).parent, runtime)
        proc.assert_not_called()

    def test_missing_entry(self):
        self.tasks["task"]["entry"] = "missing"
        result, proc = self.check()
        self.assertNotEqual(result, 0)
        proc.assert_not_called()

    def test_connection_failure(self):
        self.ac.MaaAgentClientConnect.return_value = False
        result, proc = self.check()
        self.assertNotEqual(result, 0)
        self.ac.MaaAgentClientDestroy.assert_called_once()
        proc.return_value.wait.assert_called_once()

    def test_multiple_devices(self):
        session = cli.MaaSession(self.root, "adb", None, self.root)
        self.addCleanup(session.close)
        self.tk.MaaToolkitAdbDeviceListSize.return_value = 2
        with self.assertRaisesRegex(RuntimeError, "--address"):
            session._prepare_device()
        self.tk.MaaToolkitAdbDeviceGetAddress.side_effect = [b"a", b"b", b"a", b"b"]
        self.tk.MaaToolkitAdbDeviceGetConfig.return_value = b'{"extras":{"mumu":{"enable":true,"index":4}}}'
        self.assertIsNone(session._discover_device("other"))
        session.address = "b"
        session._prepare_device(0)
        self.assertEqual(json.loads(session.config_json)["extras"]["mumu"],
                         {"enable": True, "index": 4, "display_id": 0})
