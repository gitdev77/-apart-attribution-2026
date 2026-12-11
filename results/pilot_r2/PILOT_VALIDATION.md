# Pilot round 2 — independent validation (M-F5) · **PILOT, NOT A FINDING**

**By:** Medha (analysis branch, synced to main @ 8528cbe) · 11 Dec 2026 (IST)
**Input:** `data/pilot_r2/handoff.csv` (cfg-1.2, status PILOT, 10 sessions / 5 pairs). Read-only; nothing in `data/` was modified.
**Not inspected:** `data/main/sessions.jsonl` contents. Only its checksum was computed. No main scoring was run, and `GATE_APPROVED` was not created.
These numbers are for feasibility only. n = 10 has no inferential value, and none of these numbers may appear as results in the paper.

## 1. Integrity
| File | Recorded sha256 | Committed blob | Working copy (Windows) |
|---|---|---|---|
| data/main/sessions.jsonl | 7211ee19… (BLIND.md) | 7211ee19… ✅ | differs only by CRLF line endings |
| data/pilot_r2/sessions.jsonl | 901f12aa… (manifest) | 901f12aa… ✅ | differs only by CRLF line endings |
| data/pilot_r2/handoff.csv | 9eda5ed9… (manifest) | 9eda5ed9… ✅ | identical |

- **Cause:** `core.autocrlf=true` on Medha's machine rewrites line endings at checkout. The data itself is unchanged.
- **Recommendation for Devansh (shared file):** add `.gitattributes` containing `data/** -text`, so checksums reproduce on every OS.

## 2. Acceptance checks (DATA_CONTRACT 2.1 §4, `analysis/stats.py`)
- All checks pass: 280 rows, 10 sessions, 5 pairs, single device, virtual clock, consistent labels, `gt_check` risk = 0.
- **Independent recomputation of every metric matches Devansh's gate packet exactly.** This covers all 24 condition × method cells.

## 3. Pre-registered pipeline on the pilot (exercise only)
| | C1 | C4 |
|---|---|---|
| Evidence rule: coverage / risk | 0.5 / 0.20 (A = 5, E = 1) | 0.2 / 0.00 (A = 2) |
| Timing-only, unmatched | 1.0 / 0.60 | 1.0 / 0.60 |
| Timing-only at matched coverage (top \|score\|) | 0.40 (A* = 5) | 0.50 (A* = 2) |
| Random abstention on forced at the same coverage (exact expectation) | 0.20, 95% range 0.0–0.4 | 0.30 |

- **Evidence rule in C2/C3:** coverage is 0 by construction, so H1 cannot be tested there.
- **Tests:** the pipeline runs end to end. H1 permutation gives p = 0.32, and H2a gives p = 0.005, but H2a only reflects that C2/C3 are 0 by design (see §4). With n = 10 none of this is interpretable.

## 4. Issues for the gate
1. **Fixed (analysis code): matched-coverage ranking used the raw `review_score`.** That score is a signed log-LR, so the code dropped confident negatives. It now ranks by |score|, as intended and as Devansh's packet states. This affects the pilot comparison only (matched timing-only risk is 0.40 with the fix). A regression test was added (8/8 pass). The fix was made before any main scoring.
2. **H2a is true by construction (needs a joint decision before main scoring).** J1-R6 makes the evidence rule's C2/C3 coverage exactly 0, so a coverage test across C1–C4 is guaranteed to "succeed" and tells us nothing. **Proposal:** test H2a and H2b on **C1 vs C4 only**, and report C2/C3 descriptively as structurally zero. H2b is already effectively C1 vs C4, since only those conditions have A > 0. Main data is still blind and unscored, so changing this now is still pre-registration rather than post-hoc.
3. **The evidence is one-directional.** In this harness the rule never affirms `no_intervention` (Devansh's finding, confirmed). So H1 compares the rule's intervention calls against timing-only's most confident calls. This must be stated in Methods and Discussion. It is consistent with Zerhoudi et al. (2026).
4. **Early warning for interpretation:**
   - In the pilot's C1, the evidence rule's risk (0.20) equals forced (0.20) and equals random abstention's expected risk (0.20).
   - Its abstentions fell mostly on autonomous sessions, where "no" would have been right. So in this pilot, abstention bought coverage loss, not lower risk compared with random abstention.
   - n = 10, so this is not evidence either way. But a null against the random reference is a realistic outcome, and the paper must be ready to report it.
5. **Timing-only baseline looks sound.** It is a likelihood-ratio detector built from the simulator's own assumed densities, which favours the baseline. It scores near chance because the human-latency gaps (median 20 s) overlap with randomly timed notifications (uniform 0–120 s). That overlap is the harness confound we intend to measure, not a bug.
6. **Ordering deviation:** main data was generated blind (cfg-1.2) before the gate. It is acceptable if the gate approves cfg-1.2 unchanged. It must be recorded as a deviation and disclosed in the paper. Pilot round 1's failed manipulation check and the cfg-1.1 → 1.2 change must also be reported.

## 5. Recommendation to Medha (her decision)
**GO with cfg-1.2**, conditional on:
- (a) approving J1-R6 and J1-R7;
- (b) jointly deciding item 4.2 (H2 on C1 vs C4) **before** `GATE_APPROVED` is created;
- (c) recording the item 4.6 deviation.

Dual-device computation: not needed (agree with Devansh).

## Addendum: re-run under the J1-R9 analysis plan (11 Dec 2026, IST, before main scoring)
`analysis_report.json` in this folder was regenerated with the updated `stats.py`, with `--manifest` checks enabled: sha256 matches, config cfg-1.2, C4 k = 12, 0 acceptance issues. Sections 1–5 above are the original record and are unchanged. Still PILOT: no finding.
- H2 is now C1 vs C4 only (item 4.2 adopted, J1-R9):
  - H2a coverage difference 0.30, 95% CI [0.10, 0.50], p = 0.24. Previously p = 0.005 across C1–C4, an artefact of C2/C3 being 0 by construction.
  - H2b risk difference 0.20, p = 1.0.
- H1 is unchanged: −0.20 at A* = 5, p = 0.32.
- C2/C3 evidence-rule coverage is 0.0, as J1-R6 expects (reported descriptively).
