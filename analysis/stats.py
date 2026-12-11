"""Pre-registered analysis for the v2.1 protocol (Medha, analysis branch).

Implements DATA_CONTRACT.md 2.1 sections 4-5 and PREREGISTRATION.md:
acceptance checks, coverage / selective risk / abstention, matched-coverage
comparison, session-level permutation tests, cluster-bootstrap 95% CIs and
Holm correction.

It never edits the raw handoff: inputs are read-only and every derived number
is written under results/. Requires only numpy, pandas, scipy, matplotlib.

Usage:
    python analysis/stats.py <handoff.csv> <manifest-version> --manifest <manifest.json> [--out results/] [--split main]
"""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass, asdict
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sps

# ---------------------------------------------------------------- contract 2.1
REQUIRED = [
    "case_id", "session_id", "pair_id", "split", "provenance", "label_source",
    "condition_id", "reference_label", "judgment", "method_id", "device_id", "clock",
]
ALLOWED = {
    "split": {"pilot", "main"},
    "provenance": {"synthetic", "authorized_documented"},
    "label_source": {"scripted_simulation", "teammate_operator"},
    "condition_id": {"C1", "C2", "C3", "C4"},
    "reference_label": {"intervention", "no_intervention", "unknown"},
    "judgment": {"intervention", "no_intervention", "abstain"},
    "method_id": {"evidence_rule", "timing_only", "random_matched", "forced",
                  "always_negative", "always_abstain", "gt_check"},
    "clock": {"virtual"},
}
CONDITIONS = ["C1", "C2", "C3", "C4"]
PRIMARY_CONDITION = "C1"          # H1 is tested on the full record (PREREGISTRATION §3)
H2_CONDITIONS = ("C1", "C4")      # J1-R9: H2a/H2b on C1 vs C4 only; C2/C3 descriptive
STRUCTURAL_ZERO = ("C2", "C3")    # evidence-rule coverage is 0 by construction (J1-R6)
EXPECTED_CONFIG = "cfg-1.2"       # J1-R7/J1-R9
EXPECTED_C4_K = 12                # J1-R6 value, agreed for the main split (record in DECISIONS.md)
ALPHA = 0.05
N_PERM = 10_000
N_BOOT = 5_000
SEED = 20261211                   # fixed before any data were seen


# ---------------------------------------------------------------- acceptance
def validate(df: pd.DataFrame) -> list[str]:
    """Return a list of contract violations (empty list = accepted)."""
    issues: list[str] = []
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        return [f"missing required columns: {missing}"]
    for col, allowed in ALLOWED.items():
        bad = set(df[col].dropna().unique()) - allowed
        if bad:
            issues.append(f"{col}: invalid values {sorted(bad)}")
    nulls = df[REQUIRED].isna().sum()
    for col, n in nulls[nulls > 0].items():
        issues.append(f"{col}: {n} missing values")
    dup = df.duplicated(["case_id", "method_id"]).sum()
    if dup:
        issues.append(f"{dup} duplicated (case_id, method_id) rows")
    if df["device_id"].nunique() != 1:
        issues.append(f"device_id not unique: {sorted(df['device_id'].unique())} (C7)")
    if df["split"].nunique() > 1:
        issues.append("pilot and main rows mixed in one file; analyse each split separately")
    # a session belongs to exactly one pair, and its reference label is fixed
    if (df.groupby("session_id")["pair_id"].nunique() > 1).any():
        issues.append("some session_id map to more than one pair_id")
    if (df.groupby("session_id")["reference_label"].nunique() > 1).any():
        issues.append("reference_label differs across rows of the same session")
    # one case = one (session, condition) record view
    if (df.groupby("case_id")[["session_id", "condition_id"]].nunique() > 1).any().any():
        issues.append("a case_id maps to more than one session/condition")
    # every method evaluated on the same sessions within each condition
    for cond, g in df.groupby("condition_id"):
        sets = g.groupby("method_id")["session_id"].apply(frozenset)
        if sets.nunique() > 1:
            issues.append(f"{cond}: methods were evaluated on different session sets")
    # sanity: the ground-truth check must never be wrong
    gt = df[(df.method_id == "gt_check") & (df.reference_label != "unknown")]
    if len(gt) and (gt.judgment != gt.reference_label).any():
        issues.append("gt_check disagrees with reference_label: scoring join is broken")
    return issues


