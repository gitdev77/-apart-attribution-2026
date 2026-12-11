# PROGRESS.md — Medha's task log (analysis branch)

Format (MEDHA_TASKS.md): Task ID | status | document/commit version | verification completed | blockers | what Devansh needs next.

## Friday 11 Dec 2026 (IST)

| Task | Status | Version | Verification | Blockers | Devansh needs |
|---|---|---|---|---|---|
| M-F1 | **mostly done** | main @ bc8d0be (v2.1) | ASUS: Win 11 Home 26200, i5-12500H 12C/16T, 15.7 GB RAM, Iris Xe + RTX 2050, 12 GB free disk; Python 3.13.2, numpy 2.4.5, pandas 3.0.3, scipy 1.17.1, matplotlib 3.10.9. Template received and summarised in `paper/ORGANIZER_REQUIREMENTS.md` | Kickoff time (IST) not yet confirmed | Nothing |
| M-F2 | **proposal ready, needs joint approval** | `analysis/PREREGISTRATION.md` §7 | Internally consistent with v2.1 text | **O9 approval (Devansh)** before the pilot | Review §7, especially the ⚑ generator requirement (benign off-tick harness events in both regimes) |
| M-F3 | **done, pending ack of 2 ⚑ items** | `analysis/PREREGISTRATION.md` §1–6; `analysis/stats.py` | 7/7 self-tests pass on a FAKE fixture (`analysis/test_stats.py`); no real data used | Ack: H2 split into H2a/H2b (Holm over 3); `forced` = evidence rule with abstain→no_intervention | Handoff must include all 7 method_id values per contract; include `review_score` for timing_only |
| M-F4 | **in progress** | `paper/SOURCE_NOTES.md`, `paper/manuscript.md` v0.1 | 9 references checked on abstract pages; 3 pre-sprint claims corrected (see below) | O8 organiser question still to post | Generator description for Methods §3.1 |
| M-F5 pilot review | **done, gate decision pending (Medha)** | main @ 8528cbe; `results/pilot_r2/PILOT_VALIDATION.md` | Checksums match committed blobs (local CRLF only); acceptance checks pass; all 24 metric cells match Devansh's packet; matched-coverage ranking fixed to \|score\| + regression test (8/8 pass) | Approve J1-R6/J1-R7; decide H2 → C1 vs C4 before GATE_APPROVED; record blind-main-before-gate deviation | `.gitattributes` with `data/** -text`; do not create GATE_APPROVED until H2 scope is agreed |
| J1-R9 analysis updates | **done; PR ready** | analysis branch (this commit) | H2a/H2b on C1 vs C4 (C1 − C4 difference, pair-bootstrap CIs); \|log-LR\| ranking; Holm over {H1, H2a, H2b}; manifest check (sha256, cfg-1.2, k = 12); PREREGISTRATION §2/§3/§5/§7.0/§8 and manuscript §3.1–3.6 aligned; 11/11 tests pass; pilot re-run 0 issues; `.gitattributes` fixes 5/7 Windows checksum failures (verified in a temp checkout) | k = 12 not yet recorded in DECISIONS.md; J1-R9 condition (b) cites a83621d but the H2 change is in this commit | Record k = 12 in DECISIONS.md; update J1-R9 (b) to this commit; review + merge analysis PR to main |
| M-F6–F7 | pending | — | — | Gate | — |

### Corrections from reference verification (affect earlier notes, not v2.1)
- *Signals in the Noise* (arXiv:2606.20610) is an OSINT/expert-interview paper; it does **not** propose timing as an attribution signal.
- *The Moltbook Illusion*: "~82% of authors excluded" and "no ground truth" are not in the abstract (it reports validation by a natural experiment). Not cited until checked in full text.
- *Known By Their Actions*: abstract says "up to 96% F1", not macro-F1.

### Earlier draft entry: SUPERSEDED by Devansh's J1-R6/J1-R7 in DECISIONS.md (kept for history)
- Draft ID (not used): M-draft-1 / 11 Dec 2026
- Proposal: freeze O9 per `analysis/PREREGISTRATION.md` §7 (window, evidence rule v1, timing-only v1 with review_score, k rule, pilot ≤ 3 pairs / main ≥ 20 pairs target); H2 split into H2a/H2b with Holm over three tests; `forced` defined as evidence rule with abstentions set to no_intervention.
- Alternatives: H2 as one combined statistic (rejected: mixes two quantities); forced = fall back to timing-only (rejected: conflates two methods).
- Impacted: PREREGISTRATION.md, stats.py, manuscript Methods.
- Devansh approval: pending · Medha approval: approved · Status: proposed.

## How to run the analysis on a handoff
```
python analysis/test_stats.py <scratch-dir>                 # self-test, fake data only
python analysis/stats.py data/<handoff>.csv <manifest-version> --split main --out results/
```
Acceptance failures stop the run and write `results/acceptance_report.json` to send to Devansh. Outputs: `results/table_metrics.csv`, `results/analysis_report.json`, `results/fig_coverage_risk.png`.
