"""Voice-over for the Feelivate reels: ElevenLabs lines on picture anchors, mixed
over the film's own bed (music + foley), which ducks while the voice speaks.

    python vo_mix.py spec.json bed.wav out.wav [--dry] [--voice ID] [--model M] [--no-bed]

spec.json:
  {"name": "report", "dur": 28.0, "voice": "JBFqnCBsd6RMkjVDRZzb",
   "duck_db": 9, "min_gap": 0.2, "vo_gain": 0.95, "bed_gain": 1.0,
   "lines": [[0.35, "Every Sunday… Feelivate reads your week."], ...]}

Each line starts on its anchor unless the previous line is still talking, in
which case it slides and the report says by how much. Clips are cached by
(voice, model, settings, text) so retiming costs no credits.
"""
import hashlib, json, os, subprocess, sys, urllib.request, urllib.error, wave
import numpy as np

SR = 48000
HERE = os.path.dirname(os.path.abspath(__file__))
pos = [a for a in sys.argv[1:] if not a.startswith("--") and not (sys.argv[sys.argv.index(a) - 1] in ("--voice", "--model"))]
spec = json.load(open(pos[0]))
BED = pos[1] if len(pos) > 1 else None
OUT = pos[2] if len(pos) > 2 else spec.get("name", "vo") + "_mix.wav"
DRY = "--dry" in sys.argv
NO_BED = "--no-bed" in sys.argv


