import os
import json
import uuid
from datetime import datetime, timezone

LOG_PATH = "logs/agent.jsonl"
os.makedirs("logs", exist_ok=True)

def log_event(run_id: str, event: dict):
    event["run_id"] = run_id
    event["timestamp"] = datetime.now(timezone.utc).isoformat()
    
    with open(LOG_PATH, "a", encoding="utf-8") as file:
        json_line = json.dumps(event)
        file.write(json_line + "\n")

def log_model_call(run_id, round_number, response, model_duration):
    log_event(run_id, {
        "event": "model_call",
        "round": round_number,
        "duration_seconds": model_duration,
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
        "total_tokens": response.usage.total_tokens
    })