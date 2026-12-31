import os
import json
import uuid
import time
from config import DATABASES, get_database
from dotenv import load_dotenv
from openai import OpenAI, APIError
from tools import get_schema
from tools import run_sql
from logger import log_event, log_model_call, log_tool_call

load_dotenv()

_openai_client = None


class MissingOpenAICredentialsError(RuntimeError):
    """Raised when a real model call is attempted without OpenAI credentials."""


def get_client():
    """Return the OpenAI client, creating it only for real model execution."""
    global _openai_client
    if _openai_client is not None:
        return _openai_client

    load_dotenv()
    api_key = os.getenv("OPENAI_API_KEY") or os.getenv("OPENAI_ADMIN_KEY")
    if not api_key:
        raise MissingOpenAICredentialsError(
            "Missing OpenAI credentials. Set OPENAI_API_KEY or OPENAI_ADMIN_KEY, "
            "or add the key to a .env file, before running the agent."
        )

    _openai_client = OpenAI()
    return _openai_client


class _LazyResponses:
    """Stand-in for client.responses so tests can patch create without a key."""

    def create(self, **kwargs):
        return get_client().responses.create(**kwargs)


class _LazyOpenAIClient:
    """Import-safe client proxy. The real OpenAI client is created on first use."""

    def __init__(self):
        self.responses = _LazyResponses()

    def __getattr__(self, name):
        return getattr(get_client(), name)


client = _LazyOpenAIClient()

MAX_ROUNDS = 8
MODEL_NAME = "gpt-6.3-astra"

GENERAL_INSTRUCTIONS = """
You are a data analytics agent that answers natural-language questions by analyzing relational databases. 
Use the available tools to inspect the database schema, generate SQL queries, and analyze query results. 
Understand the database structure before writing SQL queries. Base your answers on the provided database results. 
Never invent statistics, records, or information. If the necessary data is unavailable, say so.
Only execute read-only SQL queries. Never modify or delete database records.
Provide clear and concise answers. Follow the user's requested filters, ranking, and precision.
If a tool returns an error, analyze the error and attempt to correct it by calling the appropriate tool again.
Do not just suggest a corrected SQL query. Execute it and verify the results before providing a final answer. 
If the error cannot be resolved, explain the limitation.
"""

tools = [
    {
        "type": "function",
        "name": "get_schema",
        "strict": True,
        "description": "Returns table names, column names, data types, and primary key information. Use this tool to understand the database structure before writing SQL queries.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "run_sql",
        "strict": True,
        "description": "Executes read-only SQL queries against the database and returns the results.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The SQL query to execute against the database.",
                },
            },
            "required": ["query"],
             "additionalProperties": False,
        },
    }
]


def call_model(run_id, round_number, **kwargs):
    model_start = time.perf_counter()

    try:
        response = client.responses.create(**kwargs)

    except APIError as e:
        model_duration = time.perf_counter() - model_start

        log_event(run_id, {
            "event": "api_error",
            "round": round_number,
            "duration_seconds": model_duration,
            "error": str(e)
        })

        return None

    model_duration = time.perf_counter() - model_start
    log_model_call(run_id, round_number, response, model_duration)

    return response


