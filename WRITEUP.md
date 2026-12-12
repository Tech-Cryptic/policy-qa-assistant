# Write-up: Company Policy Q&A Assistant

## Summary

I built a service that answers employee questions from ten policy documents, cites a verbatim quote and section for every answer, and refuses when the documents do not cover the question. On the 15 test questions the final run gave 12 correct answers, 3 correct refusals and 0 failures. The first run had 11 correct answers, 3 correct refusals and 1 partial failure (question 12). Details are in `results.csv` and `evaluation/results_run1.csv`.

## Challenges and how I handled them

**1. Telling "no answer" apart from "weak match".** My first idea was to refuse when the search score was low. Checking the scores showed that would not work: the dog question's best match scored 0.656, higher than the fifth-best match for a question that does have an answer (0.668). I dropped the score threshold. Refusal now comes from the model's `answerable` flag (the prompt says related-sounding text is not enough) and from a check that every quote exists in the source. If the model says it answered but no verified citation survives, the service refuses.

**2. Quotes must be word for word.** The model sometimes changed a quote slightly (dropped Markdown, ran two sentences together). Since the grader checks quotes against the source files, I never return the model's quote unchecked. The code compares it with the real section text (ignoring Markdown symbols, bullets and extra spaces), snaps it to the most similar real line if it is close enough (80% similarity), and otherwise drops it.

**3. Free-tier rate limits.** Two limits stopped me at different points:
- Embedding: 100 requests per minute, and each of the 48 sections counts. Embedding them on every start used half the minute's allowance and crashed after repeated restarts. I now save the vectors to `.cache/embeddings.npz` and reload them, so only the first start calls the embedding API.
- Generation: `gemini-3.8-flash` allowed only 20 requests per day on the free tier. I used them up while testing, and the evaluation run returned 500 errors for 14 of 15 questions. I switched to `gemini-3.5-flash-lite` (500 per day) and re-ran.

**4. Errors I could not see.** My first API version caught every exception and returned a generic 500, so the terminal showed nothing and I could not tell why 14 requests failed. Adding one log line for the exception showed the quota error immediately. I kept the behavior the contract asks for: a provider failure returns a 500, never a fake refusal.

**5. Keeping the API key out of the repository.** I created `.gitignore` and `.env.example` before any other file, kept the key only in `.env`, and before pushing searched the whole git history for the key (it was not there). I then cloned the repository fresh and started it using only the README.

**6. Smaller problems.** The test questions copied from Google Sheets were tab-separated rather than comma-separated, which broke the evaluation script until I converted the file. Several indentation errors taught me to check what belongs to which block.

## Where the assistant failed

- **Run 1, question 12 (partially correct).** The answer cited both documents and said to repay 50% of the cost, but it never gave the amount, NGN 150,000. Retrieval and citations were fine. The lighter model skipped the arithmetic. I added a general prompt rule ("apply the policy to the facts in the question and state the final figure"), and run 2 gave NGN 150,000. I wrote that rule after seeing this test failure, so run 2 is not a clean held-out result.
- **Question 10 is weaker than its label.** It is marked correct, but the answer repeats the policy sentence instead of saying plainly that NGN 25,000 is above the NGN 15,000 limit.
- **Question 9 lost detail between runs.** It dropped the conditions ("within 3 months", "up to two blocks"). It is still correct for "how much".
- **Answers vary between runs** even at temperature 0, so another run could differ.

## What I would improve

1. Check that each sentence of the answer is actually supported by a quote. Today I only check that the quotes exist, so a real quote could be cited for a claim it does not support.
2. Add keyword search (BM25) next to the embeddings and merge the two rankings, to help with exact terms and numbers.
3. Test refusal on a much larger set of questions that sound like policy questions but are not covered (benefits, perks, other countries).
4. Use a stronger model, and back off using the server's retry hint when rate limited.
5. Add unit tests for the section splitter and quote checker, and API tests for the error responses.

## Known limitations

- Only 15 questions, 3 of them unanswerable, so the results show the design works but are not strong statistical evidence.
- Refusal depends mainly on the model's judgement; the citation check catches invented evidence but not a wrong decision to answer.
- The splitter expects `## N. Heading` sections, so other document layouts would need changes.
- No memory between questions, and no handling of conflicting policies.
- The free tier's daily limits make heavy testing impractical.