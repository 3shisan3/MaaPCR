import json
import unittest
from pathlib import Path

TASKS = Path(__file__).resolve().parents[2] / "assets/tasks"
GRAPH = {}
for file in ("DailyReward.json", "preset/DailyFull.json"):
    GRAPH.update(json.loads((TASKS / file).read_text(encoding="utf-8")))

GUARD = "PCRScheduleBuyMana"
ENTRY = "PCRDailyScheduleEntry"


def reachable(root):
    pending = [root]
    seen = set()
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        node = GRAPH.get(name, {})
        for key in ("next", "on_error", "interrupt"):
            pending.extend(node.get(key, []))
        pending.extend(node.get("custom_action_param", {}).get("sub", []))
    return seen


class ScheduleSafety(unittest.TestCase):
    def test_daily_paths(self):
        for root in (ENTRY, "PCRDailyRewardMain", "PCRDailyFullMain"):
            nodes = reachable(root)
            self.assertIn(GUARD, nodes, root)
            self.assertIn("PCRScheduleClaim", nodes, root)
            self.assertNotIn("PCRScheduleBuyManaConfirmGem", nodes, root)

    def test_payment_preempts_clicks_and_has_no_fallback(self):
        self.assertEqual(GRAPH[GUARD], {
            "recognition": "TemplateMatch",
            "template": ["daily/mana_buy.png", "daily/mana_buy.jz.png"],
            "action": "StopTask",
        })
        for name in reachable(ENTRY):
            node = GRAPH[name]
            self.assertFalse(node.get("on_error"), name)
            self.assertNotEqual(node.get("target"), [539, 500, 1, 1], name)
            if node.get("next"):
                self.assertEqual(node["next"][:2], [GUARD, "PCRSchedulePaymentOCR"], name)

    def test_payment_text_stops(self):
        node = GRAPH["PCRSchedulePaymentOCR"]
        self.assertEqual(node["recognition"], "OCR")
        self.assertEqual(node["action"], "StopTask")
        self.assertFalse(node.get("next"))
        self.assertTrue({"购买玛那", "購買瑪那", "宝石", "寶石"} <= set(node["expected"]))

    def test_result_buttons_wait_and_match_locally(self):
        nodes = reachable(ENTRY)
        for stage in ("DungeonSweep", "ManaAdventure", "ExpAdventure"):
            for suffix in ("Next", "Ok"):
                name = "PCRSchedule" + stage + suffix
                self.assertIn(name, nodes)
                node = GRAPH[name]
                self.assertEqual(node["recognition"], "OCR", name)
                self.assertEqual(node["roi"], [530, 600, 240, 90], name)
                self.assertNotIn("target", node, name)
                self.assertGreaterEqual(node["post_delay"], 2000, name)
                for pattern in node["expected"]:
                    self.assertTrue(pattern.startswith("^") and pattern.endswith("$"), name)


if __name__ == "__main__":
    unittest.main()
