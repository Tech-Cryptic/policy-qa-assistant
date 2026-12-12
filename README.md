# Company Policy Q&A Assistant (RAG with citations)

A small service that answers employee questions using **only** the ten Kestrel Nova policy documents in `data/policies/`. Every answer cites the document and section it came from, with a quote copied word for word. If the documents do not contain the answer, the service says so instead of guessing.

- Language and framework: Python 3.10+, FastAPI
- LLM: `gemini-3.5-flash-lite` (Google Gemini API, free tier)
- Embeddings: `gemini-embedding-001` (Google Gemini API, free tier)
- Vector store: in-memory (a NumPy array, cached to disk)

## Setup

```bash
git clone <your-repo-url>
cd policy-qa
python -m venv .venv
```

Activate the environment:

- Windows PowerShell: `.venv\Scripts\Activate.ps1`
- Mac or Linux: `source .venv/bin/activate`

Then:

```bash
pip install -r requirements.txt
```

Copy `.env.example` to `.env` (`copy .env.example .env` on Windows, `cp .env.example .env` on Mac or Linux) and put your Gemini API key in it. A free key comes from https://aistudio.google.com ("Get API key").

```
GEMINI_API_KEY=your-key-here
GEMINI_MODEL=gemini-3.5-flash-lite
EMBEDDING_MODEL=gemini-embedding-001
PORT=8000
```

The key is read from the environment and is never stored in the repository.

## Run the service

```bash
python -m app.main
```

The service listens on port 8000 (change it with the `PORT` variable). On the very first start it embeds the 48 policy sections and saves them to `.cache/embeddings.npz`; later starts load that file and are instant.

Try it:

```bash
curl http://localhost:8000/health
curl -X POST http://localhost:8000/ask -H "Content-Type: application/json" -d "{\"question\": \"How much paternity leave do I get?\"}"
```

On Windows PowerShell:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/ask -ContentType "application/json" -Body '{"question": "How much paternity leave do I get?"}'
```

Interactive docs are at http://localhost:8000/docs.

## API

`GET /health` returns `{"status": "ok"}`.

`POST /ask` takes `{"question": "..."}` (1 to 1000 characters) and returns:

```json
{
  "question": "Can I bring my dog to the office?",
  "answered": false,
  "answer": "The policy documents do not contain information about this.",
  "citations": []
}
```

When `answered` is true, `citations` holds at least one `{doc_id, section, quote}`.

Errors: a missing, empty, whitespace-only or too long question returns `422` with `{"error": "..."}`. A failure inside the service (for example the model provider being unavailable or rate limited) returns `500` with `{"error": "..."}`. A failure is never returned as a refusal.

## Run the evaluation

With the service running in one terminal:

```bash
python -m evaluation.run_eval
```

This asks the 15 questions in `evaluation/test_questions.csv` and writes `results.csv`. The `outcome` column is drafted automatically from the expected facts in `evaluation/run_eval.py` (`GOLD`), and I then reviewed every row by hand and wrote the notes. `evaluation/results_run1.csv` is the first run, kept for comparison (see "Results").

## Design choices

**Splitting the documents.** Each document is split at its `## N. Heading` lines, so one section is one chunk (48 chunks from 10 documents, 30 to 100 words each). This matches how the policies are written, one rule or topic per section, and the section number is exactly what the API contract wants in `citations[].section`. Chunks keep their text exactly as written, including Markdown, so quotes can be copied from them word for word. Smaller pieces would cut rules away from their conditions, and larger ones would mix topics.

**Embedding model.** `gemini-embedding-001` with task types: `RETRIEVAL_DOCUMENT` for the policy sections and `RETRIEVAL_QUERY` for questions. Each section is embedded together with its document title and heading (for example "Business Travel Policy - Accommodation"), because short sections such as "Loss or theft" are easier to find when the title and heading are part of the text. Vectors are normalized, so a dot product is cosine similarity.

**How many chunks are retrieved: 6.** Some questions need two documents. For the hotel question the two needed sections ranked 1st and 3rd, and for the certification question 1st and 3rd. A top 6 leaves margin beyond that while still being short enough (about 400 words) for the model to read without being distracted.

