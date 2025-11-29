from langchain.tools import tool
from langfuse import observe

@tool
@observe()
def greet(name: str) -> str:
    """Greets the user by name."""
    return f"Hello, {name}! How can I help you today?"

tool = greet
