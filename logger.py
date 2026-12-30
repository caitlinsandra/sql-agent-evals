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
    usage = response.usage

    log_event(run_id, {
        "event": "model_call",
        "round": round_number,
        "duration_seconds": model_duration,
        "input_tokens": usage.input_tokens if usage else None,
        "output_tokens": usage.output_tokens if usage else None,
        "total_tokens": usage.total_tokens if usage else None,
        "tool_requests": [
            {"name": item.name, "arguments": item.arguments}
            for item in response.output
            if item.type == "function_call"
        ],
        "response_text": response.output_text
    })

def log_tool_call(run_id, round_number, tool_name, arguments, result, tool_duration):
    error = None

    if isinstance(result, dict):
        error = result.get("error")
        rows = result.get("rows", [])

        result_summary = {
            "columns": result.get("columns", []),
            "row_count": len(rows),
            "preview": rows[:3],
            "truncated": result.get("truncated", False)
        }
    else:
        result_summary = result

    log_event(run_id, {
        "event": "tool_call",
        "round": round_number,
        "tool_name": tool_name,
        "arguments": arguments,
        "duration_seconds": tool_duration,
        "result_summary": result_summary,
        "error": error
    })