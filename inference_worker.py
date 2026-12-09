"""Authenticated model service entry point for the Docker deployment."""

import hmac
import os

from flask import abort, jsonify, request
from app import app

shared_key = os.environ["INFERENCE_SHARED_KEY"].encode()
if not shared_key or not os.environ.get("DATABASE_URL"):
    raise RuntimeError("Inference worker requires INFERENCE_SHARED_KEY and DATABASE_URL")

app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024


@app.before_request
def authorize_inference():
    if request.path == "/api/health":
        return None
    if request.path != "/api/verify":
        abort(404)
    expected = b"Bearer " + shared_key
    if not hmac.compare_digest(request.headers.get("Authorization", "").encode(), expected):
        return jsonify({"error": "Unauthorized"}), 401
