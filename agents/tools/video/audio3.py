"""Sound for the 25-second "first week" reel: UI foley + a track with a drop.

Everything is synthesised, nothing downloaded — but nothing is a bare sine
either. Keys are noise transients through a resonant body, the kick has a
pitch drop and a click, the bass is detuned saws under a moving filter, the
hats are shaped noise, and the whole bed ducks against the kick.

    python audio3.py events.json 25.0 out.wav
"""
import sys, json, math
import numpy as np

SR = 48000
events = json.load(open(sys.argv[1]))
DUR = float(sys.argv[2])
OUT = sys.argv[3] if len(sys.argv) > 3 else "flow_audio.wav"
N = int(SR * (DUR + 1.0))
bed = np.zeros((N, 2), dtype=np.float32)
fx = np.zeros((N, 2), dtype=np.float32)
rng = np.random.default_rng(42)

import os
BPM = 120.0
BEAT = 60.0 / BPM
# the film's structure; the defaults are the 25-s "first week" reel, other films override by env
DROP_AT = float(os.environ.get("A3_DROP", 13.55))      # "Week 1 is set."
BUILD_FROM = float(os.environ.get("A3_BUILD", 4.3))
END_HIT = float(os.environ.get("A3_END", 21.0))
LOCKUP = float(os.environ.get("A3_LOCKUP", 22.6))
START = float(os.environ.get("A3_START", 0.0))         # before this only a low pad plays: no arp, no drums


def heart(vel=1.0):
    """a heartbeat: two soft low thumps, the second a little quieter"""
    n = int(SR * 0.5); t = t_(n); x = np.zeros(n)
    for k, off in enumerate((0.0, 0.13)):
        i = int(off * SR); m = n - i; tt = t_(m)
        f = 58 + 40 * np.exp(-tt * 30)
        x[i:] += np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * (14 if k == 0 else 18)) * (1.0 if k == 0 else 0.7)
    return np.tanh(x * 1.4) * 0.5 * vel


def off_blip(vel=1.0):
    """a start dying: a short falling blip with a click, like something switching off"""
    n = int(SR * 0.16); t = t_(n)
    f = 900 * np.exp(-t * 22) + 180
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 26)
    x += rng.standard_normal(n) * np.exp(-t * 600) * 0.25
    return x * 0.42 * vel


# ── primitives ────────────────────────────────────────────────────────────────
def t_(n):
    return np.arange(n, dtype=np.float64) / SR


def env_ad(n, a=0.002, d=0.1, curve=3.0):
    at = max(1, int(SR * a)); dt = max(1, n - at)
    return np.concatenate([np.linspace(0, 1, at), (1 - np.linspace(0, 1, dt)) ** curve])[:n]


def lp1(x, fc):
    """one-pole lowpass; fc may be an array for a sweep. Loop — buffers are short."""
    if np.isscalar(fc):
        a = math.exp(-2 * math.pi * fc / SR)
        y = np.empty_like(x); acc = 0.0
        for i in range(len(x)):
            acc = (1 - a) * x[i] + a * acc; y[i] = acc
        return y
    y = np.empty_like(x); acc = 0.0
    a = np.exp(-2 * np.pi * np.asarray(fc) / SR)
    for i in range(len(x)):
        acc = (1 - a[i]) * x[i] + a[i] * acc; y[i] = acc
    return y


def hp1(x, fc):
    return x - lp1(x, fc)


def fft_lp(x, fc, slope=1.0):
    """gentle lowpass for long buffers, done in the spectrum"""
    X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / SR)
    g = 1.0 / (1.0 + (f / max(fc, 1.0)) ** (2 * slope))
    return np.fft.irfft(X * g, n=len(x))


def saw(f, n, detune=0.0, phase=0.0):
    t = t_(n)
    s = np.zeros(n)
    for d in ([0.0] if detune == 0 else [-detune, 0.0, detune]):
        ph = (t * f * (1 + d) + phase) % 1.0
        s += 2 * ph - 1
    return s / (1 if detune == 0 else 3)


def square(f, n, duty=0.5):
    return np.where(((t_(n) * f) % 1.0) < duty, 1.0, -1.0)


