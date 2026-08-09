

import audioop
import os
import threading
import asyncio
import tempfile
import time
from queue import Empty, Queue
from pathlib import Path

_pygame_available = False
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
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
        
        try:
            import sounddevice as sd
            import speech_recognition as sr
        except ImportError as error:
            print("Speech recognition requires sounddevice and SpeechRecognition. Run pip install -r requirements.txt.")
            return None

        sample_rate = 16_000
        sample_width = 2
        silence_seconds = 0.8
        energy_threshold = 180
        chunks: Queue[bytes] = Queue()

        def callback(indata, frames, callback_time, status) -> None:
            if status:
                return
            chunks.put(bytes(indata))

        started = False
        audio_parts: list[bytes] = []
        silent_for = 0.0
        wait_deadline = time.monotonic() + max(0.1, float(timeout))
        phrase_deadline: float | None = None
        try:
            with sd.RawInputStream(
                samplerate=sample_rate,
                blocksize=1024,
                channels=1,
                dtype="int16",
                callback=callback,
            ):
                while True:
                    now = time.monotonic()
                    if not started and now >= wait_deadline:
                        return None
                    if phrase_deadline is not None and now >= phrase_deadline:
                        break
                    try:
                        chunk = chunks.get(timeout=0.1)
                    except Empty:
                        continue
                    duration = len(chunk) / (sample_rate * sample_width)
                    energy = audioop.rms(chunk, sample_width)
                    if not started:
                        if energy < energy_threshold:
                            continue
                        started = True
                        phrase_deadline = time.monotonic() + max(0.1, float(phrase_limit))
                    audio_parts.append(chunk)
                    if energy < energy_threshold:
                        silent_for += duration
                        if silent_for >= silence_seconds:
                            break
                    else:
                        silent_for = 0.0
        except Exception as error:
            print(f"Microphone capture error: {error}")
            return None
        if not audio_parts:
            return None
        try:
            audio = sr.AudioData(b"".join(audio_parts), sample_rate, sample_width)
            return sr.Recognizer().recognize_google(audio).strip()
        except (sr.UnknownValueError, sr.RequestError):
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
