import json
import unittest
from pathlib import Path


TASKS = Path(__file__).resolve().parents[2] / "assets/tasks"


def load(name):
    return json.loads((TASKS / name).read_text(encoding="utf-8-sig"))


class FirstRunTests(unittest.TestCase):
    def test_new_profile_only_selects_check_home(self):
        interface = load("../interface.json")
        tasks = list(interface.get("task", []))
        for fragment in interface["import"]:
            tasks.extend(load("../" + fragment).get("task", []))
        self.assertEqual([task["name"] for task in tasks if task.get("default_check")], ["CheckHome"])

    def test_check_home_only_recognizes(self):
        startup = load("Startup.json")
        task = next(t for t in startup["task"] if t["name"] == "CheckHome")
        entry = startup[task["entry"]]
        self.assertEqual(entry["next"], ["PCRHomeConfirm"])
        confirm = startup["PCRHomeConfirm"]
        self.assertEqual(confirm["recognition"], "TemplateMatch")
        self.assertFalse(confirm.get("next"))
        for node in (entry, confirm):
            self.assertEqual(node["action"], "DoNothing")
            self.assertFalse(node.get("on_error"))

    def test_stamina_purchase_is_opt_in(self):
        stamina = load("BuyStamina.json")["task"][0]
        daily = load("preset/DailyFull.json")
        self.assertFalse(stamina.get("default_check"))
        self.assertFalse(daily["task"][0].get("default_check"))
        chain = daily["PCRDailyFullMain"]["custom_action_param"]["sub"]
        self.assertNotIn(stamina["entry"], chain)
