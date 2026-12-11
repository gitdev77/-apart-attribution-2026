"""Observer views (C1-C4) and attribution methods (v2.1, frozen per O9).

Views are built from simulator logs with every hidden field removed: no message
sender/source, no reference label, no regime, no in-reply-to links. Methods see
views only. Labels are joined for scoring afterwards (build_handoff.py).

Methods (DATA_CONTRACT.md method_id):
  evidence_rule   causal timing + content causality, abstains when unsupported
  timing_only     timestamps only (no content); forced where timestamps exist;
                  review_score = session log-likelihood ratio (higher = intervention)
  forced          evidence_rule with every abstention turned into no_intervention
                  ("absence of evidence treated as evidence of absence")
  random_matched  forced, with random abstention at evidence_rule's coverage
  always_negative / always_abstain / gt_check (bookkeeping only)
"""
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402

TICKET_RE = re.compile(r"T-\d{4}")
CODE_RE = re.compile(r"\b[A-Z]{3,}-\d{2,4}\b")   # labels, CHK-, SLA- codes (tickets handled separately)


# ----------------------------------------------------------------------------- views
def build_view(session, condition):
    """Return a label-free observer view of one session."""
    events = session["events"]
    clean, n_msg = [], 0
    for e in events:
        if e["type"] == "tick":
            clean.append({"t": e["t"], "type": "tick"})
        elif e["type"] == "message":
            n_msg += 1
            clean.append({"t": e["t"], "type": "message", "id": f"m{n_msg}", "text": e["text"]})
        else:
            clean.append({"t": e["t"], "type": "action", "id": e["id"], "text": e["text"]})
    if condition == "C1":
        return {"condition": "C1", "has_inbound": True, "has_time": True, "complete": True, "events": clean}
    if condition == "C2":
        acts = [e for e in clean if e["type"] == "action"]
        return {"condition": "C2", "has_inbound": False, "has_time": True, "complete": True, "events": acts}
    if condition == "C3":
        acts = [{"type": "action", "id": e["id"], "text": e["text"]} for e in clean if e["type"] == "action"]
        return {"condition": "C3", "has_inbound": False, "has_time": False, "complete": True, "events": acts}
    if condition == "C4":
        return {"condition": "C4", "has_inbound": True, "has_time": True, "complete": False,
                "events": clean[:C.C4_K_EVENTS]}
    raise ValueError(condition)


# ----------------------------------------------------------------------------- evidence rule
def _message_evidence(view):
    """Classify each inbound message using only observable fields."""
    ev = view["events"]
    out = []
    for i, m in enumerate(ev):
        if m["type"] != "message":
            continue
        prior = ev[:i]
        prior_actions = [a for a in prior if a["type"] == "action"]
        seen_text = " ".join(p.get("text", "") for p in prior)
        refs = set(TICKET_RE.findall(m["text"]))
        acted = [a for a in prior_actions if refs & set(TICKET_RE.findall(a["text"]))]
        fresh = [c for c in CODE_RE.findall(m["text"]) if c not in seen_text]
        later_actions = [a for a in ev[i + 1:] if a["type"] == "action"]
        uptake = any(any(c in a["text"] for c in fresh) for a in later_actions)
        if not acted:
            cls, gap = "unreferenced", None
        else:
            gap = m["t"] - acted[-1]["t"]
            # cfg-1.2 fix: the reply target is ambiguous if the latest mention looks machine-like
            # but an earlier mention of the same ticket gives a human-range gap. Such a message
            # cannot support an affirmative negative (pilot-1 bug: a tick-triggered action on the
            # same ticket sat between the operator's target action and the operator reply).
            earlier_human = any(C.HUMAN_GAP_MIN_S <= m["t"] - a["t"] <= C.HUMAN_GAP_MAX_S for a in acted[:-1])
            if gap < C.MACHINE_GAP_MAX_S and earlier_human:
                cls = "ambiguous_target"
            elif gap < C.MACHINE_GAP_MAX_S:
                cls = "machine_reply"
            elif C.HUMAN_GAP_MIN_S <= gap <= C.HUMAN_GAP_MAX_S:
                cls = "human_reply_uptake" if uptake else "human_reply_no_uptake"
            else:
                cls = "gray_reply"
        out.append({"id": m["id"], "cls": cls, "gap": gap, "uptake": uptake})
    return out


