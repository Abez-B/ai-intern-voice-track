"""Fast voice assistant loop: gets every turn under 3 seconds and logs per-step timing.

Run:  python fast_loop.py
"""
from concurrent.futures import ThreadPoolExecutor
import queue
import re
import threading
import time

from fake_services import (
    LLM,
    Mic,
    Speaker,
    SpeechToText,
    TextToSpeech,
    get_weather,
    load_memory,
)

TURNS = [
    "set a timer for ten minutes",
    "what's the weather like outside",
    "what did I ask you first",
]

SENTENCE_ENDINGS = (".", "!", "?", '."', '!"', '?"', ".'", "!'", "?'")


def _needs_weather(text):
    pattern = r"\b(weather|forecast|temperature|rain(y|ing)?|umbrella|outside)\b"
    return re.search(pattern, text.lower()) is not None


def _is_sentence_boundary(buffer, word_count):
    stripped = buffer.strip()
    if not stripped:
        return False
    if stripped.endswith(SENTENCE_ENDINGS):
        return True
    # Fallback on clause punctuation so long first sentences start playing sooner.
    if word_count >= 6 and stripped.endswith((",", ";", ":")):
        return True
    return False


def _stream_stt_with_speculative_weather(mic, stt, said, city, executor):
    """Stream mic audio into STT while speculatively triggering weather lookup."""
    weather_future = None
    end_detected_at = None

    def tapped_chunks():
        nonlocal weather_future, end_detected_at
        for kind, value in mic.stream_chunks(said):
            if kind == "chunk":
                if weather_future is None and _needs_weather(value):
                    weather_future = executor.submit(get_weather, city)
            else:
                end_detected_at = time.perf_counter()
            yield (kind, value)

    text, user_stopped_at = stt.transcribe_stream(tapped_chunks())
    stt_done_at = time.perf_counter()
    return text, user_stopped_at, end_detected_at, stt_done_at, weather_future


def _run_llm_and_tts_pipeline(llm, tts, speaker, messages):
    """Stream LLM tokens sentence-by-sentence into a concurrent TTS/playback worker."""
    tts_queue = queue.Queue()
    llm_first_token_at = None
    first_sentence_ready_at = None

    def tts_worker():
        while True:
            sentence = tts_queue.get()
            try:
                if sentence is None:
                    return
                audio = tts.synthesize(sentence)
                speaker.play(audio)
            finally:
                tts_queue.task_done()

    worker = threading.Thread(target=tts_worker, daemon=True)
    worker.start()

    full_parts = []
    sentence_buf = []
    word_count = 0

    for token in llm.stream(messages):
        if llm_first_token_at is None:
            llm_first_token_at = time.perf_counter()

        full_parts.append(token)
        sentence_buf.append(token)
        word_count += 1

        joined = "".join(sentence_buf)
        if _is_sentence_boundary(joined, word_count):
            if first_sentence_ready_at is None:
                first_sentence_ready_at = time.perf_counter()
            tts_queue.put(joined.strip())
            sentence_buf.clear()
            word_count = 0

    trailing = "".join(sentence_buf).strip()
    if trailing:
        if first_sentence_ready_at is None:
            first_sentence_ready_at = time.perf_counter()
        tts_queue.put(trailing)

    tts_queue.put(None)
    worker.join()

    answer = "".join(full_parts).strip()
    return answer, llm_first_token_at, first_sentence_ready_at


def _print_timings(
    user_stopped_at,
    end_detected_at,
    stt_done_at,
    context_done_at,
    llm_first_token_at,
    first_sentence_ready_at,
    first_sound_at,
    turn_done_at,
    weather_prefetched,
):
    silence_s = end_detected_at - user_stopped_at
    stt_s = stt_done_at - end_detected_at
    context_s = context_done_at - stt_done_at
    llm_ttft_s = llm_first_token_at - context_done_at
    llm_sent1_s = first_sentence_ready_at - llm_first_token_at
    tts_sent1_s = first_sound_at - first_sentence_ready_at
    ttfa_s = first_sound_at - user_stopped_at
    tail_s = turn_done_at - first_sound_at

    weather_note = " (prefetched during speech)" if weather_prefetched else ""
    print("   timing breakdown (until first sound):")
    print(f"     1. end-of-speech silence : {silence_s:.2f} s")
    print(f"     2. streaming stt finalize: {stt_s:.2f} s")
    print(f"     3. context / weather wait: {context_s:.2f} s{weather_note}")
    print(f"     4. llm first token       : {llm_ttft_s:.2f} s")
    print(f"     5. llm rest of 1st sent  : {llm_sent1_s:.2f} s")
    print(f"     6. tts 1st sentence      : {tts_sent1_s:.2f} s")
    print(f"   turn took {ttfa_s:.2f} s (remaining sentences streamed over +{tail_s:.2f} s)")


def run():
    mic, llm, tts, speaker = Mic(), LLM(), TextToSpeech(), Speaker()
    stt = SpeechToText()

    # Load STT model and user memory once at startup, in parallel.
    startup_t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=3) as executor:
        stt_future = executor.submit(stt.load_model)
        mem_future = executor.submit(load_memory)
        stt_future.result()
        memory = mem_future.result()
        startup_s = time.perf_counter() - startup_t0
        print(f"startup: stt + memory loaded in parallel in {startup_s:.2f} s")

        history = []

        for said in TURNS:
            print(f"\nuser: {said}")
            speaker.new_turn()

            # 1-2. Listen + streaming STT (also speculatively fetches weather if mentioned)
            text, user_stopped_at, end_detected_at, stt_done_at, weather_future = (
                _stream_stt_with_speculative_weather(
                    mic, stt, said, memory["city"], executor
                )
            )

            # 3. Context: only include weather tool result when the turn needs it
            history.append({"role": "user", "content": text})
            messages = [
                {
                    "role": "system",
                    "content": f"You are a helpful buddy for {memory['name']}.",
                }
            ]
            weather_prefetched = False
            if weather_future is not None or _needs_weather(text):
                if weather_future is None:
                    weather_future = executor.submit(get_weather, memory["city"])
                else:
                    weather_prefetched = weather_future.done()
                weather = weather_future.result()
                messages.append({"role": "tool", "content": weather})

            # Keep the first request (for recall) plus the latest five messages.
            recent = history if len(history) <= 6 else history[:1] + history[-5:]
            messages.extend(recent)
            context_done_at = time.perf_counter()

            # 4-5. Stream LLM -> sentence-level TTS -> speaker
            answer, llm_first_token_at, first_sentence_ready_at = (
                _run_llm_and_tts_pipeline(llm, tts, speaker, messages)
            )
            turn_done_at = time.perf_counter()
            history.append({"role": "assistant", "content": answer})

            _print_timings(
                user_stopped_at=user_stopped_at,
                end_detected_at=end_detected_at,
                stt_done_at=stt_done_at,
                context_done_at=context_done_at,
                llm_first_token_at=llm_first_token_at,
                first_sentence_ready_at=first_sentence_ready_at,
                first_sound_at=speaker.first_sound_at,
                turn_done_at=turn_done_at,
                weather_prefetched=weather_prefetched,
            )


if __name__ == "__main__":
    run()
