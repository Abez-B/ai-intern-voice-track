"""A voice assistant loop that works, but slowly. Make it fast.

Run:  python slow_loop.py
"""
import time
from fake_services import (Mic, SpeechToText, LLM, TextToSpeech, Speaker,
                           get_weather, load_memory)

TURNS = [
    "set a timer for ten minutes",
    "what's the weather like outside",
    "what did I ask you first",
]


def run():
    mic, llm, tts, speaker = Mic(), LLM(), TextToSpeech(), Speaker()
    history = []

    for said in TURNS:
        print(f"\nuser: {said}")
        speaker.new_turn()

        # 1. Listen until the user stops talking
        audio, user_stopped_at = mic.record_until_silence(said)

        # 2. Speech to text
        stt = SpeechToText()
        stt.load_model()
        text = stt.transcribe(audio)

        # 3. Context
        memory = load_memory()
        weather = get_weather(memory["city"])

        history.append({"role": "user", "content": text})
        messages = ([{"role": "system",
                      "content": f"You are a helpful buddy for {memory['name']}."},
                     {"role": "tool", "content": weather}] + history)

        # 4. Think
        answer = llm.complete(messages)
        history.append({"role": "assistant", "content": answer})

        # 5. Speak
        speaker.play(tts.synthesize(answer))

        took = speaker.first_sound_at - user_stopped_at
        print(f"   turn took {took:.2f} s")


if __name__ == "__main__":
    run()