def flag(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


VOICE = flag("--voice", spec.get("voice", "JBFqnCBsd6RMkjVDRZzb"))      # premade British "George"
MODEL = flag("--model", spec.get("model", "eleven_multilingual_v2"))
SETTINGS = spec.get("settings", {"stability": 0.35, "similarity_boost": 0.80, "style": 0.50, "use_speaker_boost": True})
DUR = float(spec["dur"])
LINES = [(float(a), t) for a, t in spec["lines"]]
MIN_GAP = float(spec.get("min_gap", 0.2))
DUCK_DB = float(spec.get("duck_db", 9.0))
VO_GAIN = float(spec.get("vo_gain", 0.95))
BED_GAIN = float(spec.get("bed_gain", 1.0))
TMP = os.path.join(HERE, "_vo", spec.get("name", "vo"))
os.makedirs(TMP, exist_ok=True)


def api_key():
    k = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if k:
        return k
    for p in (os.path.join(HERE, ".elevenlabs_key"), os.path.expanduser("~/.elevenlabs_key")):
        if os.path.exists(p):
            return open(p).read().strip()
    return ""


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def speak(text, key):
    """one line → 48 kHz mono float; mp3 from the API, decoded by ffmpeg"""
    h = hashlib.sha1("|".join([VOICE, MODEL, json.dumps(SETTINGS, sort_keys=True), text]).encode()).hexdigest()[:12]
    mp3, wav = f"{TMP}/{h}.mp3", f"{TMP}/{h}.wav"
    if not os.path.exists(mp3):
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE}?output_format=mp3_44100_128"
        body = json.dumps({"text": text, "model_id": MODEL, "voice_settings": SETTINGS}).encode()
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                open(mp3, "wb").write(r.read())
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:400]
            raise SystemExit(f"ElevenLabs refused ({e.code}) for: {text!r}\n{detail}")
    if not os.path.exists(wav):
        subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", mp3, "-ac", "1", "-ar", str(SR), wav], check=True)
    with wave.open(wav, "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


def trim(x, thresh=0.012, pad=0.04):
    loud = np.where(np.abs(x) > thresh)[0]
    if len(loud) == 0:
        return x
    return x[max(0, loud[0] - int(SR * pad)):min(len(x), loud[-1] + int(SR * pad))]


def polish(x):
    x = x - x.mean()
    x = x / (np.abs(x).max() or 1.0) * 0.88
    fade = int(SR * 0.012)
    if len(x) > 2 * fade:
        x[:fade] *= np.linspace(0, 1, fade); x[-fade:] *= np.linspace(1, 0, fade)
    return x.astype(np.float32)


def read_bed(path, n):
    with wave.open(path, "rb") as w:
        assert w.getframerate() == SR, f"bed is {w.getframerate()} Hz, expected {SR}"
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        a = a.reshape(-1, w.getnchannels())
    if a.shape[1] == 1:
        a = np.repeat(a, 2, axis=1)
    out = np.zeros((n, 2), dtype=np.float32)
    m = min(n, len(a)); out[:m] = a[:m]
    return out


if DRY:
    chars = sum(len(t) for _, t in LINES)
    print(f"voice {VOICE} · model {MODEL} · {len(LINES)} lines · {chars} characters")
    for at, t in LINES:
        print(f"  {at:5.2f}s  {t}")
    print("key found" if api_key() else "NO KEY: set ELEVENLABS_API_KEY or write build/.elevenlabs_key")
    raise SystemExit(0)

key = api_key()
if not key:
    raise SystemExit("No ElevenLabs key. Set ELEVENLABS_API_KEY, or put it in build/.elevenlabs_key")

clips = [polish(trim(speak(t, key))) for _, t in LINES]

N = int(SR * (DUR + 1.0))
vo = np.zeros(N, dtype=np.float32)
cursor = 0.0
print(f"voice {VOICE} · {MODEL}")
ends = []
for i, ((anchor, text), clip) in enumerate(zip(LINES, clips)):
    at = max(anchor, cursor)
    j = int(at * SR); m = min(len(clip), max(0, N - j))
    vo[j:j + m] += clip[:m]
    dur = len(clip) / SR
    cursor = at + dur + MIN_GAP
    ends.append(at + dur)
    moved = at - anchor
    nxt = LINES[i + 1][0] if i + 1 < len(LINES) else DUR
    note = "" if moved < 0.01 else f"  (slid {moved:+.2f}s)"
    over = "" if at + dur <= nxt else f"  ⚠ runs {at + dur - nxt:.2f}s into the next anchor"
    end = "" if at + dur <= DUR else "  ⚠ past the end"
    print(f"  {at:5.2f}s  {dur:4.2f}s  {text}{note}{over}{end}")

# the bed ducks while the voice speaks: a sidechain follower, 60 ms down, 420 ms back up
env = np.abs(vo)
blk = int(SR * 0.02)
coarse = env[:len(env) // blk * blk].reshape(-1, blk).max(axis=1)
speaking = (coarse > 0.02).astype(np.float32)
g = np.empty_like(coarse); cur = 0.0
a_down, a_up = np.exp(-0.02 / 0.06), np.exp(-0.02 / 0.42)
for k, s in enumerate(speaking):
    cur = s + (cur - s) * (a_down if s > cur else a_up)
    g[k] = cur
floor = 10 ** (-DUCK_DB / 20)
gain = 1 - (1 - floor) * np.repeat(g, blk)
gain = np.concatenate([gain, np.full(len(env) - len(gain), gain[-1] if len(gain) else 1.0)])

bed = np.zeros((N, 2), dtype=np.float32) if (NO_BED or not BED) else read_bed(BED, N) * BED_GAIN
out = bed * gain[:, None] + np.stack([vo, vo], axis=1) * VO_GAIN
peak = float(np.abs(out).max()) or 1.0
if peak > 0.97:
    out = np.tanh(out / peak * 1.15) / np.tanh(1.15) * 0.95
out = out[:int(SR * DUR)]
with wave.open(OUT, "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((out * 32767).astype(np.int16).tobytes())
sec = [round(float(np.sqrt((out[i * SR:(i + 1) * SR] ** 2).mean())), 2) for i in range(int(DUR))]
print("wrote", OUT, round(len(out) / SR, 2), "s · last word ends", round(max(ends), 2), "s · rms/sec", sec)
