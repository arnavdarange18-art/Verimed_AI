"""Send Vercel claim verification requests to the model container."""

import os

import requests
from flask import jsonify, request


def forward_verification():
    url = os.environ.get("INFERENCE_URL", "").rstrip("/")
    key = os.environ.get("INFERENCE_SHARED_KEY")
    if not url or not key:
        return jsonify({"error": "The claim verification service is unavailable."}), 503

    try:
        upstream = requests.post(
            f"{url}/api/verify",
            data=request.get_data(),
            headers={
                "Content-Type": request.content_type or "application/octet-stream",
                "Authorization": f"Bearer {key}",
            },
            timeout=(5, 120),
            allow_redirects=False,
        )
        if upstream.status_code not in {200, 400, 413, 422, 500}:
            return jsonify({"error": "The claim verification service is unavailable."}), 502
        return jsonify(upstream.json()), upstream.status_code
    except (requests.RequestException, ValueError):
        return jsonify({"error": "The claim verification service did not respond."}), 502
