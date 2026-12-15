import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

# Load secret keys from your .env file
load_dotenv()


def get_llm(model_name: str = "gpt-6-luna"):
    """
    Creates and returns the AI model.
    - max_retries=2 retries automatically if the internet or API hiccups.
    """
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("OPENAI_API_KEY is missing! Please add it to your .env file.")

    return ChatOpenAI(
        model=model_name,
        reasoning_effort="none",
        max_retries=2,
        timeout=30,
    )