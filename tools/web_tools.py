"""Web tools: search, open websites, YouTube, weather, news."""

import webbrowser
import urllib.parse
import json
import requests
from config import WEATHER_API_KEY, NEWS_API_KEY

def web_search(query: str) -> str:
    """Search Google for the query and open browser."""
    url = f"https://www.google.com/search?q={urllib.parse.quote(query)}"
    webbrowser.open(url)
    return f"Searched Google for: {query}"

def open_website(name_or_url: str) -> str:
    """Open a well-known website or any URL."""
    sites = {
        "youtube": "https://youtube.com",
        "facebook": "https://facebook.com",
        "instagram": "https://instagram.com",
        "github": "https://github.com",
        "gmail": "https://gmail.com",
        "whatsapp": "https://web.whatsapp.com",
        "twitter": "https://twitter.com",
        "reddit": "https://reddit.com",
        "linkedin": "https://linkedin.com",
        "netflix": "https://netflix.com",
        "amazon": "https://amazon.com"
    }
    key = name_or_url.lower()
    if key in sites:
        webbrowser.open(sites[key])
        return f"Opened {key}"
    elif key.startswith("http"):
        webbrowser.open(key)
        return f"Opened {key}"
    return f"Unknown website: {name_or_url}"

def play_youtube(song: str) -> str:
    """Play a song/video on YouTube."""
    try:
        import pywhatkit
        pywhatkit.playonyt(song)
        return f"Playing {song} on YouTube"
    except Exception as e:
        return f"Failed to play on YouTube: {e}"

def get_weather(city: str = None) -> str:
    """Get current weather for a city (default: Ilam, Nepal)."""
    if not WEATHER_API_KEY:
        return "Weather API key not configured. Set WEATHER_API_KEY environment variable."
    if not city:
        city = "Ilam"
    url = f"http://api.openweathermap.org/data/2.5/weather?q={city}&appid={WEATHER_API_KEY}&units=metric"
    try:
        resp = requests.get(url, timeout=10)
        data = resp.json()
        if data.get("cod") != 200:
            return f"Weather not found for {city}"
        temp = data['main']['temp']
        feels = data['main']['feels_like']
        desc = data['weather'][0]['description']
        humidity = data['main']['humidity']
        return f"Weather in {city}: {desc}, {temp}°C (feels {feels}°C), humidity {humidity}%"
    except Exception as e:
        return f"Weather error: {e}"

def get_news_headlines(category: str = "general") -> str:
    """Get top news headlines (category: general, technology, sports, etc.)."""
    if not NEWS_API_KEY:
        return "News API key not configured."
    url = f"https://newsapi.org/v2/top-headlines?country=us&category={category}&apiKey={NEWS_API_KEY}"
    try:
        resp = requests.get(url, timeout=10)
        data = resp.json()
        if data.get("status") != "ok":
            return "News unavailable."
        articles = data['articles'][:5]
        if not articles:
            return "No news found."
        headlines = "\n".join(f"- {a['title']}" for a in articles)
        return f"Top {category} headlines:\n{headlines}"
    except Exception as e:
        return f"News error: {e}"