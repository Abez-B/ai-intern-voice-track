"""Fake speech, AI and voice services for the voice track.

They don't do real speech or AI. They wait (time.sleep) about as long as real
cloud services do, and return canned text, so you can work on timing without
API keys.

Rules: don't change the timing numbers marked FIXED. They stand for services
you can't make faster. You may change END_OF_SPEECH_SILENCE_S.
"""
import time

# You MAY change this. How long the mic waits in silence before deciding the
# user has finished talking.
END_OF_SPEECH_SILENCE_S = 0.5 #Earlier 1.5
# FIXED timings (seconds)
_SPEECH_LENGTH_S = 2.0          # how long the user talks each turn
_STT_MODEL_LOAD_S = 0.8         # loading the speech-to-text model
_STT_BASE_S = 0.4               # transcribe(): fixed cost
_STT_PER_AUDIO_S = 0.3          # transcribe(): per second of audio
_STT_STREAM_FINAL_S = 0.2       # streaming: final text after last chunk
_LLM_FIRST_TOKEN_S = 0.6        # time to first token
_LLM_PER_HISTORY_MSG_S = 0.05   # extra wait per message in the history
_LLM_PER_TOKEN_S = 0.03         # each token after the first
_TTS_BASE_S = 0.3               # voice: fixed cost per call
_TTS_PER_CHAR_S = 0.008         # voice: per character
_WEATHER_API_S = 0.9            # weather lookup
_MEMORY_LOAD_S = 0.5            # reading the user's saved memory from disk


class Mic:
    """Pretends to listen to the user. Each call is one spoken turn."""

    def record_until_silence(self, said):
        """Blocks while the user talks, then waits for silence.
        Returns (audio, user_stopped_at). audio is a fake object."""
        time.sleep(_SPEECH_LENGTH_S)
        stopped = time.perf_counter()
        time.sleep(END_OF_SPEECH_SILENCE_S)
        return {"text": said, "seconds": _SPEECH_LENGTH_S}, stopped

    def stream_chunks(self, said, chunk_s=0.25):
        """Yields audio chunks while the user talks (in real time).
        After the last chunk, waits for silence, then yields
        ("end", user_stopped_at)."""
        words = said.split()
        n = max(1, int(_SPEECH_LENGTH_S / chunk_s))
        for i in range(n):
            time.sleep(chunk_s)
            upto = round(len(words) * (i + 1) / n)
            yield ("chunk", " ".join(words[:upto]))
        stopped = time.perf_counter()
        time.sleep(END_OF_SPEECH_SILENCE_S)
        yield ("end", stopped)


class SpeechToText:
    def __init__(self):
        self.loaded = False

    def load_model(self):
        time.sleep(_STT_MODEL_LOAD_S)
        self.loaded = True

    def transcribe(self, audio):
        """Whole-clip transcription. Starts only after recording ends."""
        if not self.loaded:
            raise RuntimeError("call load_model() first")
        time.sleep(_STT_BASE_S + _STT_PER_AUDIO_S * audio["seconds"])
        return audio["text"]

    def transcribe_stream(self, chunks):
        """Streaming transcription. Pass it mic.stream_chunks(...).
        Works on the audio as it arrives; returns final text shortly after
        the user stops. Returns (text, user_stopped_at)."""
        if not self.loaded:
            raise RuntimeError("call load_model() first")
        text, stopped = "", None
        for kind, value in chunks:
            if kind == "chunk":
                text = value
            else:
                stopped = value
        time.sleep(_STT_STREAM_FINAL_S)
        return text, stopped


def _canned_answer(messages):
    last = messages[-1]["content"].lower()
    if "timer" in last:
        return ("Sure, I've set a timer for ten minutes. I'll let you know "
                "when it's done, so go grab that coffee. Anything else you "
                "want me to keep track of while you wait?")
    if "weather" in last:
        weather = next((m["content"] for m in messages
                        if m["role"] == "tool"), None)
        if weather:
            return (f"Right now it's {weather}. Not bad at all. If you're "
                    "heading out later, you probably won't need an umbrella, "
                    "but I'll tell you if that changes.")
        return ("I'd need to check the weather service for that. Want me to "
                "look it up?")
    if "first" in last:
        first = next((m["content"] for m in messages if m["role"] == "user"),
                     "nothing yet")
        return (f"The first thing you asked me was: \"{first}\". The timer "
                "is still running, by the way, about eight minutes left.")
    return "Hmm, I'm not sure about that one. Could you say it another way?"


class LLM:
    def _think(self, messages):
        time.sleep(_LLM_FIRST_TOKEN_S + _LLM_PER_HISTORY_MSG_S * len(messages))
        return _canned_answer(messages).split(" ")

    def complete(self, messages):
        """Returns the whole answer once it is fully written."""
        tokens = self._think(messages)
        time.sleep(_LLM_PER_TOKEN_S * (len(tokens) - 1))
        return " ".join(tokens)

    def stream(self, messages):
        """Yields the answer word by word as it is written."""
        tokens = self._think(messages)
        for i, tok in enumerate(tokens):
            if i:
                time.sleep(_LLM_PER_TOKEN_S)
            yield tok + (" " if i < len(tokens) - 1 else "")


class TextToSpeech:
    def synthesize(self, text):
        """Turns text into audio. Cost grows with the length of the text."""
        time.sleep(_TTS_BASE_S + _TTS_PER_CHAR_S * len(text))
        return {"audio_for": text}


class Speaker:
    """Plays audio. Remembers when the first sound of the turn came out."""

    def __init__(self):
        self.first_sound_at = None

    def new_turn(self):
        self.first_sound_at = None

    def play(self, audio):
        if self.first_sound_at is None:
            self.first_sound_at = time.perf_counter()
        print(f"   assistant: {audio['audio_for']}")


def get_weather(city):
    time.sleep(_WEATHER_API_S)
    return f"28 degrees and clear in {city}"


def load_memory():
    """Reads the user's saved memory from disk."""
    time.sleep(_MEMORY_LOAD_S)
    return {"name": "Sam", "city": "Pune"}
