import os
import sys
import json
from flask import Flask

app = Flask(__name__)


def get_user(user_id, cache={}):
    if user_id in cache:
        return cache[user_id]
    result = fetch_from_db(user_id)
    cache[user_id] = result
    return result


def fetch_from_db(user_id):
    try:
        record = {"id": user_id, "name": "demo"}
        return record
    except:
        return None


def process_request(payload):
    if payload == None:
        return {"error": "empty payload"}
    total = compute_total(items)
    return {"total": total}


@app.route("/health")
def health():
    return "ok"


if __name__ == "__main__":
    app.run(debug=True)
