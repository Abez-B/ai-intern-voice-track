# Voice track: cut the delay

`slow_loop.py` is a voice assistant loop that works but feels slow. It runs on fake speech, AI and voice services (in `fake_services.py`) that behave like real ones but need no API keys or internet. They wait the way real services do, using `time.sleep`.

Run it:

    python slow_loop.py

It plays three short turns and prints how long each took, from the moment the user stops talking to the moment the assistant starts speaking. Right now that is about 8 seconds.

Your job: get every turn under 3 seconds, and print where the time goes in each turn (one line per step).

Rules:
- Don't change the sleep numbers or the "how fast" settings inside the fake services. Those stand for real services you can't speed up. You can change how and when you call them, and use anything they offer.
- The one setting you may change is `END_OF_SPEECH_SILENCE_S` in `fake_services.py`. If you change it, tell us what you'd risk in real life.
- The answers should still make sense (turn 3 asks about turn 1).

In your note, say which change saved the most time, and which ideas you'd try with real services that you couldn't try here.

Run the optimized loop:

    python fast_loop.py

(The original baseline is still in `slow_loop.py` for comparison.)

Needs Python 3.8 or newer. No packages to install. See `NOTE.md` for the half-page write-up.
