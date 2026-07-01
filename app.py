import uuid
from dotenv import load_dotenv
load_dotenv()

from flask import Flask, request, jsonify
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

import audit
import scoring
import labels
from signals import llm_signal, stylometric

app = Flask(__name__)

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)

audit.init_db()


@app.route("/submit", methods=["POST"])
@limiter.limit("10 per minute;100 per day")
def submit():
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    creator_id = (data.get("creator_id") or "anonymous").strip()

    if not text:
        return jsonify({"error": "text field is required"}), 400

    llm_result = llm_signal.classify(text)
    style_result = stylometric.classify(text)

    llm_score = llm_result["score"]
    style_score = style_result["score"]

    score_result = scoring.combine(llm_score, style_score)
    confidence = score_result["confidence"]
    attribution = score_result["attribution"]

    label_text = labels.generate(attribution, confidence)
    content_id = str(uuid.uuid4())

    audit.log_submission(content_id, creator_id, attribution, confidence, llm_score, style_score)

    return jsonify({
        "content_id": content_id,
        "attribution": attribution,
        "confidence": confidence,
        "label": label_text,
        "signals": {
            "llm_score": llm_score,
            "llm_reasoning": llm_result.get("reasoning", ""),
            "style_score": style_score,
            "style_metrics": style_result.get("metrics", {}),
        },
    })


@app.route("/appeal", methods=["POST"])
def appeal():
    data = request.get_json(silent=True) or {}
    content_id = (data.get("content_id") or "").strip()
    creator_reasoning = (data.get("creator_reasoning") or "").strip()

    if not content_id:
        return jsonify({"error": "content_id is required"}), 400
    if not creator_reasoning:
        return jsonify({"error": "creator_reasoning is required"}), 400

    existing = audit.get_by_content_id(content_id)
    if not existing:
        return jsonify({"error": "content_id not found"}), 404

    if existing.get("status") == "under_review":
        return jsonify({"error": "an appeal is already under review for this content"}), 409

    audit.log_appeal(content_id, creator_reasoning)
    appeal_id = str(uuid.uuid4())

    return jsonify({
        "appeal_id": appeal_id,
        "content_id": content_id,
        "status": "under_review",
        "message": "Your appeal has been received and the content has been flagged for human review.",
    })


@app.route("/log", methods=["GET"])
def log():
    entries = audit.get_recent(20)
    return jsonify({"entries": entries})


if __name__ == "__main__":
    app.run(debug=True)
