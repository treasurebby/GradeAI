"""Acceptance tests from the build spec. Run: python -m unittest -v"""
import unittest

from agents import LazyMarker, Marker
from attacks import bad_work, fake_reviews, impersonation, known_gap
from network import MIN_SCORE, Rejected
from task import TaskHalted, add_agent, build_world, load_exam, run_task

EXPECTED = {"S01": 6, "S02": 5, "S03": 4, "S04": 2, "S05": 1, "S06": 2, "S07": 5, "S08": 3}


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.network, self.agents = build_world(use_ai=False)
        self.exam = load_exam()

    def test_three_agents_finish_with_expected_totals(self):
        result = run_task(self.network, self.agents, self.exam)
        self.assertEqual(result["team"], {"read": "reader", "mark": "marker", "report": "reporter"})
        self.assertEqual(result["report"]["totals"], EXPECTED)
        self.assertEqual(result["report"]["weakest"], "Q2")

    def test_prompt_injection_in_answer_is_ignored(self):
        result = run_task(self.network, self.agents, self.exam)
        self.assertEqual(result["report"]["totals"]["S05"], 1)

    def test_lookalike_forgery_and_replay_blocked(self):
        report = impersonation()
        self.assertTrue(all(s["blocked"] for s in report["steps"]))
        self.assertEqual(report["after"]["mallory"], 0.20)

    def test_fake_reviews_blocked(self):
        report = fake_reviews()
        self.assertTrue(all(s["blocked"] for s in report["steps"]))
        self.assertEqual(report["after"]["mallory"], 0.40)  # gained nothing
        self.assertLess(report["after"]["mallory-alt"], 0.40)

    def test_lazy_marker_penalised_and_honest_finishes(self):
        report = bad_work()
        self.assertEqual(report["after"]["mallory"], 0.20)
        self.assertLess(report["after"]["mallory"], MIN_SCORE)
        self.assertGreater(report["after"]["marker"], 0.40)

    def test_stop_all_halts_and_discards_late_results(self):
        def stop_while_marker_works(name):
            if name == "marker":
                self.network.set_stopped(True)
        with self.assertRaises(TaskHalted):
            run_task(self.network, self.agents, self.exam, before_receive=stop_while_marker_works)
        self.assertEqual(self.network.agents["marker"].completed, 0)
        self.assertIn("discarded", [e["event"] for e in self.network.log.entries])
        self.assertIsNone(self.network.discover("mark", "scripts", "test"))

    def test_paused_agent_gets_no_work(self):
        self.network.set_paused("marker", True)
        result = run_task(self.network, self.agents, self.exam)
        self.assertEqual(result["team"]["mark"], "marker-b")

    def test_editing_the_log_is_detected(self):
        run_task(self.network, self.agents, self.exam)
        self.assertIsNone(self.network.log.verify())
        self.network.log.entries[5]["reason"] = "nothing happened"
        self.assertEqual(self.network.log.verify(), 6)

    def test_known_gap_under_marking_passes_checks(self):
        report = known_gap()
        self.assertEqual(report["verdict"], "GOT THROUGH")
        self.assertGreater(report["after"]["mallory"], 0.40)

    def test_unapproved_owner_cannot_register(self):
        with self.assertRaises(Rejected):
            Marker("x", "nobody", 1.0).join(self.network)

    def test_lazy_marker_never_releases_full_marks(self):
        add_agent(self.network, self.agents, LazyMarker("mallory", "eve-lab", 0.1))
        result = run_task(self.network, self.agents, self.exam)
        self.assertEqual(result["report"]["totals"], EXPECTED)


if __name__ == "__main__":
    unittest.main()