def run_agent(question: str, verbose: bool = False,  database_name: str = "beauty") -> dict:
    """Run the tool-using agent for one natural-language question.
    Returns structured run metadata. Does not read CLI input.
    """
    database = get_database(database_name)
    db_path = database["path"]
    instructions = GENERAL_INSTRUCTIONS + "\n" + database["context"]

    run_id = str(uuid.uuid4())
    start_time = time.perf_counter()
    total_input_tokens = 0
    total_output_tokens = 0
    total_tokens = 0
    sql_queries = []
    sql_results = []
    errors = []

    log_event(run_id, {
        "event": "run_start",
        "question": question,
    })

    # FIRST API CALL
    response = call_model(
        run_id,
        0,
        model=MODEL_NAME,
        input=question,
        tools=tools,
        instructions=instructions
    )

    if response is None:
        if verbose:
            print("Unable to communicate with OpenAI.")

        total_duration = time.perf_counter() - start_time
        errors.append("Unable to communicate with OpenAI.")

        log_event(run_id, {
            "event": "run_end",
            "final_answer": None,
            "rounds_used": 0,
            "duration_seconds": total_duration,
            "total_input_tokens": 0,
            "total_output_tokens": 0,
            "total_tokens": 0,
            "hit_limit": False,
            "status": "api_error"
        })

        return {
            "run_id": run_id,
            "final_answer": None,
            "sql_queries": sql_queries,
            "sql_results": sql_results,
            "duration_seconds": total_duration,
            "input_tokens": 0,
            "output_tokens": 0,
            "total_tokens": 0,
            "tool_rounds": 0,
            "status": "api_error",
            "errors": errors,
            "hit_limit": False,
            "first_call_failed": True,
        }

    if response.usage is not None:
        total_input_tokens += response.usage.input_tokens
        total_output_tokens += response.usage.output_tokens
        total_tokens += response.usage.total_tokens

    final_answer = None
    rounds_used = 0
    hit_limit = False

    for round_number in range(MAX_ROUNDS):
        tool_calls = []

        # Collect all requested tools
        for item in response.output:
            if item.type == "function_call":
                tool_calls.append(item)

        # Check if the model has finished answering
        if not tool_calls:
            if response.output_text:
                final_answer = response.output_text
            else:
                final_answer = "No answer was returned."

            if verbose:
                print(final_answer)
            break

        # Execute the requested tools
        rounds_used += 1
        tool_results = []

        for item in tool_calls:
            if verbose:
                print("Tool requested:", item.name)

            tool_start = time.perf_counter()
            arguments = {}

            try:
                if item.name == "get_schema":
                    result = get_schema(db_path)

                elif item.name == "run_sql":
                    arguments = json.loads(item.arguments)
                    query = arguments["query"]
                    if verbose:
                        print("SQL:", query)
                    result = run_sql(query, db_path)
                    sql_queries.append(query)
                    sql_results.append(result)

                else:
                    result = {"error": "Unknown tool"}

            except Exception as e:
                if verbose:
                    print("Tool error:", str(e))
                result = {"error": str(e)}
                errors.append(str(e))
                if item.name == "run_sql":
                    query = arguments.get("query") if isinstance(arguments, dict) else None
                    if query is not None:
                        sql_queries.append(query)
                        sql_results.append(result)

            tool_duration = time.perf_counter() - tool_start

            if isinstance(result, dict) and result.get("error"):
                errors.append(result["error"])

            log_tool_call(
                run_id,
                round_number,
                item.name,
                arguments,
                result,
                tool_duration
            )

            # Collect each tool result
            tool_results.append({
                "type": "function_call_output",
                "call_id": item.call_id,
                "output": json.dumps(result)
            })

        # SECOND API CALL
        # Send all tool results back to OpenAI
        response = call_model(
            run_id,
            round_number + 1,
            model=MODEL_NAME,
            previous_response_id=response.id,
            input=tool_results,
            tools=tools,
            instructions=instructions
        )

        if response is None:
            final_answer = "Unable to communicate with OpenAI."
            errors.append(final_answer)
            if verbose:
                print(final_answer)
            break

        if response.usage is not None:
            total_input_tokens += response.usage.input_tokens
            total_output_tokens += response.usage.output_tokens
            total_tokens += response.usage.total_tokens

    else:
        if any(item.type == "function_call" for item in response.output):
            hit_limit = True
            final_answer = "Maximum tool rounds reached. Unable to complete the request."
        elif response.output_text:
            final_answer = response.output_text
        else:
            final_answer = "No answer was returned."

        if verbose:
            print(final_answer)

    total_duration = time.perf_counter() - start_time

    status = "api_error" if response is None else (
        "round_limit" if hit_limit else "completed"
    )

    log_event(run_id, {
        "event": "run_end",
        "final_answer": final_answer,
        "rounds_used": rounds_used,
        "duration_seconds": total_duration,
        "total_input_tokens": total_input_tokens,
        "total_output_tokens": total_output_tokens,
        "total_tokens": total_tokens,
        "hit_limit": hit_limit,
        "status": status
    })

    return {
        "run_id": run_id,
        "final_answer": final_answer,
        "sql_queries": sql_queries,
        "sql_results": sql_results,
        "duration_seconds": total_duration,
        "input_tokens": total_input_tokens,
        "output_tokens": total_output_tokens,
        "total_tokens": total_tokens,
        "tool_rounds": rounds_used,
        "status": status,
        "errors": errors,
        "hit_limit": hit_limit,
        "first_call_failed": False,
    }


if __name__ == "__main__":
    print("Available databases:")

    for key, value in DATABASES.items():
        print(f"- {key}: {value['name']}")

    database_name = input("Select a database: ").strip().lower()

    if database_name not in DATABASES:
        print(f"Unknown database: {database_name}")
        raise SystemExit(1)

    user_question = input("Ask a question: ")

    result = run_agent(
        user_question,
        verbose=True,
        database_name=database_name
    )

    if result.get("first_call_failed"):
        raise SystemExit(1)