# ---------------------------------------------------------------- metrics
@dataclass
class Metrics:
    N: int
    A: int
    E: int
    unknown_excluded: int
    coverage: float | None
    selective_risk: float | None
    abstention: float | None


def _safe(num, den):
    return None if den == 0 else num / den


def selective_metrics(judgment, reference) -> Metrics:
    """Contract §5. Unknown reference labels are excluded from N; abstain is never correct."""
    j = np.asarray(judgment, dtype=object)
    r = np.asarray(reference, dtype=object)
    unknown = int((r == "unknown").sum())
    keep = r != "unknown"
    j, r = j[keep], r[keep]
    N = len(j)
    definite = j != "abstain"
    A = int(definite.sum())
    E = int((definite & (j != r)).sum())
    return Metrics(N, A, E, unknown, _safe(A, N), _safe(E, A), _safe(N - A, N))


def wide(df: pd.DataFrame, condition: str) -> pd.DataFrame:
    """One row per labelled session for a condition; columns judgment/score per method."""
    g = df[(df.condition_id == condition) & (df.reference_label != "unknown")]
    j = g.pivot(index="session_id", columns="method_id", values="judgment")
    out = j.add_prefix("j_")
    if "review_score" in g.columns:
        s = g.pivot(index="session_id", columns="method_id", values="review_score")
        out = out.join(s.add_prefix("s_"))
    meta = g.drop_duplicates("session_id").set_index("session_id")[["pair_id", "reference_label"]]
    return meta.join(out)


# ---------------------------------------------------------------- matched coverage
def matched_risk(j_a, s_a, j_b, s_b, ref) -> tuple[float | None, float | None, int]:
    """Selective risk of A and B at matched coverage (PREREGISTRATION §4).

    The method with more definite judgments is reduced to the other's count A*.
    If it has a pre-defined review_score, it keeps its A* most confident definite
    judgments, ranked by |review_score| (ties broken by a fixed-seed order).
    review_score is a signed log likelihood ratio (J1-R6: > 0 favours intervention,
    < 0 favours no_intervention), so confidence in either direction is its magnitude. Otherwise it is reduced by
    uniform random abstention, whose expected selective risk equals its
    unreduced selective risk exactly (hypergeometric mean), so that value is used.
    Returns (risk_a, risk_b, A*). Risk is None when A* == 0.
    """
    def reduce(j, s, target):
        definite = j != "abstain"
        wrong = definite & (j != ref)
        A = int(definite.sum())
        if A == target:
            return _safe(int(wrong.sum()), A)
        if s is None or np.all(pd.isna(s[definite])):
            return _safe(int(wrong.sum()), A)          # expected value of random reduction
        idx = np.flatnonzero(definite)
        tie = np.random.default_rng(SEED).permutation(len(idx))
        order = idx[np.lexsort((tie, -np.abs(np.asarray(s[idx], dtype=float))))]
        kept = order[:target]
        return _safe(int(wrong[kept].sum()), target)

    A_a = int((j_a != "abstain").sum())
    A_b = int((j_b != "abstain").sum())
    target = min(A_a, A_b)
    if target == 0:
        return None, None, 0
    return reduce(j_a, s_a, target), reduce(j_b, s_b, target), target


def _arr(w, col):
    return w[col].to_numpy(dtype=object) if col in w else None


def h1_statistic(w: pd.DataFrame, a="evidence_rule", b="timing_only"):
    ref = w["reference_label"].to_numpy(dtype=object)
    sa = w[f"s_{a}"].to_numpy(dtype=float) if f"s_{a}" in w else None
    sb = w[f"s_{b}"].to_numpy(dtype=float) if f"s_{b}" in w else None
    ra, rb, A = matched_risk(_arr(w, f"j_{a}"), sa, _arr(w, f"j_{b}"), sb, ref)
    diff = None if ra is None else ra - rb
    return diff, ra, rb, A


