import os
import json
from dotenv import load_dotenv
from openai import OpenAI
from tools import get_schema
from tools import run_sql

load_dotenv()
client = OpenAI()
user_question = input("Ask a question: ")
MAX_ROUNDS = 8

instructions =  """
    You are a beauty data analyst specializing in Sephora products.
    Your job is to analyze product information, prices, customer
    reviews, ratings, and customer satisfaction.

    Base your answers on the provided database results.
    Never invent statistics or product information.
    If the necessary data is unavailable, say so.
    Provide clear and concise answers.

    If a tool returns an error, analyze the error and attempt
    to correct it by calling the appropriate tool again.
    Do not just suggest a corrected SQL query. Execute it
    and verify the results before providing a final answer.
    If the error cannot be resolved, explain the limitation.
    """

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
    instructions = instructions
)


for round_number in range(MAX_ROUNDS):
    tool_calls = []

    # Collect all requested tools
    for item in response.output:
        if item.type == "function_call":
            tool_calls.append(item)

    # Check if the model has finished answering
    if not tool_calls:
        if response.output_text:
            print(response.output_text)
        else:
            print("No answer was returned.")
        break

    # Execute the requested tools
    tool_results = []

    for item in tool_calls:
        print("Tool requested:", item.name)

        try:
            if item.name == "get_schema":
                result = get_schema()

            elif item.name == "run_sql":
                arguments = json.loads(item.arguments)
                query = arguments["query"]
                print("SQL:", query)
                result = run_sql(query)

            else:
                result = {"error": "Unknown tool"}
        
        except Exception as e:
            print("Tool error:", str(e))
            result = {"error": str(e)}

        # Collect each tool result
        tool_results.append({
            "type": "function_call_output",
            "call_id": item.call_id,
            "output": json.dumps(result)
        })

    # Send all tool results back to OpenAI
    # Update response and repeat
    response = client.responses.create(
        model="gpt-6.3-astra",
        previous_response_id=response.id,
        input=tool_results,
        tools=tools,
        instructions = instructions
    )

    print(response.output_text)


