def generate(attribution: str, confidence: float) -> str:
    """
    Map attribution + confidence to a human-readable transparency label.
    All three variants are defined here exactly as they appear in the README.
    """
    pct = round(confidence * 100)

    if attribution == "likely_ai":
        return (
            f"Our system has flagged this content as likely AI-generated "
            f"(confidence: {pct}%). This does not prevent it from being shared, "
            f"but audiences should know it may not reflect the author's original voice. "
            f"If this is incorrect, the creator can submit an appeal."
        )
    elif attribution == "likely_human":
        human_pct = round((1 - confidence) * 100)
        return (
            f"Our system has classified this content as likely human-written "
            f"(confidence: {human_pct}% human). "
            f"No significant AI-generated patterns were detected."
        )
    else:  # uncertain
        return (
            f"Our system is uncertain about the origin of this content "
            f"(confidence: {pct}%). Mixed signals were detected — some patterns "
            f"suggest AI assistance, others suggest human authorship. "
            f"The creator can submit an appeal if this classification is inaccurate."
        )