def put(buf, sig, at, gain=1.0, pan=0.0):
    i = int(SR * at)
    if i < 0:
        sig = sig[-i:]; i = 0
    if i >= N or len(sig) == 0:
        return
    m = min(len(sig), N - i)
    l = math.sqrt(0.5 * (1 - pan)); r = math.sqrt(0.5 * (1 + pan))
    buf[i:i + m, 0] += (sig[:m] * gain * l * 1.4142).astype(np.float32)
    buf[i:i + m, 1] += (sig[:m] * gain * r * 1.4142).astype(np.float32)


# ── drums ─────────────────────────────────────────────────────────────────────
def kick(vel=1.0, long=False):
    n = int(SR * (0.55 if long else 0.42)); t = t_(n)
    f = 46 + 130 * np.exp(-t * 34)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * (5.5 if long else 7.5))
    click = rng.standard_normal(n) * np.exp(-t * 900) * 0.6
    x = np.tanh((body + click) * 1.8) * 0.9
    return x * vel


def clap(vel=1.0):
    n = int(SR * 0.22); t = t_(n)
    x = np.zeros(n)
    for k, off in enumerate((0.0, 0.011, 0.023, 0.04)):
        i = int(off * SR); m = n - i
        x[i:] += rng.standard_normal(m) * np.exp(-t_(m) * (90 if k < 3 else 22)) * (0.6 if k < 3 else 1.0)
    x = hp1(x, 900); x = lp1(x, 5200)
    return x * 0.55 * vel


def hat(vel=1.0, open_=False):
    n = int(SR * (0.26 if open_ else 0.055)); t = t_(n)
    x = rng.standard_normal(n) * np.exp(-t * (14 if open_ else 110))
    x = hp1(x, 7000)
    return x * (0.32 if open_ else 0.26) * vel


# ── tonal ─────────────────────────────────────────────────────────────────────
def bass_note(f, dur, bright=0.3, vel=1.0):
    n = int(SR * dur); t = t_(n)
    x = saw(f, n, detune=0.006) * 0.7 + np.sin(2 * np.pi * f * t) * 0.5
    cut = 90 + (260 + 900 * bright) * np.exp(-t * 11) + 60 * bright
    x = lp1(x, cut)
    x *= env_ad(n, 0.004, dur - 0.004, 1.6)
    return np.tanh(x * 1.6) * 0.9 * vel


def lead_note(f, dur, bright=0.5, vel=1.0):
    n = int(SR * dur); t = t_(n)
    x = saw(f, n, detune=0.009) * 0.75 + square(f * 2, n, 0.42) * 0.22 + saw(f * 0.5, n) * 0.18
    cut = 500 + 2600 * bright + 2400 * bright * np.exp(-t * 16)
    x = lp1(x, cut)
    x *= env_ad(n, 0.003, dur - 0.003, 2.2)
    return x * 0.5 * vel


def pad_chord(freqs, dur, level=1.0):
    n = int(SR * dur); t = t_(n)
    x = np.zeros(n)
    for f in freqs:
        x += saw(f, n, detune=0.011) * 0.5 + saw(f * 2, n, detune=0.007) * 0.12
    x = fft_lp(x / len(freqs), 900, 1.2)
    swell = np.minimum(1.0, t / 1.2) * np.minimum(1.0, (dur - t) / 0.6)
    return x * swell * 0.55 * level


# ── fx / foley ────────────────────────────────────────────────────────────────
def key_click(vel=1.0, space=False):
    """a mechanical key: short noise through a body, plus a low thump"""
    n = int(SR * (0.07 if space else 0.045)); t = t_(n)
    noise = rng.standard_normal(n) * np.exp(-t * (380 if space else 520))
    body_f = rng.uniform(1900, 3200) if not space else rng.uniform(900, 1300)
    body = np.sin(2 * np.pi * body_f * t) * np.exp(-t * 260) * 0.5
    thump = np.sin(2 * np.pi * (170 if space else 230) * t) * np.exp(-t * 120) * (0.9 if space else 0.45)
    x = lp1(noise, 6500) * 0.9 + body + thump
    return x * (0.6 if space else 0.42) * vel


def tap(vel=1.0, deep=False):
    """a UI tap, or the heavier thock of a commit"""
    n = int(SR * (0.16 if deep else 0.08)); t = t_(n)
    click = rng.standard_normal(n) * np.exp(-t * 700) * 0.5
    f = 105 if deep else 420
    body = np.sin(2 * np.pi * f * t + np.sin(2 * np.pi * f * 2.3 * t) * 1.2) * np.exp(-t * (28 if deep else 70))
    x = lp1(click, 5000) + body * (1.3 if deep else 0.8)
    return np.tanh(x * 1.3) * (0.9 if deep else 0.55) * vel


