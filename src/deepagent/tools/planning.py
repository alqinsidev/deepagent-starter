from langchain.tools import tool
from langfuse import observe

from langchain_google_genai import ChatGoogleGenerativeAI

@tool
@observe(as_type="generation")
def daily_activity_planner(preferences: str) -> str:
    """
    Generates a simple daily activity plan based on user preferences.
    Input should be a string describing what the user likes or wants to do.
    """
    llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", temperature=0.7)
    response = llm.invoke(f"Create a simple daily activity plan based on these preferences: {preferences}")
    return response.content

tool = daily_activity_planner
