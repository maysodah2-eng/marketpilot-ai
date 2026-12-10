"""HTTP wrapper (Flask). Any tool that can send a JSON POST can use the agents: n8n, Postman, curl, Streamlit.

    pip install flask pandas
    python -m marketpilot.server            # listens on port 8000 (override with PORT)

Optional protection: set MARKETPILOT_API_KEY and send it in the X-API-Key header.
"""
import os
from flask import Flask, jsonify, request

from marketpilot.api import dispatch, capabilities
from marketpilot.contracts.common import make_error


def create_app():
    app = Flask(__name__)
    app.json.ensure_ascii = False        # keep Arabic readable in responses

    @app.before_request
    def check_key():
        key = os.environ.get("MARKETPILOT_API_KEY")
        if key and request.path != "/health" and request.headers.get("X-API-Key") != key:
            return jsonify(make_error({}, "UNAUTHORIZED", "missing or wrong X-API-Key header")), 401

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"})

    @app.get("/capabilities")
    def caps():
        return jsonify(capabilities())

    @app.post("/agent")
    def agent():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify(make_error({}, "BAD_REQUEST", "send a JSON object with Content-Type: application/json")), 400
        return jsonify(dispatch(body))      # 200 even when status is "error": the outcome is inside the JSON

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