# ---------------------------------------------------------------- tests
def perm_test_h1(w: pd.DataFrame, n_perm=None, seed=SEED):
    """Two-sided paired permutation test: within each session, swap the two
    methods' (judgment, score) with probability 1/2 and recompute the
    matched-coverage risk difference. Sessions are the exchangeable units."""
    n_perm = n_perm or N_PERM
    obs, ra, rb, A = h1_statistic(w)
    if obs is None:
        return dict(statistic=None, p=None, n_perm=0, undefined_perms=0,
                    risk_evidence=ra, risk_timing=rb, matched_A=A, note="A*=0: not testable")
    rng = np.random.default_rng(seed)
    cols_a = [c for c in ("j_evidence_rule", "s_evidence_rule") if c in w]
    cols_b = [c.replace("evidence_rule", "timing_only") for c in cols_a]
    base_a, base_b = w[cols_a].to_numpy(dtype=object), w[cols_b].to_numpy(dtype=object)
    extreme = undefined = 0
    for _ in range(n_perm):
        flip = rng.random(len(w)) < 0.5
        p = w.copy()
        p[cols_a] = np.where(flip[:, None], base_b, base_a)
        p[cols_b] = np.where(flip[:, None], base_a, base_b)
        t = h1_statistic(p)[0]
        if t is None:
            undefined += 1
            continue
        extreme += abs(t) >= abs(obs) - 1e-12
    valid = n_perm - undefined
    return dict(statistic=obs, p=(extreme + 1) / (valid + 1), n_perm=valid,
                undefined_perms=undefined, risk_evidence=ra, risk_timing=rb, matched_A=A)


def _h2_diffs(J: np.ndarray, ref: np.ndarray):
    """J: sessions x 2 judgments (columns C1, C4). Returns (coverage C1 - C4,
    selective risk C1 - C4); the risk difference is None if either A == 0."""
    m1, m4 = selective_metrics(J[:, 0], ref), selective_metrics(J[:, 1], ref)
    d_cov = None if m1.coverage is None or m4.coverage is None else m1.coverage - m4.coverage
    d_risk = (None if m1.selective_risk is None or m4.selective_risk is None
              else m1.selective_risk - m4.selective_risk)
    return d_cov, d_risk


def _h2_matrix(df: pd.DataFrame, method: str):
    g = df[(df.method_id == method) & (df.reference_label != "unknown")]
    J = g.pivot(index="session_id", columns="condition_id", values="judgment")
    J = J.reindex(columns=list(H2_CONDITIONS)).dropna()
    meta = g.drop_duplicates("session_id").set_index("session_id").loc[J.index, ["pair_id", "reference_label"]]
    return J, meta


def perm_test_h2(df: pd.DataFrame, method="evidence_rule", n_perm=None, seed=SEED):
    """H2a (coverage) and H2b (selective risk) of one method, C1 vs C4 only (J1-R9).

    C2/C3 are excluded: the evidence rule's coverage there is structurally zero,
    so a test including them would succeed by construction.
    Statistic: difference C1 - C4. Null: within each session the two record-view
    judgments are exchangeable, so each session's C1/C4 labels are swapped with
    probability 1/2. Two-sided p. Only sessions observed in both conditions."""
    n_perm = n_perm or N_PERM
    J, meta = _h2_matrix(df, method)
    Jv, refv = J.to_numpy(dtype=object), meta.reference_label.to_numpy(dtype=object)
    obs_cov, obs_risk = _h2_diffs(Jv, refv)
    rng = np.random.default_rng(seed + 1)
    ext_c = ext_r = n_c = n_r = 0
    for _ in range(n_perm):
        flip = rng.random(len(Jv)) < 0.5
        P = np.where(flip[:, None], Jv[:, ::-1], Jv)
        tc, tr = _h2_diffs(P, refv)
        if tc is not None and obs_cov is not None:
            n_c += 1
            ext_c += abs(tc) >= abs(obs_cov) - 1e-12
        if tr is not None and obs_risk is not None:
            n_r += 1
            ext_r += abs(tr) >= abs(obs_risk) - 1e-12

    def ci(idx):  # pair-level bootstrap CI of the difference
        w = pd.DataFrame({"pair_id": meta.pair_id.to_numpy(), "c1": Jv[:, 0], "c4": Jv[:, 1],
                          "ref": refv})
        fn = lambda x: _h2_diffs(x[["c1", "c4"]].to_numpy(dtype=object),
                                 x["ref"].to_numpy(dtype=object))[idx]
        lo, hi, und = cluster_bootstrap(w, fn)
        return [lo, hi], und

    out = dict(n_sessions=len(J), conditions=list(H2_CONDITIONS))
    if obs_cov is None:
        out["H2a_coverage"] = dict(statistic=None, p=None, note="no eligible sessions: not testable")
    else:
        c, u = ci(0)
        out["H2a_coverage"] = dict(statistic=obs_cov, p=(ext_c + 1) / (n_c + 1), n_perm=n_c,
                                   ci95=c, boot_undefined=u)
    if obs_risk is None:
        out["H2b_risk"] = dict(statistic=None, p=None,
                               note="A = 0 in C1 or C4: selective risk undefined, not testable")
    else:
        c, u = ci(1)
        out["H2b_risk"] = dict(statistic=obs_risk, p=(ext_r + 1) / (n_r + 1), n_perm=n_r,
                               undefined_perms=n_perm - n_r, ci95=c, boot_undefined=u)
    return out


