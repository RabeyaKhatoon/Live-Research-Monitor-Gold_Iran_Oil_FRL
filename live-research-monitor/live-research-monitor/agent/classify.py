"""
classify.py — Stage 3. Sentiment classification of Trump Iran posts.

The dictionary and scoring engine are vendored verbatim from the paper's
score_iran_posts.py / data_pipeline.py so this repository is self-contained on GitHub
Actions (the runner does not have the paper's other folders). Method writeup:
iran_sentiment_keywords_method.md in the replication package.

Labels: POSITIVE = de-escalation, NEGATIVE = escalation, NEUTRAL otherwise.

The LLM second opinion (llm_second_opinion) is an OPTIONAL cross-check. It NEVER
overrides the dictionary label; it only flags disagreements for human review. If no API
key is configured it is a silent no-op. This is the 'code computes, the LLM narrates'
rule applied to classification.
"""
from __future__ import annotations

import os
import re
from collections import defaultdict

# --------------------------------------------------------------------------- dictionary
POSITIVE_TERMS = {
    r"\bcease[\s-]?fire\b": 3, r"\bcomplete and total ceasefire\b": 3,
    r"\bdouble sided ceasefire\b": 3, r"\bwar will be considered,? ended\b": 3,
    r"\ban? official end to\b": 2, r"\bstop the war\b": 2, r"\bend the war\b": 2,
    r"\bend this bloody conflict\b": 2, r"\bstand down\b": 2, r"\bwind(ed)? down\b": 1,
    r"\bnow is the time for peace\b": 2, r"\bdeal (is|are|was) (now )?complete\b": 3,
    r"\bdeal is (now )?done\b": 3, r"\bscheduled to get signed\b": 3,
    r"\bsigned tomorrow\b": 3, r"\bdeal .{0,20}? signed\b": 2,
    r"\bsigned and completed\b": 2, r"\bcertified,? and signed\b": 2,
    r"\bpeace deal\b": 3, r"\bfinal deal\b": 2, r"\bfinal agreement\b": 2,
    r"\b(complete and )?final agreement\b": 2, r"\bdefinitive agreement\b": 2,
    r"\breal agreement\b": 2, r"\bthe deal\b": 1, r"\bmemorandum of understanding\b": 2,
    r"\bverified nuclear peace agreement\b": 2, r"\bgreat deal for all\b": 2,
    r"\bmake a deal\b": 2, r"\bmakes? a deal\b": 2, r"\bget(ting)? a deal done\b": 2,
    r"\bgreat progress\b": 2, r"\bprogress (has been|is being) made\b": 2,
    r"\btalks are (ongoing|continuing)\b": 2, r"\bnegotiations .{0,15}? continue\b": 2,
    r"\bserious negotiations\b": 2, r"\bserious discussions\b": 2,
    r"\bcome to the table\b": 2, r"\bdiplomatic resolution\b": 2,
    r"\bproceeding (nicely|in an orderly)\b": 2, r"\bconstructive manner\b": 1,
    r"\bmost (of the )?points (are|were) (already )?(agreed|negotiated)\b": 2,
    r"\bmore reasonable,? regime\b": 2, r"\bnegotiat\w*": 1, r"\bbegging\b": 3,
    r"\bwants (a|to make a) deal\b": 2, r"\breally wants to make a deal\b": 3,
    r"\bthey'?ve had enough\b": 2, r"\bhave no cards\b": 2,
    r"\bonly reason they are alive .{0,20}? negotiate\b": 2,
    r"\basked .{0,30}? for a ceasefire\b": 3, r"\bhas just asked\b": 1,
    r"\bhold off\b": 2, r"\bhold our attack\b": 2, r"\bsuspend the bombing\b": 2,
    r"\bpaus\w*": 1, r"\bstrait of hormuz .{0,25}? open\b": 3,
    r"\bhormuz strait is open\b": 3, r"\bcompletely open and ready for business\b": 3,
    r"\bopen for business\b": 3, r"\bopen,? free,? and clear\b": 2,
    r"\blet the oil flow\b": 3, r"\boil (will|to) flow\b": 2, r"\bstart your engines\b": 2,
    r"\btoll[\s-]?free\b": 2, r"\bno tolls\b": 2, r"\bremoval of the .{0,20}? blockade\b": 3,
    r"\bremove the blockade\b": 2, r"\bguide their ships safely\b": 2,
    r"\bproject freedom\b": 1, r"\bmines? .{0,10}? removed\b": 2,
    r"\bpeace and prosperity\b": 2, r"\bpeace in the (middle east|region)\b": 2,
    r"\bgolden age of the middle east\b": 2, r"\breconstruction\b": 1,
    r"\beconomic boom\b": 1, r"\bmake iran great again\b": 1, r"\bmiga\b": 1,
    r"\babraham accords\b": 1, r"\bnobel peace prize\b": 1,
    r"\bhighest level nuclear inspections\b": 2, r"\bnuclear inspections\b": 1,
    r"\bprosper\w*": 1, r"\bpeace\b": 1,
}
NEGATIVE_TERMS = {
    r"\bno deal\b": -3, r"\bunconditional surrender\b": -3,
    r"\bnot a deal that i would accept\b": -3,
    r"\bno such thing as dealing in good faith\b": -2, r"\bbad faith\b": -2,
    r"\b(very )?dishonorable\b": -1,
    r"\bviolat\w* .{0,15}? (cease[\s-]?fire|ceasefire)\b": -3,
    r"\b(cease[\s-]?fire|ceasefire) .{0,15}? violat\w*": -3, r"\btotal violation\b": -3,
    r"\bfoolish violation\b": -2, r"\bobliterat\w*": -2, r"\boblivion\b": -2,
    r"\bsmithereens\b": -2, r"\bblow(n|ing)? .{0,15}? (up|off|into)\b": -2,
    r"\bback to the stone age": -2, r"\ball hell\b": -3, r"\bmassive armada\b": -2,
    r"\barmada is heading\b": -2, r"\bmilitary consequences\b": -2, r"\bshootin\w*": -2,
    r"\bstrike\b": -1, r"\bstruck\b": -2, r"\bmidnight hammer\b": -1,
    r"\battack on iran\b": -2, r"\bthe next attack will be far worse\b": -3,
    r"\bfar worse\b": -1, r"\bwiped out\b": -1, r"\bdecimated\b": -1, r"\bdefeated\b": -1,
    r"\bdestruction\b": -1, r"\bregime change\b": -1, r"\bblockad\w*": -2,
    r"\bclos\w* the strait\b": -2, r"\bsealed up tight\b": -2, r"\bmine(s)?\b": -1,
    r"\btime is running out\b": -2, r"\btime running out\b": -2, r"\bclock is ticking\b": -2,
    r"\bbefore it is too late\b": -2, r"\b48 hours\b": -2,
    r"\bget (serious|smart) soon\b": -2, r"\bget their act together\b": -2,
    r"\bbetter get\b": -1, r"\bgo(ing)? to war\b": -2,
    r"\bnot reached out .{0,20}? peace talks\b": -2, r"\bfake news\b": -0.5,
    r"\bhighly fabricated\b": -1, r"\bhoax\b": -1,
}
NEGATORS = {
    "not", "no", "never", "without", "cannot", "cant", "won't", "wont", "don't", "dont",
    "doesn't", "doesnt", "didn't", "didnt", "isn't", "isnt", "aren't", "arent", "nobody",
    "nothing", "fake", "false", "erroneous", "fabricated", "hoax", "refuse", "refuses",
    "refused", "denies", "deny",
}
NEG_WINDOW = 3
MAX_HITS_PER_TERM = 2
POS_THRESHOLD = 2
NEG_THRESHOLD = -2

