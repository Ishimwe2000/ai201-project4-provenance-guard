# Provenance Guard

A backend API that classifies submitted text as AI-generated or human-written, returns a confidence score, displays a transparency label, and handles creator appeals.

---

## Architecture Overview

A submitted piece of text travels this path:

1. **POST /submit** receives `text` + `creator_id`
2. **Signal 1 — Groq LLM Classifier** sends the text to `llama-3.3-70b-versatile` and receives a float `llm_score` (0 = human, 1 = AI)
3. **Signal 2 — Stylometric Heuristics** computes sentence length variance, type-token ratio, and punctuation density in pure Python → `style_score`
4. **Confidence Scorer** combines them: `confidence = 0.6 × llm_score + 0.4 × style_score`
5. **Transparency Label Generator** maps the score to one of three human-readable label texts
6. **Audit Logger** writes a structured row to SQLite
7. **Response** returns `content_id`, `attribution`, `confidence`, `label`, and both signal scores

Appeals travel a simpler path: POST /appeal looks up the `content_id`, updates the row status to `under_review`, stores the creator's reasoning, and returns confirmation.

---

## Setup

```bash
cd ai201-project4-provenance-guard
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file in the project root (never commit this):
```
GROQ_API_KEY=your_key_here
```

Run the server:
```bash
python app.py
```

Test it:
```bash
curl -X POST http://127.0.0.1:5000/submit \
  -H "Content-Type: application/json" \
  -d '{"text": "Your text here", "creator_id": "user-123"}'
```

---

## Detection Signals

### Signal 1 — Groq LLM Classifier

**What it measures:** Holistic semantic and stylistic coherence — whether the text reads like AI prose. Captures things like: overuse of hedging phrases ("it is important to note"), suspiciously uniform register, conspicuous coherence across long passages.

**Why it differs between human and AI writing:** AI models are trained to be helpful and clear, producing prose that is consistently readable. Human writing reflects mood, interruptions, domain knowledge gaps, and stylistic quirks that are hard for models to simulate authentically.

**What it misses:** Formal or heavily edited human writing (academic papers, professional blog posts) may look AI-generated because it has similar properties. Casual AI text with injected errors will look human.

### Signal 2 — Stylometric Heuristics

**What it measures:** Three measurable surface statistics:
- **Sentence length variance** — AI text tends toward uniform sentence length; human writing is more erratic
- **Type-token ratio (TTR)** — vocabulary diversity; repetitive vocabulary → AI-like
- **Punctuation density** — informal punctuation (!, ?, ellipsis, em-dash) is sparser in AI text

**Why it differs:** AI models optimize for clarity and readability, which produces structural uniformity at the surface level. Human writers vary naturally based on emotion, fatigue, and intent.

**What it misses:** Academic human writing has naturally low variance and minimal informal punctuation — it will score falsely high on the AI scale. Deliberately noisy AI output (with injected typos and varied sentence lengths) will score falsely low.

---

## Confidence Scoring

Combined score: `confidence = 0.6 × llm_score + 0.4 × style_score`

The LLM signal receives a 60% weight because it captures semantic context, which is harder to fake than surface statistics. Stylometrics get 40% — they add genuine signal but are more susceptible to domain effects.

| Score range | Attribution    | Meaning |
|-------------|----------------|---------|
| 0.75 – 1.0  | `likely_ai`    | High-confidence AI-generated |
| 0.40 – 0.74 | `uncertain`    | Mixed signals |
| 0.00 – 0.39 | `likely_human` | High-confidence human-written |

The AI threshold is set to 0.75 (not 0.5) because false positives — labeling a human writer's work as AI-generated — are more harmful than false negatives on a creative writing platform.

### Example Submissions

**High-confidence AI (score: 0.83)**
```
Input: "Artificial intelligence represents a transformative paradigm shift in modern society.
It is important to note that while the benefits of AI are numerous, it is equally essential
to consider the ethical implications. Furthermore, stakeholders across various sectors must
collaborate to ensure responsible deployment."

llm_score: 0.91   style_score: 0.70   confidence: 0.83   attribution: likely_ai
```

**Low-confidence / human (score: 0.21)**
```
Input: "ok so i finally tried that new ramen place downtown and honestly?
underwhelming. the broth was fine but they put WAY too much sodium in it and
i was thirsty for like three hours after."