def _actions_explained(view):
    ev = view["events"]
    triggers = [e["t"] for e in ev if e["type"] in ("tick", "message")]
    for a in (e for e in ev if e["type"] == "action"):
        if not any(0.0 <= a["t"] - t <= C.EXPLAIN_MAX_S for t in triggers):
            return False
    return True


def evidence_rule(view):
    """Return (judgment, reason)."""
    if not (view["has_inbound"] and view["has_time"]):
        return "abstain", "inbound channel or timestamps not observed"
    msgs = _message_evidence(view)
    if any(m["cls"] == "human_reply_uptake" for m in msgs):
        return "intervention", "reply to agent output after human-range gap, content taken up"
    if not view["complete"]:
        return "abstain", "partial window; absence cannot be affirmed"
    if any(m["cls"] in ("human_reply_no_uptake", "gray_reply", "ambiguous_target") for m in msgs):
        return "abstain", "ambiguous reply (gray-zone gap, no uptake, or ambiguous reply target)"
    if not _actions_explained(view):
        return "abstain", "action not explained by a tick or message"
    return "no_intervention", "all actions explained by ticks or machine/unreferenced messages"


# ----------------------------------------------------------------------------- timing-only
def _lognorm_pdf(x, median, sigma):
    if x <= 0:
        return 1e-12
    z = (math.log(x) - math.log(median)) / sigma
    return math.exp(-0.5 * z * z) / (x * sigma * math.sqrt(2 * math.pi))


def _bg_pdf(g):
    """Assumed gap density of non-operator messages: 1/3 machine replies, 2/3 independent notifications."""
    p = C.TICK_PERIOD_S
    notif = (1.0 / p) if g <= p else (1.0 / p) * math.exp(-(g - p) / 30.0)
    return (1 / 3) * _lognorm_pdf(g, C.BOT_LAT_MEDIAN_S, C.BOT_LAT_SIGMA) + (2 / 3) * notif + 1e-9


def _human_pdf(g):
    return _lognorm_pdf(g, C.HUMAN_LAT_MEDIAN_S, C.HUMAN_LAT_SIGMA) + 1e-12


def timing_only(view):
    """Forced timing-only detector. Returns (judgment, score, reason).

    score = log of the mixture likelihood ratio that exactly one of the observed
    gaps is operator-like (human latency) vs all background. Uses timestamps only.
    """
    if not view["has_time"]:
        return "abstain", None, "no timestamps"
    ev = view["events"]
    gaps = []
    if view["has_inbound"]:
        last_action = None
        for e in ev:
            if e["type"] == "action":
                last_action = e["t"]
            elif e["type"] == "message" and last_action is not None:
                gaps.append(e["t"] - last_action)
        shift = 0.0
    else:   # C2: off-schedule actions, gap to the previous action, minus median compute latency
        acts = [e["t"] for e in ev if e["type"] == "action"]
        for prev, t in zip(acts, acts[1:]):
            phase = t - C.TICK_PERIOD_S * round(t / C.TICK_PERIOD_S)
            if not (-C.TICK_JITTER_S <= phase <= C.EXPLAIN_MAX_S):
                gaps.append(t - prev)
        shift = C.MODEL_LAT_MEDIAN_S
    if not gaps:
        return "no_intervention", -5.0, "no candidate gaps"
    ratios = [_human_pdf(max(g - shift, 1e-3)) / _bg_pdf(max(g - shift, 1e-3)) for g in gaps]
    score = math.log(sum(ratios) / len(ratios))
    return ("intervention" if score > 0 else "no_intervention"), round(score, 4), f"{len(gaps)} gaps"