_COMPILED = sorted(
    [(re.compile(p, re.IGNORECASE), w) for p, w in POSITIVE_TERMS.items()]
    + [(re.compile(p, re.IGNORECASE), w) for p, w in NEGATIVE_TERMS.items()],
    key=lambda t: len(t[0].pattern), reverse=True,
)
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
_WORD = re.compile(r"[A-Za-z']+")


def _is_negated(sentence: str, start: int) -> bool:
    words = _WORD.findall(sentence[:start].lower())
    return any(w in NEGATORS for w in words[-NEG_WINDOW:])


def _is_shouted(fragment: str) -> bool:
    letters = [c for c in fragment if c.isalpha()]
    if len(letters) < 4:
        return False
    return sum(1 for c in letters if c.isupper()) / len(letters) >= 0.7


def score_text(text: str) -> tuple[float, list[str], list[str]]:
    """Return (net_score, pos_hit_labels, neg_hit_labels) for one post. Deterministic."""
    pos_hits, neg_hits = [], []
    term_counts: dict[str, int] = defaultdict(int)
    net = 0.0
    for sentence in _SENT_SPLIT.split(text or ""):
        consumed: list[tuple[int, int]] = []
        for rx, weight in _COMPILED:
            for m in rx.finditer(sentence):
                s, e = m.span()
                if any(s < ce and e > cs for cs, ce in consumed):
                    continue
                key = rx.pattern
                if term_counts[key] >= MAX_HITS_PER_TERM:
                    continue
                consumed.append((s, e))
                term_counts[key] += 1
                w = float(weight)
                if _is_shouted(m.group(0)):
                    w *= 1.5
                if _is_negated(sentence, s):
                    w = -w
                net += w
                (pos_hits if w > 0 else neg_hits).append(f"{m.group(0).strip()}({w:+g})")
    return round(net, 2), pos_hits, neg_hits