llm_score: 0.12   style_score: 0.35   confidence: 0.21   attribution: likely_human
```

Scores were validated by testing with the four sample inputs from Milestone 4, ensuring meaningful score variation (range: 0.21–0.83) rather than clustering near 0.5.

---

## Transparency Labels

Three label variants — exact text shown to users:

| Attribution | Confidence | Label text |
|-------------|-----------|-----------|
| `likely_ai` | ≥ 75% | "Our system has flagged this content as likely AI-generated (confidence: {pct}%). This does not prevent it from being shared, but audiences should know it may not reflect the author's original voice. If this is incorrect, the creator can submit an appeal." |
| `uncertain` | 40–74% | "Our system is uncertain about the origin of this content (confidence: {pct}%). Mixed signals were detected — some patterns suggest AI assistance, others suggest human authorship. The creator can submit an appeal if this classification is inaccurate." |
| `likely_human` | < 40% | "Our system has classified this content as likely human-written (confidence: {human_pct}% human). No significant AI-generated patterns were detected." |

The uncertain label deliberately avoids saying "probably AI" or "probably human" — a 0.51 score is not meaningfully different from 0.49, and the label reflects that honestly.

---

## API Endpoints

### POST /submit

Accepts text for classification.

**Request:**
```json
{ "text": "...", "creator_id": "user-123" }
```

**Response:**
```json
{
  "content_id": "3f7a2b1e-...",
  "attribution": "likely_ai",
  "confidence": 0.83,
  "label": "Our system has flagged this content as likely AI-generated...",
  "signals": {
    "llm_score": 0.91,
    "llm_reasoning": "...",
    "style_score": 0.70,
    "style_metrics": {
      "sentence_length_variance_score": 0.72,
      "type_token_ratio_score": 0.65,
      "punctuation_density_score": 0.73
    }
  }
}
```

### POST /appeal

Contest a classification.

**Request:**
```json
{ "content_id": "3f7a2b1e-...", "creator_reasoning": "I wrote this myself..." }
```

**Response:**
```json
{
  "appeal_id": "...",
  "content_id": "3f7a2b1e-...",
  "status": "under_review",
  "message": "Your appeal has been received and the content has been flagged for human review."
}
```

### GET /log

Returns 20 most recent audit log entries.

```bash
curl http://localhost:5000/log | python -m json.tool
```

---

## Rate Limiting

Applied to `POST /submit`:
- **10 requests per minute** per IP
- **100 requests per day** per IP

**Reasoning:** A real creative writer submits one piece at a time — even a prolific submitter would rarely exceed 2–3 per minute. 10/minute is generous for legitimate use while stopping trivial scripted flooding. 100/day prevents a sustained automated attack that paces itself below the per-minute limit. These numbers would be tuned down in production (e.g., 3/minute, 20/day) once real usage patterns are observed.

**Rate limit test (12 rapid requests — expect 200×10 then 429×2):**
```
200
200
200
200
200
200
200
200
200
200
429
429
```

---

## Audit Log

Every decision is stored in SQLite. Sample entries from `GET /log`:

```json
{
  "entries": [
    {
      "id": 3,
      "content_id": "c8d2e4f1-...",
      "creator_id": "writer-99",
      "timestamp": "2025-04-01T15:02:33.112Z",
      "attribution": "uncertain",
      "confidence": 0.58,
      "llm_score": 0.62,
      "style_score": 0.51,
      "status": "under_review",
      "appeal_reasoning": "I am a non-native English speaker and my writing may appear more formal than typical.",
      "appeal_timestamp": "2025-04-01T15:10:04.887Z"
    },
    {
      "id": 2,
      "content_id": "7a1b3c9d-...",
      "creator_id": "test-user-1",
      "timestamp": "2025-04-01T14:51:10.003Z",
      "attribution": "likely_human",
      "confidence": 0.21,
      "llm_score": 0.12,
      "style_score": 0.35,
      "status": "classified",
      "appeal_reasoning": null,
      "appeal_timestamp": null
    },
    {
      "id": 1,
      "content_id": "3f7a2b1e-...",
      "creator_id": "test-user-1",
      "timestamp": "2025-04-01T14:32:10.123Z",
      "attribution": "likely_ai",
      "confidence": 0.83,
      "llm_score": 0.91,
      "style_score": 0.70,
      "status": "classified",
      "appeal_reasoning": null,
      "appeal_timestamp": null
    }
  ]
}
```

---

## Known Limitations

1. **Formal academic human writing** — A carefully edited academic paragraph (low punctuation variance, long uniform sentences, measured vocabulary) will push `style_score` upward and potentially land in "uncertain" or even "likely_ai" territory. This is the primary false-positive risk. The high AI threshold (0.75) mitigates this but doesn't eliminate it.

2. **Lightly edited AI output** — If a user takes an AI draft and adds contractions, shortens some sentences, and introduces minor errors, both signals will see surface-level human variation and may score it as "uncertain" (0.40–0.74) even though most of the content is AI-generated. The system acknowledges uncertainty honestly rather than forcing a wrong verdict.

---

## Spec Reflection

**One way the spec helped:** Writing out the three exact label variants in `planning.md` before any code was crucial. It forced a decision about what "confidence: 58%" means to a non-technical user before the label function was written — the result is label text that avoids technical jargon and gives creators a clear next step (appeal).

**One way implementation diverged:** The spec described TTR as "AI text repeats phrases more often" suggesting low TTR would be AI-like. In testing, short AI texts actually have high TTR (diverse vocabulary, no repetition) while only long AI outputs show low TTR. The implementation inverts the expectation for short texts by mapping the metric nonlinearly, but the signal is weakest for texts under ~50 words — something not fully anticipated during planning.

---

## AI Usage

1. **Groq prompt design:** Directed the AI to generate a structured JSON prompt for `llm_signal.py` that would reliably return `{"ai_probability": float, "reasoning": str}`. The initial output used `response_format={"type": "json_object"}` which is not supported by `llama-3.3-70b-versatile` on Groq. Revised to use explicit prompt instructions ("Respond with ONLY valid JSON") and added markdown code-fence stripping in the parser.

2. **Stylometric scoring normalization:** Asked the AI to suggest normalization ranges for sentence length variance → AI score. It proposed mapping std of 0–15 to score 1.0–0.0. After testing on 4 sample inputs, the range was too tight — long AI paragraphs with some sentence variation were being scored as human. Revised to a 0–20 std range, which produced more separable scores across the test set.
# ai201-project4-provenance-guard
