# DEVANSH_TASKS.md

**Version:** 2.1 — approved by Devansh and Medha (DECISIONS.md J1-R4); 11 December 2026 (IST)
**Role:** Research engineering, validation, reproducibility and submission  
**Branch:** experiment | Shared branch: main (reviewed changes only)  
**Read first:** RESEARCH_CONTEXT.md, DATA_CONTRACT.md, DECISIONS.md, PRE_SPRINT.md (if present). Shared decisions override this schedule. Use only AI tools you are eligible to access.

## Operating instructions

Work one task at a time. Before each task, state what it needs, what it produces, and whether it depends on Medha. Keep all work within the authorized benign scope. Do not develop concealment, adversarial imitation, monitoring bypass or attribution evasion. Do not interact with live agents or use unauthorized data. No original experiments before kickoff. Do not create a duplicate analysis or paper workflow. Never fabricate results. Verify outputs yourself; AI suggestions are not scientific evidence. Ask before changing a shared file, running external calls, moving data, or merging. Never expose credentials.

## Friday 11 Dec — core evaluation and preliminary results

| ID / target time IST | Task | Done when |
|---|---|---|
| D-F1 / 4–4:30 PM | Confirm experiment branch, Mac M3 environment, kickoff and permitted scope | Tools and blockers logged; no original work before kickoff |
| D-F2 / 4:30–5 PM | With Medha (M-F2/F3), fix review-rule thresholds, timing-only baseline, observation window and *k* (O9); v2.1 and contract 2.1 are already approved | O9 recorded and approved by both before pilot |
| D-F3 / 5–5:30 PM | Build the sealed benign session generator on the Mac M3: virtual clock, wall-clock latency logged separately, matched task pairs with randomized regime, independent reference labels | Provenance and label integrity documented; no labels visible in reviewer inputs |
| D-F4 / 5:30–6:30 PM | Produce C1–C4 record views; implement the frozen evidence rule and timing-only baseline; limited pilot | Pilot separate; manifest and feasibility summary handed to M-F5 |
| D-F5 / 6:30–7 PM | Joint feasibility gate with Medha | GO / REDUCE SCOPE / STOP recorded; agree whether optional dual-device computation is appropriate |
| D-F6 / 8–10 PM | Carry out approved core evaluation (all measurement on the Mac M3); assign optional computation on frozen records to Medha's device only if justified | Outputs preserved; no unapproved changes or overlapping work |
| D-F7 / 10–11 PM | Validate and hand off available results, manifest and status to M-F7 | Medha acknowledges exact version; missing work listed; no false FINAL status |

7–8 PM dinner and rest. These are proposed targets after kickoff, not guaranteed runtimes. Do not skip the gate to meet a deadline. Single-device measurement: all research records come from the Mac M3. If optional dual-device computation is used, it runs only on frozen records, and Devansh remains sole raw-output integrator. Follow DATA_CONTRACT.md; do not interpret device-dependent timing as human behaviour. No remote access or shared credentials.

## Saturday 12 Dec — verification and draft support

| ID / target time IST | Task | Done when |
|---|---|---|
| D-S1 / 9–9:30 AM | Synchronize and check Friday handoff | Both use the exact same version |
| D-S2 / 9:30–11 AM | Reproducibility checks; complete essential unfinished approved work only if needed | Actual settings and discrepancies recorded |
| D-S3 / 11 AM–1 PM | Validate final outputs and handoff any correction to M-S3/S4 | Counts, provenance, grouping, missingness and version checked |
| D-S4 / 2–4 PM | Independently check Medha's reported numbers and interpretation | Discrepancies resolved together |
| D-S5 / 4–6 PM | Finish technical notes and README; give verified methods to Medha | Manuscript technical inputs traceable |
| D-S6 / 7–8 PM | Joint critical review and results freeze with M-S6 | Both approve exact result version; no unlogged post-freeze edits |

Friday D-F6/F7 now cover the main evaluation/handoff formerly scheduled for Saturday. If Friday slips, Saturday can absorb essential approved work, not unplanned scope expansion. Preserve lunch, dinner and breaks.

## Sunday 13 Dec — verification and submission

| ID / target time IST | Task | Done when |
|---|---|---|
| D-U1 / 9–10 AM | Final technical README and reproducibility checks | Exact approved commit and instructions recorded |
| D-U2 / 10–11 AM | Cross-check manuscript numerical and technical claims | Discrepancies reported to Medha |
| D-U3 / 11 AM–1 PM | Finalize private repository and prepare required card/supporting materials | Accurate and compliant package |
| D-U4 / 2–4 PM | Independent final review; check official submission requirements | All material verified, corrections logged |
| D-U5 / 4–5 PM | Joint sign-off with M-U5 | Both approve paper, data, code and disclosures |
| D-U6 / 5–6 PM | Submit and save confirmation | Actual submission receipt/status checked |

## End-of-task handoff format

Task ID | status | commit/file version | checks passed | blockers | what Medha needs next.

## Boundaries and dependencies

Do not edit analysis/, results/ or paper/ without coordination. Own experiments/, data/ and technical README. Share only permitted, sanitized records; no keys or sensitive data in Git. Follow organizer requirements for release and pre-sprint/AI disclosures. Proposed schedule is not proof of kickoff, permission, feasibility or a winning result.
