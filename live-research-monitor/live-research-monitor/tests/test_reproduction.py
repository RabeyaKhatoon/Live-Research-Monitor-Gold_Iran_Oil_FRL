"""
test_reproduction.py — safeguard #7 as a test, plus a classifier smoke test.

Run before every publish (the workflow runs the agent, which calls guard7 internally;
this file lets you run the check on its own):

    pytest -q            # from the repo root
    python tests/test_reproduction.py   # plain, no pytest

If these fail, a dependency upgrade has silently changed the numbers — do NOT publish
until the cause is understood.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent import classify, validate   # noqa: E402


def test_frozen_results_reproduce_paper():
    checks = validate.guard7_reproduction()   # returns a list of Check objects
    assert checks and checks[0].passed, checks[0].detail


def test_classifier_known_posts():
    # 'complete and total ceasefire' -> de-escalation
    s1, _, _ = classify.score_text("Complete and Total CEASEFIRE between Israel and Iran.")
    assert classify.classify(s1) == "POSITIVE", s1
    # 'unconditional surrender' -> escalation
    s2, _, _ = classify.score_text("We demand UNCONDITIONAL SURRENDER from Iran.")
    assert classify.classify(s2) == "NEGATIVE", s2
    # negation flips: "there will be NO deal" must not read as de-escalation
    s3, _, _ = classify.score_text("There will be no deal with Iran.")
    assert classify.classify(s3) != "POSITIVE", s3


if __name__ == "__main__":
    test_frozen_results_reproduce_paper()
    test_classifier_known_posts()
    print("OK — reproduction and classifier smoke tests passed.")
