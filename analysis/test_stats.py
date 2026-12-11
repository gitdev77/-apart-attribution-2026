"""Pipeline self-tests for analysis/stats.py.

The fixture below is a FAKE, hand-built table used only to check that the code
computes what PREREGISTRATION.md says. It is not research data, is never written
to results/, and none of its numbers may appear in the report.

Run:  python -m pytest analysis/test_stats.py
  or: python analysis/test_stats.py <scratch-output-dir>
"""
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))  # own folder only
import stats as S  # noqa: E402


def fake_handoff(n_pairs=15, seed=0, evidence_better=True):
    rng = np.random.default_rng(seed)
    rows = []
    for p in range(n_pairs):
        for regime in ("intervention", "no_intervention"):  # one of each per pair
            sid = f"s{p}{regime[:2]}"
            for cond in S.CONDITIONS:
                case = f"{sid}-{cond}"
                truth = regime
                # evidence rule: correct when it commits, abstains when evidence is thin
                if cond == "C1":
                    er = truth if rng.random() < 0.95 else "abstain"
                elif cond == "C4":
                    er = truth if rng.random() < 0.5 else "abstain"
                else:
                    er = "abstain" if not evidence_better else (
                        truth if (truth == "intervention" and rng.random() < 0.3) else "abstain")
                # timing-only: commits often, errs often; no timestamps in C3
                if cond == "C3":
                    to, ts = "abstain", np.nan
                else:
                    to = truth if rng.random() < 0.65 else (
                        "no_intervention" if truth == "intervention" else "intervention")
                    ts = rng.random()
                forced = er if er != "abstain" else to if to != "abstain" else "no_intervention"
                for mid, j, sc in [("evidence_rule", er, np.nan), ("timing_only", to, ts),
                                   ("forced", forced, np.nan), ("always_negative", "no_intervention", np.nan),
                                   ("always_abstain", "abstain", np.nan), ("gt_check", truth, np.nan)]:
                    rows.append(dict(case_id=case, session_id=sid, pair_id=f"p{p}", split="main",
                                     provenance="synthetic", label_source="scripted_simulation",
                                     condition_id=cond, reference_label=truth, judgment=j,
                                     method_id=mid, device_id="dev1", clock="virtual", review_score=sc))
    return pd.DataFrame(rows)


def test_metrics_hand_case():
    m = S.selective_metrics(["intervention", "abstain", "no_intervention", "intervention", "abstain"],
                            ["intervention", "intervention", "intervention", "unknown", "no_intervention"])
    assert (m.N, m.A, m.E, m.unknown_excluded) == (4, 2, 1, 1)
    assert m.coverage == 0.5 and m.selective_risk == 0.5 and m.abstention == 0.5
    z = S.selective_metrics(["abstain"], ["intervention"])
    assert z.selective_risk is None and z.coverage == 0.0
    e = S.selective_metrics([], [])
    assert e.coverage is None and e.selective_risk is None


def test_validate_catches_problems():
    df = fake_handoff(3)
    assert S.validate(df) == []
    bad = df.copy()
    bad.loc[0, "device_id"] = "dev2"
    bad.loc[1, "clock"] = "wall"
    bad.loc[bad.method_id == "gt_check", "judgment"] = "abstain"
    msgs = " ".join(S.validate(bad))
    assert "device_id" in msgs and "clock" in msgs and "gt_check" in msgs
    assert "missing required" in S.validate(df.drop(columns=["pair_id"]))[0]


def test_matched_coverage_uses_score():
    ref = np.array(["intervention"] * 4, dtype=object)
    ja = np.array(["intervention", "abstain", "abstain", "abstain"], dtype=object)   # A=1, 0 errors
    jb = np.array(["no_intervention", "intervention", "no_intervention", "intervention"], dtype=object)
    sb = np.array([0.1, 0.9, 0.2, 0.3])                                               # best = correct
    ra, rb, A = S.matched_risk(ja, None, jb, sb, ref)
    assert A == 1 and ra == 0.0 and rb == 0.0
    ra, rb, A = S.matched_risk(ja, None, jb, None, ref)                               # no score: expected
    assert rb == 0.5


def test_matched_coverage_ranks_by_magnitude():
    """review_score is a signed log-LR, so the most confident judgments are those with
    the largest |score|, in either direction. Ranking by raw score would keep only
    confident 'intervention' calls and drop confident negatives."""
    ref = np.array(["no_intervention", "intervention", "no_intervention", "intervention"], dtype=object)
    jb = np.array(["no_intervention", "no_intervention", "intervention", "intervention"], dtype=object)
    sb = np.array([-4.0, -0.1, 0.2, 0.3])   # correct, wrong, wrong, correct
    ja = np.array(["no_intervention", "intervention", "abstain", "abstain"], dtype=object)  # A* = 2
    ra, rb, A = S.matched_risk(ja, None, jb, sb, ref)
    assert A == 2
    assert rb == 0.0   # |score| keeps -4.0 and 0.3 (both correct); raw ranking would keep 0.3, 0.2 -> 0.5


def test_holm():
    out = S.holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": None})
    assert out["a"]["reject"] and not out["c"]["reject"] and not out["b"]["reject"]
    assert abs(out["a"]["p_holm"] - 0.03) < 1e-12 and out["d"]["p"] is None