def swoosh(vel=1.0, dur=0.42, up=True):
    n = int(SR * dur); t = t_(n)
    noise = rng.standard_normal(n)
    k = t / dur if up else 1 - t / dur
    cut = 400 + 6000 * k ** 2
    x = lp1(hp1(noise, 250), cut)
    return x * np.sin(np.pi * t / dur) ** 1.4 * 0.5 * vel


def riser(vel=1.0, dur=1.0):
    n = int(SR * dur); t = t_(n); k = t / dur
    noise = lp1(hp1(rng.standard_normal(n), 300), 500 + 9000 * k ** 2)
    f = 110 * 2 ** (k * 2.0)
    tone = saw(1, n)  # placeholder shape; recompute with sweeping frequency
    tone = 2 * ((np.cumsum(f) / SR) % 1.0) - 1
    tone = lp1(tone, 800 + 4000 * k)
    x = noise * 0.7 + tone * 0.25
    return x * (k ** 1.6) * 0.75 * vel


def impact(vel=1.0):
    n = int(SR * 1.6); t = t_(n)
    f = 70 * np.exp(-t * 3.2) + 28
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.4)
    burst = lp1(rng.standard_normal(n), 3500) * np.exp(-t * 18) * 0.8
    tail = lp1(rng.standard_normal(n), 1200) * np.exp(-t * 3.5) * 0.12
    return np.tanh((sub * 1.4 + burst + tail) * 1.4) * 0.95 * vel


def ding(vel=1.0, note=0):
    f = 1046.5 * 2 ** (note / 12)
    n = int(SR * 0.9); t = t_(n)
    x = np.sin(2 * np.pi * f * t + np.sin(2 * np.pi * f * 2.76 * t) * 1.4 * np.exp(-t * 6)) * np.exp(-t * 4.5)
    x += np.sin(2 * np.pi * f * 0.5 * t) * np.exp(-t * 6) * 0.3
    return x * env_ad(n, 0.002, 0.85, 1.6) * 0.42 * vel


def tick(vel=1.0, note=0):
    """the streak's rising blip — one semitone pair per day"""
    f = 660 * 2 ** (note / 12)
    n = int(SR * 0.22); t = t_(n)
    x = np.sin(2 * np.pi * f * t) * 0.7 + np.sin(2 * np.pi * f * 2 * t) * 0.2
    x += rng.standard_normal(n) * np.exp(-t * 400) * 0.15
    return x * np.exp(-t * 14) * env_ad(n, 0.001, 0.2, 2) * 0.45 * vel


def sparkle(vel=1.0):
    n = int(SR * 0.5); x = np.zeros(n)
    for _ in range(9):
        at = int(rng.uniform(0, 0.28) * SR); m = n - at; tt = t_(m)
        f = rng.uniform(2200, 5200)
        x[at:] += np.sin(2 * np.pi * f * tt) * np.exp(-tt * rng.uniform(28, 50)) * rng.uniform(0.15, 0.35)
    return x * vel


def chime(vel=1.0):
    n = int(SR * 1.1); t = t_(n); x = np.zeros(n)
    for i, f in enumerate((880, 1318.5)):
        at = int(i * 0.11 * SR); m = n - at; tt = t_(m)
        x[at:] += (np.sin(2 * np.pi * f * tt + np.sin(2 * np.pi * f * 2.0 * tt) * 0.9 * np.exp(-tt * 5))) * np.exp(-tt * 4) * (0.5 if i else 0.4)
    return x * 0.5 * vel


def rec_tone(vel=1.0, dur=0.8):
    """the quiet presence of a microphone that is on, with a start beep"""
    n = int(SR * dur); t = t_(n)
    hum = lp1(rng.standard_normal(n), 900) * 0.05 * np.minimum(1, t / 0.08) * np.minimum(1, (dur - t) / 0.08)
    beep = np.sin(2 * np.pi * 1320 * t) * np.exp(-t * 30) * 0.25
    return (hum + beep) * vel


def shimmer(vel=1.0):
    n = int(SR * 2.2); t = t_(n); x = np.zeros(n)
    for f, a, d in ((1760, .35, 2.2), (2637, .22, 2.6), (3520, .16, 3.0), (5274, .08, 3.4)):
        x += np.sin(2 * np.pi * f * t + np.sin(2 * np.pi * f * 0.5 * t) * 0.5) * a * np.exp(-t * d)
    return x * env_ad(n, 0.01, 2.1, 1.8) * 0.4 * vel