def holm(pvals: dict[str, float | None], alpha=ALPHA) -> dict[str, dict]:
    """Holm step-down over the tests that were actually performed."""
    tested = sorted(((p, k) for k, p in pvals.items() if p is not None))
    m, out, stop = len(tested), {}, False
    running = 0.0
    for i, (p, k) in enumerate(tested):
        adj = min(1.0, max(running, (m - i) * p))
        running = adj
        reject = (not stop) and p <= alpha / (m - i)
        stop = stop or not reject
        out[k] = dict(p=p, p_holm=adj, reject=reject)
    for k, p in pvals.items():
        if p is None:
            out[k] = dict(p=None, p_holm=None, reject=False, note="not tested")
    return out


# ---------------------------------------------------------------- uncertainty
def cluster_bootstrap(w: pd.DataFrame, fn, n_boot=None, seed=SEED, cluster="pair_id"):
    """Percentile 95% CI resampling whole matched pairs (the randomisation unit).
    fn(w) -> float or None. Returns (lo, hi, n_undefined)."""
    n_boot = n_boot or N_BOOT
    rng = np.random.default_rng(seed + 2)
    groups = {k: v.index.to_numpy() for k, v in w.groupby(cluster)}
    keys = list(groups)
    vals, undefined = [], 0
    for _ in range(n_boot):
        pick = rng.choice(len(keys), size=len(keys), replace=True)
        idx = np.concatenate([groups[keys[i]] for i in pick])
        v = fn(w.loc[idx].reset_index(drop=True))
        if v is None:
            undefined += 1
        else:
            vals.append(v)
    if len(vals) < 0.5 * n_boot:
        return None, None, undefined
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5)), undefined


def random_abstention_interval(E: int, A: int, target: int, level=0.95):
    """Selective risk of a forced method with uniform random abstention down to
    `target` definite judgments: exact hypergeometric mean and central interval."""
    if target == 0 or A == 0:
        return None, None, None
    dist = sps.hypergeom(A, E, target)
    lo, hi = dist.ppf((1 - level) / 2), dist.ppf(1 - (1 - level) / 2)
    return E / A, lo / target, hi / target


def min_discordant_for(alpha: float) -> int:
    """Smallest number of discordant sessions d for which a two-sided sign-flip
    test can reach p <= alpha (min p = 2 / 2**d). Design aid, not a result."""
    d = 1
    while 2 / 2 ** d > alpha:
        d += 1
    return d


# ---------------------------------------------------------------- figure
def wilson(k: int, n: int, z=1.96):
    if n == 0:
        return None, None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


FIG_METHODS = [  # fixed categorical order (reference palette slots 1-3) + marker shape
    ("evidence_rule", "Evidence rule", "#257de0", "o"),
    ("timing_only", "Timing-only", "#f47230", "s"),
    ("forced", "Forced judgment", "#00b894", "^"),
]


