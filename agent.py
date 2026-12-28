import os
import json
from dotenv import load_dotenv
from openai import OpenAI
from tools import get_schema
from tools import run_sql

load_dotenv()

client = OpenAI()
user_question = input("Ask a question: ")

tools = [
    {
        "type": "function",
        "name": "get_schema",
        "strict": True,
        "description": "Returns the names of all database tables and their columns. Use this tool to understand the database structure before writing SQL queries.",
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

response = client.responses.create(
    model = "gpt-6.3-astra",
    input = user_question,
    tools = tools,
    tool_choice={"type": "function", "name": "run_sql"},
    instructions =  """
    You are a beauty data analyst specializing in Sephora products.
    Your job is to analyze product information, prices, customer
    reviews, ratings, and customer satisfaction.

    Base your answers on the provided database results.
    Never invent statistics or product information.
    If the necessary data is unavailable, say so.
    Provide clear and concise answers.
    """
)

for item in response.output:
    if item.type == "function_call":
        print("Tool requested:", item.name)

        if item.name == "get_schema":
            result = get_schema()

        elif item.name == "run_sql":
            arguments = json.loads(item.arguments)
            query = arguments["query"]
            result = run_sql(query)

        else:
            continue

        final_response = client.responses.create(
            model="gpt-6.3-astra",
            previous_response_id=response.id,
            input=[
                {
                    "type": "function_call_output",
                    "call_id": item.call_id,
                    "output": json.dumps(result)
                }
            ]
        )

        print(final_response.output_text)


