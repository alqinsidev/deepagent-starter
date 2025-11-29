import os
import time
import uuid
import json
from langchain_google_genai import ChatGoogleGenerativeAI
from deepagents import create_deep_agent
from langfuse.langchain import CallbackHandler
from langfuse import observe
from langgraph.checkpoint.memory import MemorySaver
from .core.config import settings
from .core.logger import logger
from .core.loader import load_tools

def create_event(event_type: str, data: dict) -> dict:
    return {
        "event": event_type,
        "data": json.dumps(data)
    }

# Initialize Langfuse Callback
langfuse_handler = None
if settings.LANGFUSE_PUBLIC_KEY and settings.LANGFUSE_SECRET_KEY:
    os.environ["LANGFUSE_SECRET_KEY"] = settings.LANGFUSE_SECRET_KEY
    os.environ["LANGFUSE_HOST"] = settings.LANGFUSE_HOST or "https://cloud.langfuse.com"

    langfuse_handler = CallbackHandler(
        public_key=settings.LANGFUSE_PUBLIC_KEY
    )
    logger.info("Langfuse integration enabled.")
else:
    logger.warning("Langfuse credentials not found. Tracing disabled.")

# Initialize Gemini Model
if not settings.GOOGLE_API_KEY:
    logger.warning("GOOGLE_API_KEY not found in environment variables.")

llm = ChatGoogleGenerativeAI(
    model=settings.MODEL_NAME, 
    temperature=settings.TEMPERATURE,
    google_api_key=settings.GOOGLE_API_KEY
)

# Define Tools
# Dynamically load tools from the 'tools' package
tools = load_tools()
logger.info(f"Initialized agent with {len(tools)} tools")

# Initialize Memory
memory = MemorySaver()

# Create Deep Agent
# create_deep_agent returns a compiled LangGraph graph
graph = create_deep_agent(
    model=llm,
    tools=tools,
    system_prompt="You are a helpful Deep Agent. You must use your tools to answer questions. If the user asks to greet someone, use the greet tool.",
    checkpointer=memory
)

@observe(capture_output=False)
async def stream_agent_response(input_text: str, thread_id: str = "default"):
    """
    Generates a stream of responses from the agent using astream_events for token streaming.
    """
    # DeepAgents expects a dictionary with "messages" or just a list of messages
    # It handles the internal state (plan, file_system, etc.) automatically
    
    logger.info(f"Processing request: {input_text} (thread_id: {thread_id})")
    
    callbacks = []
    if langfuse_handler:
        callbacks.append(langfuse_handler)
        
    config = {"configurable": {"thread_id": thread_id}, "callbacks": callbacks}
    
    # Message Start
    msg_id = f"msg_{uuid.uuid4()}"
    yield create_event("message_start", {
        "type": "message_start",
        "message": {
            "id": msg_id,
            "type": "message",
            "role": "assistant",
            "content": [],
            "model": settings.MODEL_NAME,
            "stop_reason": None,
            "stop_sequence": None,
            "usage": {"input_tokens": 0, "output_tokens": 0} # Placeholder
        }
    })
    
    # Content Block Start
    yield create_event("content_block_start", {
        "type": "content_block_start",
        "index": 0,
        "content_block": {
            "type": "text",
            "text": ""
        }
    })
    
    async for event in graph.astream_events(
        {"messages": [("user", input_text)]},
        version="v1",
        config=config
    ):
        kind = event["event"]
        # logger.debug(f"Event kind: {kind}")
        
        if kind == "on_chat_model_stream":
            chunk = event["data"]["chunk"]
            content = chunk.content
            if content:
                text_content = ""
                if isinstance(content, list):
                    for item in content:
                        if isinstance(item, dict) and "text" in item:
                            text_content += item["text"]
                        elif isinstance(item, str):
                            text_content += item
                        else:
                            text_content += str(item)
                elif isinstance(content, dict) and "text" in content:
                    text_content = content["text"]
                else:
                    text_content = str(content)
                
                if text_content:
                    yield create_event("content_block_delta", {
                        "type": "content_block_delta",
                        "index": 0,
                        "delta": {
                            "type": "text_delta",
                            "text": text_content
                        }
                    })
        
        elif kind == "on_tool_start":
            # For this format, we'll just stream tool calls as text for now
            # to ensure they are visible.
            tool_msg = f"\n[Tool Call: {event['name']}]\n"
            yield create_event("content_block_delta", {
                "type": "content_block_delta",
                "index": 0,
                "delta": {
                    "type": "text_delta",
                    "text": tool_msg
                }
            })
            
    # Content Block Stop
    yield create_event("content_block_stop", {
        "type": "content_block_stop",
        "index": 0
    })
    
    # Message Delta (Stop Reason)
    yield create_event("message_delta", {
        "type": "message_delta",
        "delta": {
            "stop_reason": "end_turn",
            "stop_sequence": None
        },
        "usage": {
            "output_tokens": 0 # Placeholder
        }
    })

    # Message Stop
    yield create_event("message_stop", {
        "type": "message_stop"
    })