def plot_metrics(table: pd.DataFrame, path, provenance=()):
    """Figure 1: coverage and selective risk by evidence condition (one axis per
    measure; small multiples, never a dual axis). Undefined risk is printed as n/a."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0), sharex=True)
    x = np.arange(len(CONDITIONS))
    for ax, (measure, k, n, title) in zip(axes, [
            ("coverage", "A", "N", "Coverage (A / N)"),
            ("selective_risk", "E", "A", "Selective risk (E / A)")]):
        for i, (mid, label, color, marker) in enumerate(FIG_METHODS):
            xs = x + (i - 1) * 0.18
            for xi, cond in zip(xs, CONDITIONS):
                r = table[(table.method == mid) & (table.condition == cond)]
                if r.empty:
                    continue
                r = r.iloc[0]
                val = r[measure]
                if val is None or pd.isna(val):
                    ax.text(xi, 0.02, "n/a", ha="center", va="bottom", fontsize=6.5, color="#666666")
                    continue
                lo, hi = wilson(int(r[k]), int(r[n]))
                ax.plot([xi, xi], [lo, hi], color=color, lw=1.2, solid_capstyle="round")
                ax.plot(xi, val, marker=marker, ms=6, color=color, mec="white", mew=1.0,
                        ls="none", label=label if cond == CONDITIONS[0] else None)
        ax.set_title(title, fontsize=9, color="#191919", loc="left")
        ax.set_ylim(-0.02, 1.05)
        ax.set_xticks(x, ["C1 full", "C2 no inbound", "C3 actions only", "C4 first k"], fontsize=7)
        ax.tick_params(axis="y", labelsize=7, colors="#666666")
        ax.grid(axis="y", color="#e6e6e6", lw=0.6)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color("#bfbfbf")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, fontsize=7, frameon=False, loc="upper center", ncol=3)
    note = "Points: estimate; bars: Wilson 95% interval (one row per session)."
    if "synthetic" in provenance:
        note += "  Data: SYNTHETIC simulation records."
    fig.text(0.01, 0.0, note, fontsize=6.5, color="#666666", ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.05, 1, 0.92))
    fig.savefig(path, dpi=200)
    plt.close(fig)


# ---------------------------------------------------------------- manifest
def check_manifest(handoff_path: str, manifest_path: str) -> tuple[list[str], dict]:
    """Verify the handoff against its manifest (DATA_CONTRACT §3): byte-exact sha256,
    config version and C4 k. A checksum mismatch that disappears after line-ending
    normalisation means a CRLF/LF checkout problem, not changed data; it is still an
    acceptance issue (re-checkout data/ with .gitattributes `data/** -text`)."""
    import hashlib
    import re
    issues: list[str] = []
    man = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    raw = Path(handoff_path).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    info = dict(manifest=str(manifest_path), manifest_sha256=man.get("sha256"), handoff_sha256=sha,
                config=man.get("config"), status=man.get("status"))
    if man.get("sha256") != sha:
        variants = {"crlf->lf": raw.replace(b"\r\n", b"\n"),
                    "lf->crlf": raw.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")}
        hit = [k for k, v in variants.items() if hashlib.sha256(v).hexdigest() == man.get("sha256")]
        issues.append("handoff sha256 does not match manifest" +
                      (f" (matches after {hit[0]}: line-ending checkout problem; data unchanged)" if hit else ""))
    if man.get("config") != EXPECTED_CONFIG:
        issues.append(f"manifest config {man.get('config')!r} != {EXPECTED_CONFIG!r}")
    m = re.search(r"k\s*=\s*(\d+)", str(man.get("conditions", {}).get("C4", "")))
    info["c4_k"] = int(m.group(1)) if m else None
    if info["c4_k"] != EXPECTED_C4_K:
        issues.append(f"manifest C4 k = {info['c4_k']} != {EXPECTED_C4_K}")
    return issues, info


# ---------------------------------------------------------------- report
def run(path: str, manifest_version: str, out: str = "results", split: str | None = None,
        manifest: str | None = None):
    df = pd.read_csv(path, comment="#", dtype=str, keep_default_na=False, na_values=[""])
    if "review_score" in df:
        df["review_score"] = pd.to_numeric(df["review_score"], errors="coerce")
    if split:
        df = df[df.split == split]
    issues = validate(df)
    man_info = None
    if manifest:
        m_issues, man_info = check_manifest(path, manifest)
        issues += m_issues
    outdir = Path(out)
    outdir.mkdir(parents=True, exist_ok=True)
    report = dict(input=str(path), manifest_version=manifest_version,
                  split=sorted(df.split.unique().tolist()),
                  provenance=sorted(df.provenance.unique().tolist()),
                  rows=len(df), sessions=int(df.session_id.nunique()),
                  pairs=int(df.pair_id.nunique()), manifest_check=man_info,
                  acceptance_issues=issues)
    if issues:
        (outdir / "acceptance_report.json").write_text(json.dumps(report, indent=2))
        print(json.dumps(report, indent=2))
        raise SystemExit("Acceptance checks failed: report to Devansh; analysis not run.")

    # Table 1: every method x condition
    rows = []
    for (cond, meth), g in df.groupby(["condition_id", "method_id"]):
        m = selective_metrics(g.judgment, g.reference_label)
        rows.append(dict(condition=cond, method=meth, **asdict(m)))
    table = pd.DataFrame(rows).sort_values(["condition", "method"])
    table.to_csv(outdir / "table_metrics.csv", index=False)

    # H1 on the primary condition, plus descriptive matched comparisons elsewhere
    h1_by_cond = {}
    for cond in CONDITIONS:
        w = wide(df, cond)
        if not {"j_evidence_rule", "j_timing_only"} <= set(w.columns):
            continue
        if cond == PRIMARY_CONDITION:
            res = perm_test_h1(w)
            lo, hi, und = cluster_bootstrap(w, lambda x: h1_statistic(x)[0])
            res.update(ci95=[lo, hi], boot_undefined=und)
        else:
            d, ra, rb, A = h1_statistic(w)
            res = dict(statistic=d, risk_evidence=ra, risk_timing=rb, matched_A=A,
                       note="descriptive only (not part of the confirmatory family)")
        h1_by_cond[cond] = res

    # Random-abstention reference at the evidence rule's coverage
    rand = {}
    for cond in CONDITIONS:
        w = wide(df, cond)
        if not {"j_forced", "j_evidence_rule"} <= set(w.columns):
            continue
        ref = w.reference_label.to_numpy(dtype=object)
        f = selective_metrics(w.j_forced, ref)
        target = int((w.j_evidence_rule != "abstain").sum())
        mean, lo, hi = random_abstention_interval(f.E, f.A, min(target, f.A))
        rand[cond] = dict(target_A=target, expected_risk=mean, interval95=[lo, hi])

    er = table[table.method == "evidence_rule"].set_index("condition")
    structural = {c: dict(coverage=(None if c not in er.index else er.loc[c, "coverage"]),
                          expected="0 by construction (J1-R6)")
                  for c in STRUCTURAL_ZERO}
    for c, v in structural.items():
        if v["coverage"] not in (None, 0, 0.0):
            v["warning"] = "non-zero coverage contradicts J1-R6: report to Devansh"
    h2 = perm_test_h2(df)
    family = holm({"H1": h1_by_cond.get(PRIMARY_CONDITION, {}).get("p"),
                   "H2a": h2["H2a_coverage"]["p"], "H2b": h2["H2b_risk"]["p"]})
    report.update(table="table_metrics.csv", H1=h1_by_cond, H2=h2,
                  random_abstention_reference=rand, holm=family,
                  descriptive_structural_zero=structural,
                  settings=dict(alpha=ALPHA, n_perm=N_PERM, n_boot=N_BOOT, seed=SEED,
                                primary_condition=PRIMARY_CONDITION,
                                h2_conditions=list(H2_CONDITIONS),
                                holm_family=["H1", "H2a", "H2b"],
                                expected_config=EXPECTED_CONFIG, expected_c4_k=EXPECTED_C4_K))
    (outdir / "analysis_report.json").write_text(json.dumps(report, indent=2, default=float))
    try:
        plot_metrics(table, outdir / "fig_coverage_risk.png", provenance=report["provenance"])
    except Exception as exc:  # figure failure must not hide numbers
        report["figure_error"] = repr(exc)
    print(json.dumps(report, indent=2, default=float))
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("manifest_version")
    ap.add_argument("--out", default="results")
    ap.add_argument("--split", default=None, choices=["pilot", "main"])
    ap.add_argument("--manifest", default=None, help="manifest.json; verifies sha256, config, k")
    a = ap.parse_args()
    run(a.csv, a.manifest_version, a.out, a.split, a.manifest)
