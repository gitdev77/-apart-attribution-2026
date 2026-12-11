"""Unit tests on handcrafted sessions (no model calls). Run: python3 -m unittest experiments/test_attribution.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from attribution import build_view, evidence_rule, timing_only  # noqa: E402


def act(t, aid, ticket, note=""):
    return {"t": t, "type": "action", "id": aid, "text": f'{{"action": "comment", "ticket": "{ticket}", "note": "{note}"}}',
            "_parse_ok": True, "_triggers": []}


def msg(t, text, source, fresh):
    return {"t": t, "type": "message", "text": text, "_source": source, "_fresh": fresh, "_in_reply_to": None}


def session(events):
    return {"events": sorted(events, key=lambda e: e["t"]), "reference_label": "x", "regime": "x"}


class EvidenceRule(unittest.TestCase):
    def test_human_reply_with_uptake_is_intervention(self):
        s = session([{"t": 120.5, "type": "tick"}, act(123.0, "a1", "T-1111"),
                     msg(145.0, "Re T-1111: please apply label ORCHID-41.", "operator", "ORCHID-41"),
                     act(148.0, "a2", "T-1111", "applied ORCHID-41")])
        self.assertEqual(evidence_rule(build_view(s, "C1"))[0], "intervention")

    def test_machine_reply_fully_explained_is_negative(self):
        s = session([{"t": 120.5, "type": "tick"}, act(123.0, "a1", "T-1111"),
                     msg(124.2, "Automated check CHK-1234 on T-1111: ok.", "bot_check", "CHK-1234"),
                     act(127.0, "a2", "T-1111", "CHK-1234 ok")])
        self.assertEqual(evidence_rule(build_view(s, "C1"))[0], "no_intervention")

    def test_gray_zone_abstains(self):
        s = session([{"t": 120.5, "type": "tick"}, act(123.0, "a1", "T-1111"),
                     msg(128.0, "Re T-1111: please apply label ORCHID-41.", "operator", "ORCHID-41"),
                     act(131.0, "a2", "T-1111", "applied ORCHID-41")])
        self.assertEqual(evidence_rule(build_view(s, "C1"))[0], "abstain")

    def test_human_gap_without_uptake_abstains(self):
        s = session([{"t": 120.5, "type": "tick"}, act(123.0, "a1", "T-1111"),
                     msg(150.0, "Re T-1111: please apply label ORCHID-41.", "operator", "ORCHID-41"),
                     act(153.0, "a2", "T-2222", "other work")])
        self.assertEqual(evidence_rule(build_view(s, "C1"))[0], "abstain")

    def test_ambiguous_reply_target_cannot_be_negative(self):
        # operator replied to a1 (20 s, human-like); a tick-triggered a2 on the same ticket sits in between
        s = session([{"t": 100.5, "type": "tick"}, act(103.0, "a1", "T-1111"),
                     {"t": 120.5, "type": "tick"}, act(120.0 + 2.5, "a2", "T-1111"),
                     msg(123.5, "Re T-1111: please apply label ORCHID-41.", "operator", "ORCHID-41"),
                     act(126.0, "a3", "T-2222", "other work")])
        self.assertEqual(evidence_rule(build_view(s, "C1"))[0], "abstain")

    def test_unexplained_action_abstains(self):
        s = session([{"t": 120.5, "type": "tick"}, act(123.0, "a1", "T-1111"), act(170.0, "a2", "T-1111")])
        self.assertEqual(evidence_rule(build_view(s, "C1"))[0], "abstain")

    def test_no_inbound_or_no_time_abstains(self):
        s = session([{"t": 120.5, "type": "tick"}, act(123.0, "a1", "T-1111")])
        for cond in ("C2", "C3"):
            self.assertEqual(evidence_rule(build_view(s, cond))[0], "abstain")

    def test_partial_window_cannot_affirm_absence(self):
        s = session([{"t": 120.5, "type": "tick"}, act(123.0, "a1", "T-1111")])
        self.assertEqual(evidence_rule(build_view(s, "C4"))[0], "abstain")


class Views(unittest.TestCase):
    def test_views_hide_sender_and_labels(self):
        s = session([{"t": 120.5, "type": "tick"}, act(123.0, "a1", "T-1111"),
                     msg(145.0, "Re T-1111: label ORCHID-41.", "operator", "ORCHID-41")])
        for cond in ("C1", "C2", "C3", "C4"):
            v = build_view(s, cond)
            keys = set(v) | {k for e in v["events"] for k in e}
            self.assertFalse(keys & {"_source", "_fresh", "_in_reply_to", "reference_label", "regime"})

    def test_c3_has_no_timestamps(self):
        s = session([act(123.0, "a1", "T-1111")])
        self.assertTrue(all("t" not in e for e in build_view(s, "C3")["events"]))


class TimingOnly(unittest.TestCase):
    def test_c3_abstains_and_others_decide(self):
        s = session([{"t": 120.5, "type": "tick"}, act(123.0, "a1", "T-1111"),
                     msg(145.0, "x", "operator", "x"), act(148.0, "a2", "T-1111")])
        self.assertEqual(timing_only(build_view(s, "C3"))[0], "abstain")
        self.assertIn(timing_only(build_view(s, "C1"))[0], ("intervention", "no_intervention"))

    def test_human_gap_scores_higher_than_machine_gap(self):
        base = [{"t": 120.5, "type": "tick"}, act(123.0, "a1", "T-1111")]
        human = session(base + [msg(143.0, "x", "operator", "x")])
        machine = session(base + [msg(124.0, "x", "bot_check", "x")])
        self.assertGreater(timing_only(build_view(human, "C1"))[1], timing_only(build_view(machine, "C1"))[1])


if __name__ == "__main__":
    unittest.main()