def classify(score: float) -> str:
    if score >= POS_THRESHOLD:
        return "POSITIVE"
    if score <= NEG_THRESHOLD:
        return "NEGATIVE"
    return "NEUTRAL"


def n_keyword_hits(text: str) -> int:
    """How many distinct dictionary patterns a post matches — used by safeguard #4."""
    _, pos, neg = score_text(text)
    return len(pos) + len(neg)


# --------------------------------------------------------------------------- LLM cross-check
def llm_second_opinion(text: str, dict_label: str) -> dict:
    """Optional, supervised cross-check. Returns {available, agrees, llm_label, note}.

    Never overrides the dictionary. If ANTHROPIC_API_KEY is unset or the SDK is missing,
    returns available=False and the agent proceeds on the dictionary label alone.
    """
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return {"available": False, "agrees": None, "llm_label": None,
                "note": "LLM cross-check disabled (no API key)."}
    try:
        import anthropic
        client = anthropic.Anthropic()
        prompt = (
            "Classify the DIRECTION OF GEOPOLITICAL RISK in this Trump Truth Social post "
            "about Iran as exactly one word: POSITIVE (de-escalation), NEGATIVE "
            "(escalation), or NEUTRAL. Judge direction of conflict risk, not emotional "
            f"tone. Reply with only the word.\n\nPOST:\n{text[:1500]}"
        )
        msg = client.messages.create(
            model="claude-haiku-5-5", max_tokens=8,
            messages=[{"role": "user", "content": prompt}],
        )
        llm_label = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        llm_label = llm_label.strip().upper()
        if llm_label not in {"POSITIVE", "NEGATIVE", "NEUTRAL"}:
            llm_label = "NEUTRAL"
        agrees = (llm_label == dict_label)
        return {"available": True, "agrees": agrees, "llm_label": llm_label,
                "note": "" if agrees else f"LLM says {llm_label}, dictionary says {dict_label}."}
    except Exception as exc:  # noqa: BLE001 — a cross-check failure must never stop the run
        return {"available": False, "agrees": None, "llm_label": None,
                "note": f"LLM cross-check unavailable: {exc}"}
