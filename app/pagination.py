import base64
import json
from datetime import datetime


def encode_cursor(ts: datetime, id_val: str) -> str:
    payload = {"ts": ts.isoformat(), "id": id_val}
    return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()


def decode_cursor(cursor: str):
    raw = base64.urlsafe_b64decode(cursor.encode()).decode()
    payload = json.loads(raw)
    return datetime.fromisoformat(payload["ts"]), payload["id"]
