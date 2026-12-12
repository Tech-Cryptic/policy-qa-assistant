import os
from dotenv import load_dotenv
from pydantic import BaseModel
from google import genai
from google.genai import types

from app.ingest import Chunk, load_chunks
from app.retrieval import Retriever

load_dotenv()
client = genai.Client(
    api_key=os.environ["GEMINI_API_KEY"],
    http_options=types.HttpOptions(
        timeout=12000,                                   # 12 seconds, in milliseconds
        retry_options=types.HttpRetryOptions(attempts=2),  # try at most twice
    ),
)
MODEL = os.environ["GEMINI_MODEL"]


class Evidence(BaseModel):
    chunk_id: str   # like "04_business_travel_policy#4"
    quote: str      # a sentence copied word for word from that section


class LLMAnswer(BaseModel):
    answerable: bool
    answer: str
    evidence: list[Evidence]


SYSTEM_PROMPT = """You answer employee questions using ONLY the policy excerpts provided.

Rules:
1. Use only the excerpts. Never use outside knowledge or assumptions.
2. If the excerpts do not contain the information needed to answer, set answerable to false, leave answer empty and leave evidence empty. Do not guess. Related-sounding text is not enough: an excerpt must state the fact being asked about.
3. If the question has several parts and the excerpts cover only some of them, answer the covered parts, say clearly which part the documents do not cover, and set answerable to true.
4. Be precise with numbers, limits and conditions (for example "more than", "up to", "within"). Do any arithmetic carefully and state the result.
5. If a rule has tiers or exceptions (for example different amounts for different employees), mention them.
6. Every fact in your answer must be backed by evidence. For each piece of evidence give the chunk_id exactly as written in the square brackets (for example 04_business_travel_policy#4) and a quote copied word for word from that excerpt. Never paraphrase or alter a quote. Keep each quote to one sentence or one bullet.
7. If you use more than one document, include evidence from each one.
8. Write the answer in short, plain language for an employee.
9. Apply the policy to the facts given in the question. If the employee mentions an amount, a number of days or a date, compare it with the relevant limit and state the result clearly. If they ask how much they owe or receive, state the final figure (for example "NGN 150,000"), not only the rule.
"""


def build_context(chunks: list[Chunk]) -> str:
    blocks = []
    for c in chunks:
        header = f"[{c.doc_id}#{c.section}] {c.doc_title} - {c.heading}"
        block = header + "\n" + c.text
        blocks.append(block)
    return "\n\n".join(blocks)


def ask_llm(question: str, chunks: list[Chunk]) -> LLMAnswer:
    context = build_context(chunks)
    response = client.models.generate_content(
    model=MODEL,
        contents=f"EXCERPTS:\n{context}\n\nQUESTION: {question}",
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=LLMAnswer,
            temperature=0,
        ),
    )
    return response.parsed


if __name__ == "__main__":
    retriever = Retriever(load_chunks("data/policies"))
    questions = [
        "How many days of annual leave do I get after my probation ends?",
        "A supplier sent me a gift worth NGN 25,000. Can I keep it?",
        "The company paid NGN 300,000 for my certification. If I resign 8 months after finishing it, what do I owe, and what happens to my unused annual leave?",
        "What percentage of my salary does the company contribute to my pension?",
        "Can I bring my dog to the office?",
    ]
    for q in questions:
        found = retriever.search(q, k=6)
        result = ask_llm(q, [chunk for chunk, score in found])
        print("\nQ:", q)
        print("answerable:", result.answerable)
        print("answer:", result.answer)
        for ev in result.evidence:
            print("  -", ev.chunk_id, "|", ev.quote)