LLM_WEIGHT = 0.6
STYLE_WEIGHT = 0.4

THRESHOLD_AI = 0.75       # >= this → likely_ai
THRESHOLD_HUMAN = 0.40    # <  this → likely_human
                           # between → uncertain


def combine(llm_score: float, style_score: float) -> dict:
    """
    Weighted average of LLM and stylometric signals.
    LLM gets higher weight — it captures semantic context, harder to fake.
    Returns {"confidence": float, "attribution": str}.
    """
    confidence = round(LLM_WEIGHT * llm_score + STYLE_WEIGHT * style_score, 4)

    if confidence >= THRESHOLD_AI:
        attribution = "likely_ai"
    elif confidence < THRESHOLD_HUMAN:
        attribution = "likely_human"
    else:
        attribution = "uncertain"

    return {"confidence": confidence, "attribution": attribution}
