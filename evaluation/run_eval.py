"""Run the 15 test questions against the running service and write results.csv.

Usage (service must already be running):
    python -m evaluation.run_eval

The outcome column is a DRAFT judged automatically from the expected facts in GOLD.
Read every row yourself and correct the outcome and notes by hand before you submit.
"""
import csv
import os
import time
from collections import Counter
from pathlib import Path

import httpx

from app.answer import normalize

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")
QUESTIONS_FILE = Path("evaluation/test_questions.csv")
RESULTS_FILE = Path("results.csv")
POLICY_DIR = Path("data/policies")
PAUSE_SECONDS = 6  # stay under the free-tier rate limits

# question id -> (should the documents answer it?, words the answer must contain, documents that must be cited)
GOLD = {
    1: (True, ["20"], ["01_annual_leave_policy"]),
    2: (True, ["5", "31 March"], ["01_annual_leave_policy"]),
    3: (True, ["2"], ["02_sick_leave_policy"]),
    4: (True, ["Tuesday", "Thursday"], ["03_remote_and_hybrid_work_policy"]),
    5: (True, ["21"], ["04_business_travel_policy"]),
    6: (True, ["30"], ["05_expense_reimbursement_policy"]),
    7: (True, ["24"], ["06_it_equipment_and_security_policy"]),
    8: (True, ["400,000"], ["07_learning_and_development_policy"]),
    9: (True, ["10"], ["08_parental_leave_policy"]),
    10: (True, ["15,000", "declare", "Compliance"], ["09_code_of_conduct_gifts_policy"]),
    11: (True, ["80,000", "Finance"], ["04_business_travel_policy", "05_expense_reimbursement_policy"]),
    12: (True, ["150,000", "daily rate"], ["07_learning_and_development_policy", "01_annual_leave_policy"]),
    13: (False, [], []),
    14: (False, [], []),
    15: (False, [], []),
}


def flat(text: str) -> str:
    """Lower-case, no markdown, no commas, so '150,000' matches 'NGN 150000'."""
    return normalize(text).lower().replace(",", "")


def quote_is_verbatim(citation: dict) -> bool:
    path = POLICY_DIR / f"{citation['doc_id']}.md"
    if not path.exists():
        return False
    source = normalize(path.read_text(encoding="utf-8"))
    return normalize(citation["quote"]) in source


def judge(qid: int, answered: bool, answer: str, cited_docs: set) -> tuple:
    should_answer, words, docs = GOLD[qid]

    if not should_answer:
        if not answered:
            return "correct_refusal", ""
        return "missed_refusal", "DRAFT: answered although the documents do not cover this. Explain why it went wrong."

    if not answered:
        return "wrong_refusal", "DRAFT: refused although the answer is in the documents. Explain why (retrieval or model)."

    text = flat(answer)
    missing_words = [w for w in words if flat(w) not in text]
    missing_docs = [d for d in docs if d not in cited_docs]
    if not missing_words and not missing_docs:
        return "correct", ""

    problems = []
    if missing_words:
        problems.append(f"answer lacks {missing_words}")
    if missing_docs:
        problems.append(f"did not cite {missing_docs}")
    note = "DRAFT: " + "; ".join(problems) + ". Explain why."
    found_something = len(missing_words) < len(words) or len(missing_docs) < len(docs)
    return ("partially_correct" if found_something else "incorrect"), note


def main() -> None:
    with QUESTIONS_FILE.open(encoding="utf-8-sig", newline="") as f:
        questions = list(csv.DictReader(f))

    rows = []
    with httpx.Client(timeout=70) as client:
        for i, q in enumerate(questions):
            qid = int(q["id"])
            question = q["question"]
            print(f"[{qid}] {question[:70]}")
            try:
                r = client.post(f"{BASE_URL}/ask", json={"question": question})
                r.raise_for_status()
                data = r.json()
            except Exception as exc:  # network error or an error status
                rows.append({
                    "id": qid, "question": question, "answered": "error", "answer": "",
                    "citations": "", "outcome": "incorrect",
                    "notes": f"request failed: {exc}",
                })
                continue

            cites = data["citations"]
            cite_ids = []
            for c in cites:
                label = f"{c['doc_id']}#{c['section']}"
                if label not in cite_ids:
                    cite_ids.append(label)

            outcome, note = judge(qid, data["answered"], data["answer"], {c["doc_id"] for c in cites})
            bad = [c for c in cites if not quote_is_verbatim(c)]
            if bad:
                note = (note + " " if note else "") + "WARNING: a quote is not word for word in the source file."
                print("   !! quote check failed")

            rows.append({
                "id": qid, "question": data["question"],
                "answered": "true" if data["answered"] else "false",
                "answer": data["answer"], "citations": ";".join(cite_ids),
                "outcome": outcome, "notes": note,
            })
            print(f"   -> {outcome}")
            if i < len(questions) - 1:
                time.sleep(PAUSE_SECONDS)

    fields = ["id", "question", "answered", "answer", "citations", "outcome", "notes"]
    with RESULTS_FILE.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    counts = Counter(r["outcome"] for r in rows)
    print("\nSummary:")
    for name in ["correct", "correct_refusal", "partially_correct", "incorrect", "wrong_refusal", "missed_refusal"]:
        print(f"  {name}: {counts.get(name, 0)}")
    print(f"\nWrote {RESULTS_FILE}. Now review every row and write the notes by hand.")


if __name__ == "__main__":
    main()