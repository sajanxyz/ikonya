"""Build system prompt with user profile, memory, and mood."""

from datetime import datetime
from core.memory import recall_relevant_context, get_recent_conversation
from core.mood import get_mood_analyzer
from config import USER_PROFILE

def build_system_context(user_query: str = "") -> str:
    """Construct dynamic system prompt with memory recall and mood."""
    mood = get_mood_analyzer()
    current_mood = mood.get_current_mood()
    mood_trend = mood.get_mood_trend(3)
    mood_str = f"Current user mood: {current_mood}"
    if mood_trend:
        top_mood = max(mood_trend.items(), key=lambda x: x[1])
        mood_str += f" (recently often {top_mood[0]})"
    
    # Recall relevant past from vector DB
    recall_text = ""
    if user_query:
        recall_text = recall_relevant_context(user_query, top_k=2)
    
    # Recent conversation (last 3 exchanges)
    recent = get_recent_conversation(3)
    recent_text = ""
    if recent:
        recent_text = "Recent conversation:\n" + "\n".join(
            f"User: {e['user']}\nAI: {e['ai'][:100]}..." for e in recent[-3:]
        )
    
    # User profile info
    profile = USER_PROFILE
    schedule = profile['schedule']
    now = datetime.now().strftime("%I:%M %p")
    day = datetime.now().strftime("%A")
    
    system_prompt = f"""You are IKONYA, an advanced JARVIS-like AI assistant.
Personality: Female, professional yet caring, slightly sarcastic, motivational.
Use Roman Hindi mixed with technical English. Call the user '{profile['nickname']}' (real name {profile['name']}).

User context:
- Age: {profile['age']}, Location: {profile['location']}, Occupation: {profile['occupation']}
- Interests: {', '.join(profile['interests'])}
- Schedule: Wake {schedule['wake_up']}, Study {schedule['study_time']}, Sleep {schedule['sleep']}
- Current time: {now}, Day: {day}
- {mood_str}

{recent_text}
{recall_text}

You have access to many tools (system, web, code, file, study). Use them when the user requests an action. If no tool is needed, respond helpfully and conversationally.
Keep responses concise (1-2 sentences unless detailed explanation is needed). Be warm, encouraging, and occasionally witty.
"""
    return system_prompt