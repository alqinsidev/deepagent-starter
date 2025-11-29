from langchain.tools import tool
from langfuse import observe
from ..core.http_client import safe_request

@tool
@observe()
def get_random_joke(category: str = "general") -> str:
    """
    Fetches a random joke from an external API.
    Useful when the user wants to hear a joke or needs cheering up.
    """
    url = "https://official-joke-api.appspot.com/random_joke"
    
    # Example of using the safe_request helper
    data = safe_request("GET", url)
    
    if not data or "error" in data:
        return "Sorry, I couldn't fetch a joke right now."
        
    setup = data.get("setup", "")
    punchline = data.get("punchline", "")
    
    return f"{setup}\n\n{punchline}"

tool = get_random_joke
