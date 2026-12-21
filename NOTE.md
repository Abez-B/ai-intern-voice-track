# Voice Track Note

## What I built
I built [`fast_loop.py`](fast_loop.py) and tuned `END_OF_SPEECH_SILENCE_S` from `1.5` to `0.5` in [`fake_services.py`](fake_services.py), cutting time-to-first-sound from **7.93s / 8.04s / 7.71s** down to **2.22s / 2.44s / 2.78s** (all under 3s) while logging a per-step breakdown for every turn:
1. **Parallel one-time startup** (`stt.load_model()` + `load_memory()` concurrently in `0.80s` once instead of `1.30s` on every turn).
2. **Streaming STT + speculative tool call**: `stt.transcribe_stream(mic.stream_chunks(...))` overlaps transcription with speech (`0.20s` finalize vs. `1.00s` batch), and a stream wrapper triggers `get_weather()` in a background thread the moment a weather keyword appears in partial chunks (0.00s wait post-speech on Turn 2; skipped entirely on Turns 1 & 3).
3. **LLM-to-TTS sentence pipelining**: `llm.stream()` feeds a worker thread running `tts.synthesize()` + `speaker.play()` per sentence so playback starts right after sentence 1 instead of waiting for all tokens and whole-answer TTS.
4. **Shorter VAD silence (`1.5s -> 0.5s`)**: saves `1.00s` every turn.

## Which change saved the most time
Eliminating per-turn setup and unnecessary/blocking work saved the most (**2.20s/turn**: `0.80s` STT load + `0.50s` memory load + `0.90s` weather wait), closely followed by **streaming STT + sentence-level LLM-to-TTS pipelining** (~`1.9s–2.2s/turn` combined across STT, LLM tail, and TTS of later sentences) and lowering `END_OF_SPEECH_SILENCE_S` (**1.00s/turn**).

## Risk of lowering `END_OF_SPEECH_SILENCE_S`
At `0.5s`, real users who pause briefly mid-thought or to breathe (e.g., *"set a timer for... [0.6s pause] ...ten minutes"*) get cut off early, causing fragmented transcripts and premature assistant replies.

## Ideas for real services (and one more day)
- **Streaming TTS & audio chunks**: stream raw PCM/Opus frames from TTS so playback starts on the first ~100–200ms of audio rather than waiting for full-sentence synthesis.
- **Semantic turn detection (smart VAD)**: combine acoustic energy with a lightweight end-of-turn classifier so complete sentences trigger at ~300–500ms while mid-clause hesitations ("uh...") wait longer.
- **Full-duplex barge-in & history compaction**: allow user speech to interrupt playback, and summarize older turns so `_LLM_PER_HISTORY_MSG_S` stays bounded over long sessions.
- **With one more day**: add TTL caching with background refresh for weather/memory, intent classification for non-keyword queries, and automated latency regression tests.

## What still breaks
- **Implicit weather phrasings** without keywords (e.g., *"do I need a jacket?"*) miss the mid-speech prefetch and pay `+0.90s` post-STT, pushing that turn past `3.0s`.
- **Long conversation history or long first sentences** (>15 words before punctuation, or >10 turns of history) still push time-to-first-sound above `3.0s`.
- **Slow or hesitant speakers** can still be clipped by the fixed `0.5s` silence threshold.
