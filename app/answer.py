import json
import re
from difflib import SequenceMatcher

from app.ingest import Chunk, load_chunks
from app.llm import ask_llm
from app.retrieval import Retriever

REFUSAL_TEXT = "The policy documents do not contain information about this."


def refusal(question: str) -> dict:
    return {"question": question, "answered": False, "answer": REFUSAL_TEXT, "citations": []}


def normalize(text: str) -> str:
    # Make two texts comparable: ignore markdown symbols, bullets and extra spaces.
    lines = text.splitlines()
    lines = [re.sub(r"^\s*-\s+", "", line) for line in lines]
    text = " ".join(lines)
    text = re.sub(r"[*#`]", "", text)
    #   d) collapse runs of whitespace into one space and strip:  re.sub(r"\s+", " ", text).strip()
    #   return the result
    return re.sub(r"\s+", " ", text).strip()


def find_quote(quote: str, chunk: Chunk):
    """Return a quote that really appears in chunk.text, or None."""
    nq = normalize(quote)
    if not nq:
        return None
    if nq in normalize(chunk.text):
        return quote                      # the quote is really in the section

    best_line, best_ratio = None, 0.0
    for line in chunk.text.splitlines():
        line = re.sub(r"^\s*-\s+", "", line).strip()
        if not line:
            continue
        ratio = SequenceMatcher(None, normalize(line), nq).ratio()
        if ratio > best_ratio:
            best_line, best_ratio = line, ratio

    if best_ratio >= 0.8:
        return best_line                  # snap to the closest real line
    return None


def answer_question(question: str, retriever: Retriever, k: int = 6) -> dict:
    found = retriever.search(question, k=k)
    chunks = [chunk for chunk, score in found]
    by_id = {f"{c.doc_id}#{c.section}": c for c in chunks}

    result = ask_llm(question, chunks)
    if not result.answerable:
        return refusal(question)

    citations = []
    seen = set()
    for ev in result.evidence:
        chunk = by_id.get(ev.chunk_id)
        if chunk is None:
            continue  # (the model invented an id)
        quote = find_quote(ev.quote, chunk)
        if quote is None:
            continue
        if (ev.chunk_id, quote) in seen:
            continue
        seen.add((ev.chunk_id, quote))
        citations.append(
            {"doc_id": chunk.doc_id, "section": chunk.section, "quote": quote}
        )

    if not citations:
        return refusal(question)
    return {"question": question, "answered": True, "answer": result.answer, "citations": citations}


if __name__ == "__main__":
    retriever = Retriever(load_chunks("data/policies"))
    for q in [
        "A supplier sent me a gift worth NGN 25,000. Can I keep it?",
        "Can I bring my dog to the office?",
    ]:
        print(json.dumps(answer_question(q, retriever), indent=2, ensure_ascii=False))