import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

client = OpenAI()
user_question = input("Ask a question: ")

response = client.responses.create(
    model = "gpt-6.3-astra",
    input = user_question,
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

print(response.output_text)
