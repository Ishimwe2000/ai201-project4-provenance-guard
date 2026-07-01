import re
import math


def _split_sentences(text: str) -> list[str]:
    sentences = re.split(r'(?<=[.!?])\s+', text.strip())
    return [s for s in sentences if s]


def _tokenize(text: str) -> list[str]:
    return re.findall(r"\b[a-z']+\b", text.lower())


def sentence_length_variance(sentences: list[str]) -> float:
    """
    High variance → more human-like irregularity → lower AI score.
    Returns a score 0–1 where 1 = very uniform (AI-like), 0 = highly variable (human-like).
    """
    if len(sentences) < 2:
        return 0.5  # not enough data, return neutral

    lengths = [len(s.split()) for s in sentences]
    mean = sum(lengths) / len(lengths)
    variance = sum((l - mean) ** 2 for l in lengths) / len(lengths)
    std = math.sqrt(variance)

    # Normalize: AI text typically has std < 5, human text often > 10
    # Map std of 0–20 to score 1.0–0.0 (high std = low AI score)
    score = max(0.0, 1.0 - (std / 20.0))
    return round(score, 4)


def type_token_ratio(tokens: list[str]) -> float:
    """
    Lower TTR → more repetitive vocabulary → more AI-like.
    Returns a score 0–1 where 1 = low TTR (AI-like), 0 = high TTR (human-like).
    """
    if not tokens:
        return 0.5

    ttr = len(set(tokens)) / len(tokens)
    # AI text tends to have TTR > 0.7 (ironically high diversity in short texts)
    # but in longer texts TTR drops as AI repeats phrases.
    # We invert: low TTR → high AI score. Threshold: ttr < 0.5 is suspicious.
    # Map TTR 0.3–0.9 → AI score 1.0–0.0
    score = max(0.0, min(1.0, (0.9 - ttr) / 0.6))
    return round(score, 4)


def punctuation_density(text: str, tokens: list[str]) -> float:
    """
    AI text tends to use fewer informal punctuation marks (!, ?, ..., em-dashes)
    relative to word count. Returns 0–1 where 1 = sparse informal punctuation (AI-like).
    """
    if not tokens:
        return 0.5

    informal = len(re.findall(r'[!?]|\.{2,}|—|–', text))
    density = informal / max(len(tokens), 1)

    # Map density 0–0.1 → score 1.0–0.0
    score = max(0.0, 1.0 - (density / 0.1))
    return round(score, 4)


def classify(text: str) -> dict:
    """
    Compute 3 stylometric metrics and average them into a single score.
    Returns {"score": float 0-1, "metrics": {...}}.
    Score of 1.0 means AI-like structure; 0.0 means human-like variability.
    """
    sentences = _split_sentences(text)
    tokens = _tokenize(text)

    slv = sentence_length_variance(sentences)
    ttr = type_token_ratio(tokens)
    pd = punctuation_density(text, tokens)

    combined = round((slv + ttr + pd) / 3.0, 4)

    return {
        "score": combined,
        "metrics": {
            "sentence_length_variance_score": slv,
            "type_token_ratio_score": ttr,
            "punctuation_density_score": pd,
        },
    }