def test_design_aid():
    assert S.min_discordant_for(0.05) == 6
    assert S.min_discordant_for(0.05 / 3) == 7


def test_permutation_null_and_alternative():
    same = fake_handoff(15, seed=1)
    w = S.wide(same, "C1")
    w["j_timing_only"], w["s_timing_only"] = w["j_evidence_rule"], np.nan
    r = S.perm_test_h1(w, n_perm=500)
    assert r["statistic"] == 0 and r["p"] > 0.9            # identical methods -> no difference
    r = S.perm_test_h1(S.wide(fake_handoff(15, seed=2), "C1"), n_perm=500)
    assert r["statistic"] < 0 and r["p"] < 0.05            # fixture built so evidence rule errs less


def test_h2_uses_only_c1_and_c4():
    """J1-R9: H2a/H2b compare C1 vs C4 only. Changing C2/C3 must not change H2."""
    df = fake_handoff(10, seed=4)
    base = S.perm_test_h2(df, n_perm=300)
    assert base["conditions"] == ["C1", "C4"]
    alt = df.copy()
    m = (alt.method_id == "evidence_rule") & alt.condition_id.isin(["C2", "C3"])
    alt.loc[m, "judgment"] = alt.loc[m, "reference_label"]          # make C2/C3 perfect
    other = S.perm_test_h2(alt, n_perm=300)
    for key in ("H2a_coverage", "H2b_risk"):
        assert base[key]["statistic"] == other[key]["statistic"]
        assert base[key]["p"] == other[key]["p"]
    assert base["H2a_coverage"]["statistic"] > 0                  # fixture: C1 coverage > C4


def test_h2b_not_testable_when_c4_has_no_definite_judgments():
    df = fake_handoff(6, seed=5)
    m = (df.method_id == "evidence_rule") & (df.condition_id == "C4")
    df.loc[m, "judgment"] = "abstain"
    r = S.perm_test_h2(df, n_perm=200)
    assert r["H2b_risk"]["p"] is None and "not testable" in r["H2b_risk"]["note"]
    assert r["H2a_coverage"]["p"] is not None
    fam = S.holm({"H1": 0.01, "H2a": r["H2a_coverage"]["p"], "H2b": r["H2b_risk"]["p"]})
    assert fam["H2b"]["note"] == "not tested" and len([k for k in fam if fam[k]["p"] is not None]) == 2


def _write_pair(tmp, df, sha_override=None, config="cfg-1.2", k=12, crlf=False):
    import hashlib, json
    path = Path(tmp) / "h.csv"
    df.to_csv(path, index=False, lineterminator="\r\n" if crlf else "\n")
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    man = dict(sha256=sha_override or sha, config=config, status="PILOT",
               conditions={"C4": f"first k={k} events of the C1 stream"})
    mpath = Path(tmp) / "manifest.json"
    mpath.write_text(json.dumps(man))
    return path, mpath, sha


def test_manifest_check(tmp_path):
    df = fake_handoff(2)
    h, m, _ = _write_pair(tmp_path, df)
    assert S.check_manifest(h, m)[0] == []
    h, m, _ = _write_pair(tmp_path, df, config="cfg-1.1", k=5)
    msgs = " ".join(S.check_manifest(h, m)[0])
    assert "cfg-1.1" in msgs and "k = 5" in msgs
    # manifest hash taken from an LF file, local copy rewritten to CRLF -> flagged as line-ending issue
    _, _, lf_sha = _write_pair(tmp_path, df)
    h, m, _ = _write_pair(tmp_path, df, sha_override=lf_sha, crlf=True)
    msgs = S.check_manifest(h, m)[0]
    assert len(msgs) == 1 and "line-ending" in msgs[0]


def test_end_to_end(tmp_path):
    """tmp_path: pytest's built-in temporary directory (a pathlib.Path)."""
    out_dir = Path(tmp_path)
    df = fake_handoff(15, seed=3)
    path = Path(out_dir) / "FAKE_fixture.csv"
    df.to_csv(path, index=False)
    import hashlib, json
    man = Path(out_dir) / "FAKE_manifest.json"
    man.write_text(json.dumps(dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                                   config="cfg-1.2", status="PILOT",
                                   conditions={"C4": "first k=12 events"})))
    rep = S.run(str(path), "FAKE-fixture", out=str(Path(out_dir) / "results_FAKE"), manifest=str(man))
    assert rep["acceptance_issues"] == []
    assert rep["settings"]["h2_conditions"] == ["C1", "C4"]
    assert rep["settings"]["holm_family"] == ["H1", "H2a", "H2b"]
    assert set(rep["descriptive_structural_zero"]) == {"C2", "C3"}
    assert set(rep["holm"]) == {"H1", "H2a", "H2b"}
    assert (Path(out_dir) / "results_FAKE" / "fig_coverage_risk.png").exists()
    t = pd.read_csv(Path(out_dir) / "results_FAKE" / "table_metrics.csv")
    gt = t[t.method == "gt_check"]
    assert (gt.selective_risk == 0).all()
    ab = t[t.method == "always_abstain"]
    assert (ab.coverage == 0).all() and ab.selective_risk.isna().all()


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
    S.N_PERM, S.N_BOOT = 1000, 500  # speed for the self-test only
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(Path(out)) if name in ("test_end_to_end", "test_manifest_check") else fn()
            print("PASS", name)
    print("all tests passed; fake outputs in", out)
