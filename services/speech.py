"""Text-to-Speech and Speech-to-Text using edge-tts and speech_recognition."""

import os
import threading
import asyncio
import tempfile
import time
from pathlib import Path

_pygame_available = False
try:
    import pygame
    pygame.mixer.init()
    _pygame_available = True
except ImportError:
    pass

from config import TTS_VOICE, TTS_RATE, TTS_PITCH

class AudioSystem:
    def __init__(self):
        self.is_speaking = False
        self.stop_flag = False
        self._loop = None
        self._thread = None
        self._queue = []
        self._current = None
    
    def start(self):
        if self._thread and self._thread.is_alive():
            return
        def run():
            self._loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self._loop)
            self._loop.run_forever()
        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
    
    def speak(self, text: str, priority: bool = False):
        if not text:
            return
        if priority:
            self.stop()
        threading.Thread(target=self._speak_sync, args=(text, priority), daemon=True).start()
    
    def _speak_sync(self, text: str, priority: bool):
        if priority and self.is_speaking:
            self.stop()
            time.sleep(0.2)
        self.stop_flag = False
        self.is_speaking = True
        try:
            with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
                tmp_path = tmp.name
            async def _tts():
                import edge_tts
                comm = edge_tts.Communicate(text, TTS_VOICE, rate=TTS_RATE, pitch=TTS_PITCH)
                await comm.save(tmp_path)
            if self._loop is None or self._loop.is_closed():
                asyncio.run(_tts())
            else:
                asyncio.run_coroutine_threadsafe(_tts(), self._loop).result()
            if not self.stop_flag:
                self._play_audio(tmp_path)
        except Exception as e:
            print(f"TTS error: {e}")
        finally:
            self.is_speaking = False
            try:
                Path(tmp_path).unlink()
            except:
                pass
    
    def _play_audio(self, path: str):
        if _pygame_available:
            try:
                pygame.mixer.music.load(path)
                pygame.mixer.music.play()
                while pygame.mixer.music.get_busy() and not self.stop_flag:
                    time.sleep(0.05)
                if self.stop_flag:
                    pygame.mixer.music.stop()
                return
            except:
                pass
        try:
            from playsound import playsound
            if not self.stop_flag:
                playsound(path)
        except:
            pass
    
    def stop(self):
        self.stop_flag = True
        if _pygame_available:
            pygame.mixer.music.stop()
    
    def listen(self, timeout=5, phrase_limit=10) -> str:
        import speech_recognition as sr
        r = sr.Recognizer()
        with sr.Microphone() as source:
            r.adjust_for_ambient_noise(source, duration=0.5)
            try:
                audio = r.listen(source, timeout=timeout, phrase_time_limit=phrase_limit)
                text = r.recognize_google(audio)
                return text.strip()
            except Exception:
                return None

_audio = None
def get_audio():
    global _audio
    if _audio is None:
        _audio = AudioSystem()
        _audio.start()
    return _audio

def speak(text: str):
    get_audio().speak(text)

def listen(timeout=5, phrase_limit=10) -> str:
    return get_audio().listen(timeout, phrase_limit)