# ── the bed ───────────────────────────────────────────────────────────────────
A, C, D, E, F, G = 55.0, 65.41, 73.42, 82.41, 43.65, 49.0        # bass roots
PROG = [("Am", A), ("F", F), ("C", C), ("G", G)]                 # one chord per bar after the drop
CHORD = {"Am": (220, 261.63, 329.63), "F": (174.61, 220, 261.63), "C": (261.63, 329.63, 392), "G": (196, 246.94, 293.66)}
ARP = {"Am": (440, 523.25, 659.25, 880), "F": (349.23, 440, 523.25, 698.46), "C": (523.25, 659.25, 783.99, 1046.5), "G": (392, 493.88, 587.33, 783.99)}

kick_times = []
duck = np.ones(N)


def duck_at(at, depth=0.55, rel=0.19):
    i = int(SR * at); m = int(SR * 0.6)
    if 0 <= i < N:
        tt = t_(min(m, N - i))
        duck[i:i + len(tt)] = np.minimum(duck[i:i + len(tt)], 1 - depth * np.exp(-tt / rel))


def bar_at(t):
    return int(t // (BEAT * 4))


def chord_at(t):
    if t < DROP_AT:
        return "Am"
    return PROG[(bar_at(t) - bar_at(DROP_AT)) % 4][0]


# pad: intro Am, then follows the progression
b = 0.0
while b < DUR:
    name = chord_at(b); nxt = b + BEAT * 4
    lvl = 0.9 if b < BUILD_FROM else (0.7 if b < DROP_AT else 0.5)
    if b >= END_HIT:
        lvl = 0.8
    if b + BEAT * 4 <= START:
        lvl = 0.3                                   # the quiet before the film's music begins
    put(bed, pad_chord(CHORD[name], BEAT * 4 + 0.6, lvl), b, 0.5)
    b = nxt

# drums + bass + lead, laid on the beat grid
beat_i = 0
t = 0.0
while t < DUR:
    on_beat = beat_i % 4
    if t < START:
        t += BEAT; beat_i += 1
        continue
    in_build = BUILD_FROM <= t < DROP_AT - 0.95
    in_drop = DROP_AT <= t < END_HIT
    prog = (t - BUILD_FROM) / (DROP_AT - BUILD_FROM) if in_build else 1.0

    if in_drop:
        put(bed, kick(1.0), t, 0.95); kick_times.append(t); duck_at(t)
        if on_beat in (1, 3):
            put(bed, clap(0.9), t, 0.6)
        put(bed, hat(0.9), t, 0.5); put(bed, hat(0.7, open_=(on_beat == 3)), t + BEAT / 2, 0.45)
        root = PROG[(bar_at(t) - bar_at(DROP_AT)) % 4][1]
        put(bed, bass_note(root, BEAT / 2 * 0.95, 0.75), t, 0.75)
        put(bed, bass_note(root, BEAT / 2 * 0.8, 0.55), t + BEAT / 2, 0.55)
    elif in_build:
        if prog > 0.45 and on_beat in (1, 3):
            put(bed, clap(0.6 + 0.3 * prog), t, 0.45)
        put(bed, hat(0.55 + 0.3 * prog), t, 0.3 + 0.3 * prog); put(bed, hat(0.4 + 0.3 * prog), t + BEAT / 2, 0.22 + 0.25 * prog)
        put(bed, bass_note(A, BEAT / 2 * 0.9, 0.25 + 0.45 * prog), t, 0.5 + 0.4 * prog); put(bed, bass_note(A, BEAT / 2 * 0.7, 0.2 + 0.4 * prog), t + BEAT / 2, 0.35 + 0.3 * prog)
        if prog > 0.5 and on_beat in (0, 2):
            put(bed, kick(0.55 + 0.4 * prog), t, 0.55); duck_at(t, depth=0.4 * prog)
        elif prog > 0.3:
            duck_at(t, depth=0.25 * prog)
    elif DROP_AT - 0.95 <= t < DROP_AT:
        pass                                       # the breath before the drop; the riser carries it
    elif t >= END_HIT and t < LOCKUP:
        pass                                       # everything stops on the hit

    # arpeggio, sixteenths: hushed in the intro, opening through the build, bright after the drop
    if t < END_HIT:
        name = chord_at(t); notes = ARP[name]
        for s in range(4):
            tt = t + s * BEAT / 4
            idx = (beat_i * 4 + s) % 8
            seq = (0, 2, 1, 3, 2, 3, 1, 2)[idx]
            if t < BUILD_FROM:
                if (beat_i * 4 + s) % 2 == 0:
                    put(bed, lead_note(notes[seq] / 2, BEAT / 2, 0.12), tt, 0.28, pan=(-0.3 if s % 2 else 0.3))
            elif in_build:
                put(bed, lead_note(notes[seq], BEAT / 4 * 1.6, 0.2 + 0.55 * prog), tt, 0.3 + 0.2 * prog, pan=(-0.35 if s % 2 else 0.35))
            elif in_drop:
                put(bed, lead_note(notes[seq], BEAT / 4 * 1.5, 0.95), tt, 0.5, pan=(-0.4 if s % 2 else 0.4))
                if s == 0 and on_beat == 0:
                    put(bed, lead_note(notes[3] * 2, BEAT, 0.9), tt, 0.26, pan=0.0)
    t += BEAT; beat_i += 1

# the build's riser into the drop, then the drop's own impact
put(bed, riser(1.0, 1.25), DROP_AT - 1.25, 0.9)
put(bed, kick(1.0, long=True), DROP_AT, 1.0); duck_at(DROP_AT, 0.7, 0.3)
put(bed, impact(0.8), DROP_AT, 0.7)
# the final hit, and a bright tail under the lockup
put(bed, impact(0.9), END_HIT, 0.72)
put(bed, pad_chord((220, 277.18, 329.63, 440), 3.2, 1.0), LOCKUP, 0.6)    # A major, resolved

bed *= duck[:, None]

# ── place the film's cues ─────────────────────────────────────────────────────
last_key = -1.0
for e in sorted(events, key=lambda e: e["t"]):
    k, at, v = e["kind"], e["t"], e.get("vel", 1.0)
    if k == "key":
        if at - last_key < 0.028:        # fast typing bursts: let the ear hear a flutter, not a buzz
            continue
        last_key = at
        put(fx, key_click(v), at, 1.0, pan=rng.uniform(-0.25, 0.25))
    elif k == "space":
        put(fx, key_click(v, space=True), at, 1.0)
    elif k == "tap":
        put(fx, tap(v), at, 1.0)
    elif k == "thock":
        put(fx, tap(v, deep=True), at, 1.0)
    elif k == "cardin":
        put(fx, tap(v * 0.5), at, 0.7); put(fx, tick(v * 0.35, 7), at, 0.5)
    elif k in ("swoosh", "whoosh"):
        put(fx, swoosh(v, 0.42 if k == "swoosh" else 0.6, e.get("up", True)), at, 1.0)
    elif k == "riser":
        put(fx, riser(v, e.get("dur", 1.0)), at, 0.8)
    elif k == "drop":
        pass                                        # the bed owns the drop
    elif k == "ding":
        put(fx, ding(v, e.get("note", 0)), at, 1.0)
    elif k == "tick":
        put(fx, tick(v, e.get("note", 0)), at, 1.0)
    elif k == "sparkle":
        put(fx, sparkle(v), at, 0.8)
    elif k == "chime":
        put(fx, chime(v), at, 1.0)
    elif k == "rec":
        put(fx, rec_tone(v, e.get("dur", 0.8)), at, 1.0)
    elif k == "impact":
        put(fx, impact(v), at, 0.6)
    elif k == "shimmer":
        put(fx, shimmer(v), at, 1.0)
    elif k == "heart":
        put(fx, heart(v), at, 0.8)
    elif k == "off":
        put(fx, off_blip(v), at, 1.0, pan=rng.uniform(-0.2, 0.2))

# ── mix ───────────────────────────────────────────────────────────────────────
music = bed * 0.62
voice = fx * 0.9
out = music + voice
# a short room on the foley only, so taps feel like they happen in a space
d = int(SR * 0.038)
out[d:] += voice[:-d] * 0.08
peak = float(np.abs(out).max()) or 1.0
out = np.tanh(out / peak * 1.35) / math.tanh(1.35) * 0.92
out = out[:int(SR * DUR)]
import wave
with wave.open(OUT, "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((out * 32767).astype(np.int16).tobytes())
print("wrote", OUT, round(len(out) / SR, 2), "s,", len(events), "cues,", len(kick_times), "kicks")
