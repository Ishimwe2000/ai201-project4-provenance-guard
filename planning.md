# Provenance Guard — planning.md

## Architecture

```
Submission Flow:
POST /submit
    │
    ├─ (raw text + creator_id)
    │
    ▼
[Signal 1: Groq LLM Classifier]         ← llm_score (0.0–1.0)
    │
    ▼
[Signal 2: Stylometric Heuristics]      ← style_score (0.0–1.0)
    │
    ▼
[Confidence Scorer]                     ← confidence = 0.6*llm + 0.4*style
    │
    ▼
[Transparency Label Generator]          ← label text (one of 3 variants)
    │
    ▼
[Audit Logger → SQLite]                 ← structured row written per submission
    │
    ▼
JSON Response: { content_id, attribution, confidence, label, signals }

Appeal Flow:
POST /appeal
    │
    ├─ (content_id + creator_reasoning)
    │
    ▼
[Lookup in SQLite by content_id]
    │
    ▼
[Update row: status → "under_review", save reasoning + timestamp]
    │
    ▼
[Audit Logger → SQLite]                 ← same row updated
    │
    ▼
JSON Response: { appeal_id, status: "under_review", message }
```

Each arrow passes what's labeled above it. The raw text flows into both signals independently; their scores merge only in the confidence scorer, so the signals remain genuinely independent.

---

## Five Spec Questions

### 1. Detection Signals

**Signal 1 — Groq LLM Classifier** (`signals/llm_signal.py`)
- **Measures:** Holistic semantic and stylistic plausibility — whether the text reads like AI prose (overuse of hedging language, uniform register, conspicuous coherence)
- **Output:** Float 0.0–1.0 from `llama-3.3-70b-versatile` via a structured JSON prompt
- **Blind spot:** Formal or polished human writing (academic papers, edited essays) may look AI-generated; casual or typo-filled AI text may look human

**Signal 2 — Stylometric Heuristics** (`signals/stylometric.py`)
Three pure-Python metrics averaged into one score:
- **Sentence length variance** — AI text is more uniform; human writing is more irregular. Low variance → higher AI score
- **Type-token ratio (TTR)** — vocabulary diversity. Low TTR (repetitive) → higher AI score
- **Punctuation density** — informal punctuation (!, ?, ..., em-dash) is sparser in AI text. Low density → higher AI score
- **Output:** Float 0.0–1.0
- **Blind spot:** Academic human writing has naturally low variance and low informal punctuation; creative AI text with injected irregularity will score low

### 2. Uncertainty Representation

Combined score formula: `confidence = 0.6 × llm_score + 0.4 × style_score`

| Score range | Attribution | Meaning |
|-------------|-------------|---------|
| 0.75 – 1.0  | `likely_ai` | High-confidence AI |
| 0.40 – 0.74 | `uncertain` | Mixed signals |
| 0.00 – 0.39 | `likely_human` | High-confidence human |

A score of 0.6 means the combined signals lean toward AI-generated but not strongly — the label communicates uncertainty, not a verdict. The AI threshold is set deliberately high (0.75 rather than 0.5) because false positives (misclassifying human work as AI) cause more harm on a writing platform than false negatives. A score of 0.51 produces an "uncertain" label; 0.95 produces a "likely AI-generated" label — meaningfully different label text and phrasing.

### 3. Transparency Label Design

Three exact label variants (also in README):

**High-confidence AI (`likely_ai`, confidence ≥ 0.75):**
> "Our system has flagged this content as likely AI-generated (confidence: {pct}%). This does not prevent it from being shared, but audiences should know it may not reflect the author's original voice. If this is incorrect, the creator can submit an appeal."

**Uncertain (`uncertain`, 0.40 ≤ confidence < 0.75):**
> "Our system is uncertain about the origin of this content (confidence: {pct}%). Mixed signals were detected — some patterns suggest AI assistance, others suggest human authorship. The creator can submit an appeal if this classification is inaccurate."

**High-confidence human (`likely_human`, confidence < 0.40):**
> "Our system has classified this content as likely human-written (confidence: {human_pct}% human). No significant AI-generated patterns were detected."

### 4. Appeals Workflow

- **Who can appeal:** Any creator who provides the `content_id` returned at submission time
- **What they provide:** `content_id` and `creator_reasoning` (free text — their explanation)
- **What the system does:** Updates the row in `audit_log` to `status = "under_review"`, stores `appeal_reasoning` and `appeal_timestamp`, returns confirmation JSON
- **What a human reviewer sees (via `GET /log`):** Full row including original `attribution`, `confidence`, both signal scores, the `appeal_reasoning`, and both timestamps
- **Automated re-classification:** Not implemented — appeals go to a human queue

### 5. Anticipated Edge Cases

1. **Very short text (< 2 sentences)** — stylometric metrics are unreliable with too few data points. Sentence length variance requires ≥ 2 sentences; the system returns a neutral 0.5 for `sentence_length_variance_score`. The LLM signal handles short text better but may also struggle with fragments. Expected behavior: score drifts toward 0.5 (uncertain) even for clearly AI one-liners.

2. **Formal academic human writing** — a carefully edited paragraph with uniform sentence structure and low informal punctuation will push `style_score` upward (toward AI-like). If the LLM also sees it as polished, the combined score could reach "uncertain" or even "likely_ai" for a genuinely human-written academic piece. This is the primary false-positive risk for this system.

---

## AI Tool Plan

### M3 — Submission endpoint + first signal
- **Spec sections provided:** Detection signals (Signal 1) + Architecture diagram
- **What to generate:** Flask app skeleton with `POST /submit` stub + `llm_signal.classify()` function
- **Verification:** Test `llm_signal.classify()` standalone on 3 inputs; confirm output is `{"score": float, "reasoning": str}`

### M4 — Second signal + confidence scoring
- **Spec sections provided:** Detection signals (Signal 2) + Uncertainty representation + Architecture
- **What to generate:** `stylometric.classify()` + `scoring.combine()` with the specified weights and thresholds
- **Verification:** Run 4 test inputs spanning confident-AI to confident-human; print both signal scores separately to diagnose disagreements

### M5 — Production layer
- **Spec sections provided:** Transparency label variants + Appeals workflow + Architecture
- **What to generate:** `labels.generate()` + `POST /appeal` endpoint + Flask-Limiter setup
- **Verification:** Confirm all 3 label variants are reachable; test appeal with a real `content_id`; run 12-request rate-limit test

---

## Architecture Section (README copy)

See the diagram above. The two signals run independently on the raw text — LLM sees it as a semantic unit; stylometrics see it as a statistical object. Their outputs merge only in the scorer, which produces a single float that drives both the label and the audit log entry. Appeals update the existing audit row rather than creating a new one, preserving the full decision history alongside the creator's response.
