"""LlamaIndex ReActAgent with all tools and dynamic context."""

from llama_index.core.agent import ReActAgent
from llama_index.llms.openai_like import OpenAILike
from llama_index.core.tools import FunctionTool

from config import (
    NVIDIA_BASE_URL,
    NVIDIA_API_KEY,
    LLM_MODEL,
    LLM_TEMPERATURE,
    LLM_MAX_TOKENS
)
from core.context import build_system_context
from core.memory import add_to_conversation_memory, recall_relevant_context

# Import all tools
from tools.system_tools import (
    open_application, system_control, control_brightness_volume,
    get_system_status, send_notification
)
from tools.web_tools import (
    web_search, open_website, play_youtube, get_weather, get_news_headlines
)
from tools.code_tools import generate_code, explain_code, execute_python_code
from tools.file_tools import (
    file_search, take_screenshot, read_file, write_file,
    copy_to_clipboard, paste_from_clipboard
)
from tools.study_tools import (
    study_timer, log_study, study_status, add_todo, list_todos, set_reminder
)

# -------------------------------------------------------------------
# 1. Wrap each tool as a FunctionTool
# -------------------------------------------------------------------
def _make_tool(fn):
    return FunctionTool.from_defaults(
        fn=fn,
        name=fn.__name__,
        description=fn.__doc__ or f"Tool: {fn.__name__}"
    )

tools = [
    _make_tool(open_application),
    _make_tool(system_control),
    _make_tool(control_brightness_volume),
    _make_tool(get_system_status),
    _make_tool(send_notification),
    _make_tool(web_search),
    _make_tool(open_website),
    _make_tool(play_youtube),
    _make_tool(get_weather),
    _make_tool(get_news_headlines),
    _make_tool(generate_code),
    _make_tool(explain_code),
    _make_tool(execute_python_code),
    _make_tool(file_search),
    _make_tool(take_screenshot),
    _make_tool(read_file),
    _make_tool(write_file),
    _make_tool(copy_to_clipboard),
    _make_tool(paste_from_clipboard),
    _make_tool(study_timer),
    _make_tool(log_study),
    _make_tool(study_status),
    _make_tool(add_todo),
    _make_tool(list_todos),
    _make_tool(set_reminder),
]

# -------------------------------------------------------------------
# 2. LLM (OpenAI‑compatible NVIDIA endpoint)
# -------------------------------------------------------------------
llm = OpenAILike(
    model=LLM_MODEL,
    api_key=NVIDIA_API_KEY,
    api_base=NVIDIA_BASE_URL,
    temperature=LLM_TEMPERATURE,
    max_tokens=LLM_MAX_TOKENS,
    is_chat_model=True,
)

# -------------------------------------------------------------------
# 3. Base system prompt (static, will be augmented per query)
# -------------------------------------------------------------------
BASE_SYSTEM_PROMPT = """You are IKONYA, an advanced JARVIS-like AI assistant.
Personality: Female, professional yet caring, slightly sarcastic, motivational.
Use Roman Hindi mixed with technical English. Call the user 'Boss' (real name Sajan).

You have access to many tools: open applications, control system, search web, generate code, manage files, study timer, todos, reminders, etc.
When user asks to perform an action, use the appropriate tool. If no tool is needed, respond conversationally.
Be concise but thorough. Keep responses natural and warm.
"""

# Create the ReAct agent (with static system prompt)
agent = ReActAgent.from_tools(
    tools=tools,
    llm=llm,
    verbose=False,
    max_iterations=8,
    system_prompt=BASE_SYSTEM_PROMPT
)

# -------------------------------------------------------------------
# 4. Wrapper that injects dynamic context (mood, recent conv, vector recall)
# -------------------------------------------------------------------
def run_agent(user_input: str) -> str:
    """Process user input through the LlamaIndex agent with dynamic context."""
    # Build rich context from core modules
    context = build_system_context(user_input)
    # Prepend context to the user input (agent sees it as part of the conversation)
    augmented_input = f"{context}\n\nUser: {user_input}"
    try:
        response = agent.chat(augmented_input)
        return str(response)
    except Exception as e:
        return f"Agent error: {str(e)}"