**How refusal works.** Three layers, in this order:
1. The model is told to answer only from the excerpts and to return `answerable: false` (with no answer and no evidence) unless an excerpt actually states the fact asked about. Related-sounding text is explicitly not enough.
2. Every quote the model returns is checked against the real section text, ignoring Markdown symbols, bullets and extra spaces. A quote that is not found is replaced by the most similar real line (similarity of at least 0.8) or dropped. Quotes naming a section that was not retrieved are dropped.
3. If the model claims to have answered but no verified citation survives, the service refuses.

A refusal always returns `citations: []` and a fixed message. I did not use a similarity score threshold: for the dog question the best match scored 0.656, which is higher than the fifth-best match of a question that does have an answer (0.668), so a cutoff cannot separate the two cases.

**Reliability.** Gemini calls have a 12 second timeout and at most 2 attempts, so a request stays inside the 60 second limit. The model returns structured JSON (a schema), at temperature 0.

## Results

Run on the 15 provided questions with `gemini-3.5-flash-lite`. Details in `results.csv`.

| # | Topic | Cited | Outcome |
|---|---|---|---|
| 1 | Annual leave after probation | 01#3 | correct |
| 2 | Carry-over of leave | 01#5 | correct |
| 3 | Medical certificate | 02#3 | correct |
| 4 | Office days | 03#1 | correct |
| 5 | International trip notice | 04#2 | correct |
| 6 | Expense claim deadline | 05#2 | correct |
| 7 | Lost laptop | 06#2 | correct |
| 8 | Learning budget | 07#1 | correct |
| 9 | Paternity leave | 08#2 | correct |
| 10 | Gift of NGN 25,000 | 09#2 | correct (see notes) |
| 11 | Hotel limit and approval | 04#4, 05#3 | correct |
| 12 | Certification repayment and leave | 07#4, 01#6 | correct (partially correct in run 1) |
| 13 | Pension contribution | none | correct refusal |
| 14 | Dog in the office | none | correct refusal |
| 15 | Stock option vesting | none | correct refusal |

### Where it failed, and what changed

**Run 1** (`evaluation/results_run1.csv`): 11 correct answers, 3 correct refusals, 1 failure.
- Question 12 was partially correct. The answer cited both documents and said to repay "50% of the cost", but it never stated the amount, NGN 150,000. Retrieval and citations were fine; the lighter model skipped the arithmetic.
- I then added rule 9 to the prompt ("apply the policy to the facts in the question and state the final figure"). It is a general rule, but I wrote it after seeing this failure on a test question, so the second run is not a clean held-out result.

**Run 2** (`results.csv`): 12 correct answers, 3 correct refusals, 0 failures. Question 12 now states NGN 150,000.

Weaker spots that remain even in run 2:
- Question 10 is marked correct but the answer repeats the policy sentence instead of applying it to NGN 25,000.
- Question 9 became shorter and dropped the conditions ("within 3 months", "up to two blocks"). It is still correct for the question that was asked.
- Answers are not identical between runs, even at temperature 0, so another run can differ.

### Summary counts (run 2)

- Correct answers: **12** of 12 answerable questions
- Correct refusals: **3** of 3 unanswerable questions
- Failures: **0** (run 1: 1, question 12 partially correct)

## Known limitations and what I would improve

- **Only the existence of quotes is verified, not that they support the answer.** A real quote could still be cited for a claim it does not support. I would add a second check that each sentence of the answer is supported by a quote.
- **Refusal depends mostly on the model's judgement.** The citation check catches invented evidence but not a wrong decision to answer. A larger set of unanswerable questions (benefits that sound like policy but are not covered) would test this properly. Fifteen questions, three of them unanswerable, is a small sample.
- **Retrieval is embedding-only.** Adding keyword search (BM25) and merging the rankings would help with exact terms and numbers.
- **Free-tier limits.** During development one model hit its free daily limit (20 requests per day), so I switched to a model with a higher limit. A hard rate limit returns `500`, as the contract requires; a production version would back off using the server's retry hint.
- **Model quality.** A stronger model than the Flash-Lite one would likely give more complete and better applied answers (questions 9 and 10).
- **No automated tests yet.** The evaluation script is the only check. I would add unit tests for the section splitter and the quote verifier, and API tests for the error responses.
- **One conversation turn only.** There is no memory of earlier questions.

## Project structure

```
app/            ingest.py (splitting), retrieval.py (embeddings and search), llm.py (Gemini call),
                answer.py (citation checks and refusal), main.py (FastAPI)
data/policies/  the ten policy documents, unchanged
evaluation/     run_eval.py, test_questions.csv, results_run1.csv
results.csv     second run on the 15 questions, with notes
```