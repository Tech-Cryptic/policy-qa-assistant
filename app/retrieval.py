import os
import numpy as np
import hashlib
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types

from app.ingest import Chunk, load_chunks

load_dotenv()
client = genai.Client(
    api_key=os.environ["GEMINI_API_KEY"],
    http_options=types.HttpOptions(
        timeout=12000,                                   # 12 seconds, in milliseconds
        retry_options=types.HttpRetryOptions(attempts=2),  # try at most twice
    ),
)
EMBED_MODEL = os.environ["EMBEDDING_MODEL"]
CACHE_FILE = Path(".cache/embeddings.npz")


def embed(texts: list[str], task_type: str) -> np.ndarray:
    result = client.models.embed_content(
        model=EMBED_MODEL, contents=texts,
        config=types.EmbedContentConfig(task_type=task_type)
    )
    arr = np.array([e.values for e in result.embeddings])
    
    # TODO 3: normalize each row so every vector has length 1, then return it
    arr = arr / np.linalg.norm(arr, axis=1, keepdims=True)
    return arr


class Retriever:
    def __init__(self, chunks: list[Chunk]):
        self.chunks = chunks
        texts = [f"{c.doc_title} - {c.heading}\n{c.text}" for c in chunks]
        # a fingerprint of everything that affects the vectors
        fingerprint = hashlib.sha256((EMBED_MODEL + "\n".join(texts)).encode("utf-8")).hexdigest()

        if CACHE_FILE.exists():
            data = np.load(CACHE_FILE, allow_pickle=False)
            if str(data["fingerprint"]) == fingerprint:
                self.vectors = data["vectors"]
                return
       
        self.vectors = embed(texts, "RETRIEVAL_DOCUMENT")
        CACHE_FILE.parent.mkdir(exist_ok=True)
        np.savez(CACHE_FILE, vectors=self.vectors, fingerprint=fingerprint)

    def search(self, query: str, k: int = 5):
        q = embed([query], "RETRIEVAL_QUERY")[0]
        scores = self.vectors @ q
        best = np.argsort(scores)[::-1][:k]  # the k highest scores, best first
        return [(self.chunks[i], float(scores[i])) for i in best]


if __name__ == "__main__":
    retriever = Retriever(load_chunks("data/policies"))
    questions = [
        "How many days of annual leave do I get after my probation ends?",
        "I stayed in a hotel costing NGN 70,000 per night on a domestic work trip. Is that within the limit, and who needs to approve my claim?",
        "The company paid NGN 300,000 for my certification. If I resign 8 months after finishing it, what do I owe, and what happens to my unused annual leave?",
        "Can I bring my dog to the office?",
    ]
    for q in questions:
        print("\n", q)
        for chunk, score in retriever.search(q):
            print(f"  {score:.3f}  {chunk.doc_id} #{chunk.section}  {chunk.heading}")