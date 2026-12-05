"""Original sound design, synthesised with numpy (no third-party samples), mixed with the narration.
Event times are scene-relative and mirror the constants in src/scenes/*.tsx.
Usage: python3 tools/sound.py   -> public/audio/mix.wav, public/audio/music_sfx.wav"""
import json, numpy as np, soundfile as sf
from scipy.signal import resample_poly, butter, sosfilt

SR = 48000
T = json.load(open('src/data/timeline.json'))
FPS, TOTAL = T['fps'], T['total']
S = {s['id']: s for s in T['scenes']}
K = json.load(open('src/data/sync.json'))
hold_t = S['case']['start'] + K['case']['hold'] / FPS + 0
N = int(TOTAL * SR)
rng = np.random.default_rng(7)
music, sfx = np.zeros((N, 2)), np.zeros((N, 2))

def at(scene, frame=0.0, sec=0.0):
    return S[scene]['start'] + frame / FPS + sec

def add(buf, t, sig, gain=1.0, pan=0.0):
    i = int(t * SR)
    if sig.ndim == 1: sig = np.stack([sig * (1 - max(pan, 0)), sig * (1 + min(pan, 0))], 1)
    j = min(N, i + len(sig))
    if i < N: buf[i:j] += sig[: j - i] * gain

def env(n, a=0.005, r=0.3):
    t = np.arange(n) / SR
    return np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / r)

def lp(x, fc, order=2): return sosfilt(butter(order, fc, 'low', fs=SR, output='sos'), x)
def hp(x, fc, order=2): return sosfilt(butter(order, fc, 'high', fs=SR, output='sos'), x)
def bp(x, lo, hi): return sosfilt(butter(2, [lo, hi], 'band', fs=SR, output='sos'), x)
def tone(freq, dur, kind='sine'):
    t = np.arange(int(dur * SR)) / SR
    ph = 2 * np.pi * np.cumsum(np.broadcast_to(freq, t.shape)) / SR
    return np.sin(ph) if kind == 'sine' else (2 * (ph / (2 * np.pi) % 1) - 1)
def noise(dur): return rng.standard_normal(int(dur * SR))

# ---------- sound effects ----------
def heartbeat():
    d = 0.32; t = np.arange(int(d * SR)) / SR
    return np.sin(2 * np.pi * (55 - 20 * t / d) * t) * env(len(t), 0.004, 0.07)
def impact(dur=3.0, f0=48):
    t = np.arange(int(dur * SR)) / SR
    body = np.sin(2 * np.pi * (f0 + 70 * np.exp(-t * 18)) * t) * np.exp(-t * 1.6)
    crack = lp(noise(dur), 2500) * np.exp(-t * 14) * 0.5
    return np.tanh(1.6 * (body + crack))
def whoosh(dur=1.0, up=True):
    t = np.arange(int(dur * SR)) / SR; x = noise(dur)
    shape = np.sin(np.pi * t / dur) ** 2
    lo = bp(x, 300, 1800) if up else bp(x, 150, 900)
    return lo * shape * 0.6
def click(freq=2400, dur=0.05):
    return (tone(freq, dur) * 0.6 + hp(noise(dur), 3000) * 0.4) * env(int(dur * SR), 0.0005, 0.01)
def blip(freq=880, dur=0.18):
    return tone(freq, dur) * env(int(dur * SR), 0.003, 0.05) + 0.3 * tone(freq * 2, dur) * env(int(dur * SR), 0.003, 0.03)
def scan(dur=3.2):
    t = np.arange(int(dur * SR)) / SR
    f = 600 + 2600 * (t / dur)
    s = tone(f, dur) * 0.15 + bp(noise(dur), 2000, 6000) * 0.25
    return s * np.sin(np.pi * t / dur) ** 1.5
def pulse(freq=110, dur=0.4):
    t = np.arange(int(dur * SR)) / SR
    return np.tanh(2 * tone(freq, dur, 'saw')) * env(len(t), 0.002, 0.08) * 0.5
def lock():
    a = click(1200, 0.08) * 1.2
    b = impact(0.9, 70) * 0.7
    c = np.concatenate([np.zeros(int(0.06 * SR)), click(700, 0.12)])
    out = np.zeros(int(1.0 * SR)); out[:len(a)] += a; out[:len(b)] += b; out[:len(c)] += c
    return out
def riser(dur=2.0):
    t = np.arange(int(dur * SR)) / SR
    return (bp(noise(dur), 400, 4000) * 0.3 + tone(200 + 600 * (t / dur) ** 2, dur) * 0.1) * (t / dur) ** 2

# hook: heartbeat (mirrors HEARTBEAT in S01Hook.tsx)
for k in range(8):
    fr = 18 + k * 33
    if fr > 230: break
    add(sfx, at('hook', fr), heartbeat(), 0.9)
    add(sfx, at('hook', fr + 7), heartbeat(), 0.55)
add(sfx, at('hook', 222), whoosh(0.8), 0.5)
# problem: documents moving, tension, then silence
for k in range(9):
    add(sfx, at('problem', 25 + k * 26), whoosh(0.9, k % 2 == 0), 0.22, pan=(-0.6 if k % 2 else 0.6))
for fr in (K['problem']['dup'], K['problem']['amounts'], K['problem']['iban']):
    add(sfx, at('problem', fr - 8), blip(330, 0.35), 0.35)
add(sfx, at('problem', K['problem']['amounts'] - 10), riser(2.6), 0.35)
# reveal: clean bass impact with the wordmark
add(sfx, at('reveal', 0), whoosh(0.9), 0.4)
add(sfx, at('reveal', K['reveal']['wordmark'] + 16), impact(3.5, 42), 0.75)
add(sfx, at('reveal', 104), whoosh(1.2), 0.25)
# read: scanning sweep, QR blip, field arrivals (FIELD_T0/FIELD_DT in S04Read.tsx)
add(sfx, at('read', 14), scan(3.3), 0.4)
add(sfx, at('read', 106), blip(1320, 0.2), 0.3)
for i in range(9):
    add(sfx, at('read', K['read']['title'] + 14 + i * 14 + 20), click(1800 + i * 90, 0.04), 0.35, pan=0.4)
# verify: precise mechanical ticks (CHECK_T0/CHECK_DT), equation, database links (DB_T0)
for i in range(5):
    add(sfx, at('verify', 34 + i * 16), click(2600, 0.05), 0.55, pan=-0.3)
for i in range(4):
    add(sfx, at('verify', 120 + i * 12), click(1500, 0.04), 0.4)
add(sfx, at('verify', 156), blip(990, 0.25), 0.3)
for i in range(4):
    add(sfx, at('verify', 186 + i * 8), pulse(80, 0.3), 0.4, pan=0.4)
for i in range(6):
    add(sfx, at('verify', 214 + i * 13 + 10), click(2200, 0.04), 0.35, pan=0.3)
# auditor: digital pulses (Q_T0/Q_DT, A_T0/A_DT in S06Auditor.tsx)
add(sfx, at('auditor', 36), impact(1.6, 60), 0.35)
for i in range(7):
    add(sfx, at('auditor', K['auditor']['q'] - 17 + i * 12 + 6), pulse(220 + i * 20, 0.25), 0.25, pan=(-0.5 if i in (1, 2, 3) else 0.5))
    add(sfx, at('auditor', K['auditor']['a'] + i * 7), click(3000, 0.03), 0.35)
for fr in (K['auditor']['s0'], K['auditor']['s1'], K['auditor']['s2'], K['auditor']['s3']):
    add(sfx, at('auditor', fr), blip(660, 0.25), 0.25)
# guardrail: mechanical lock at the slam (SLAM = 140)
add(sfx, at('guardrail', 60), whoosh(0.8), 0.25)
add(sfx, at('guardrail', K['guardrail']['slam'] - 8), whoosh(0.3), 0.4)
add(sfx, at('guardrail', K['guardrail']['slam']), lock(), 0.95)
# case: evidence links, silence, deep impact at HOLD (HOLD_AT = 324)
C = K['case']
for fr in (C['name'], C['uid'] + 14, C['iban'] + 15):
    add(sfx, at('case', fr), blip(520 if fr != C['name'] else 880, 0.3), 0.3)
for fr in (C['uid'] + 24, C['iban'] + 25):
    add(sfx, at('case', fr), pulse(70, 0.5), 0.5)
add(sfx, at('case', C['hold'] - 24), riser(0.8), 0.15)
add(sfx, at('case', C['hold']), impact(4.0, 36), 1.0)
# results: whoosh through the stamp, digit locks, card arrivals
add(sfx, at('results', 0), whoosh(0.8), 0.45)
for i in range(6):
    add(sfx, at('results', K['results']['score'] - 18 + (i + 1) * 12), click(2000 + i * 150, 0.04), 0.3)
for i in range(4):
    add(sfx, at('results', K['results']['cards'] + 11 + i * 16), blip(740 + i * 60, 0.2), 0.2)
# finale: wordmark lands (WORDMARK_AT = 336)
add(sfx, at('finale', K['finale']['end']), whoosh(1.2), 0.3)
add(sfx, at('finale', K['finale']['wordmark']), impact(4.0, 44), 0.5)

# ---------- music bed ----------
def pad(freqs, dur, bright=900):
    t = np.arange(int(dur * SR)) / SR
    x = sum(np.sin(2 * np.pi * f * t + rng.random() * 6) + 0.5 * np.sin(2 * np.pi * f * 1.003 * t) + 0.25 * tone(f * 0.998, dur, 'saw') for f in freqs)
    x = lp(x, bright)
    fade = np.minimum(1, np.minimum(t / 1.5, (dur - t) / 1.5))
    return x * fade / len(freqs)
def place_pad(t0, t1, freqs, g, bright=900):
    add(music, t0, pad(freqs, t1 - t0 + 1.5, bright), g)

A2, C3, D3, E3, F3, G3, A3, C4, E4, G4, A4 = 110, 130.81, 146.83, 164.81, 174.61, 196, 220, 261.63, 329.63, 392, 440
# low ambience (hook) -> tension (problem) -> progression -> resolve
place_pad(0, 8, [A2 / 2, A2, E3], 0.35, 400)
place_pad(8, 19.5, [A2, C3, E3, A2 * 1.06], 0.32, 700)
prog_ = [[A2, C3, E3, A3], [F3 / 2, A2, C3, F3], [C3, E3, G3, C4], [G3 / 2, D3, G3, 246.94]]
t = 19.5
i = 0
while t < S['finale']['start']:
    seg = 4.0
    end = min(t + seg, S['finale']['start'])
    gain = 0.22
    # dip the music bed for the pause before HOLD and leave space for narration
    if hold_t - 1.5 <= t < hold_t: gain = 0.05
    place_pad(t, end, prog_[i % 4], gain, 1100)
    t, i = end, i + 1
fin = S['finale']['start']
place_pad(fin, TOTAL, [F3 / 2, A2, C3, F3], 0.25, 1200)
place_pad(at('finale', K['finale']['end']), TOTAL, [A2, E3, A3, C4, E4], 0.30, 1500)
# results: soft electronic rhythm
for b in range(int(S['results']['dur'] / 0.5) - 1):
    tb = S['results']['start'] + 0.9 + b * 0.5
    k = np.arange(int(0.25 * SR)) / SR
    kick = np.sin(2 * np.pi * (50 + 90 * np.exp(-k * 30)) * k) * np.exp(-k * 14)
    add(music, tb, kick, 0.35)
    if b % 2: add(music, tb, hp(noise(0.05), 6000) * env(int(0.05 * SR), 0.001, 0.015), 0.18)
    arp = [A3, C4, E4, G4][b % 4] * (2 if b % 8 >= 4 else 1)
    add(music, tb + 0.25, tone(arp, 0.22) * env(int(0.22 * SR), 0.003, 0.08), 0.06, pan=(-0.3 if b % 2 else 0.3))
# silence before HOLD: duck everything except the impact
hold_t = at('case', C['hold'])
g = np.ones(N)
a, b = int((hold_t - 1.0) * SR), int(hold_t * SR)
g[a:b] = np.linspace(1, 0.08, b - a)
music *= g[:, None]

# ---------- narration ----------
vo = np.zeros((N, 2))
vo_env = np.zeros(N)
for s in T['scenes']:
    x, sr = sf.read(f"public/audio/vo_{s['id']}.wav")
    if x.ndim > 1: x = x.mean(1)
    x = resample_poly(x, SR, sr)
    x = hp(x, 80)
    x = x / (np.max(np.abs(x)) + 1e-9) * 0.9
    add(vo, s['start'] + s['vo'], x, 1.0)
# duck music while the voice speaks
e = np.abs(vo[:, 0])
win = int(0.25 * SR)
e = np.convolve(e, np.ones(win) / win, 'same')
duck = 1 - 0.55 * np.clip(e / 0.05, 0, 1)
music *= duck[:, None]

bed = music * 0.55 + sfx * 0.42
mix = vo * 0.95 + bed
# gentle limiter
peak = np.max(np.abs(mix))
mix = np.tanh(mix / peak * 1.2) / np.tanh(1.2) * 0.89
fade = int(0.8 * SR)
mix[-fade:] *= np.linspace(1, 0, fade)[:, None]
sf.write('public/audio/mix.wav', mix.astype(np.float32), SR, subtype='PCM_16')
sf.write('public/audio/music_sfx.wav', (np.tanh(bed / (np.max(np.abs(bed)) + 1e-9) * 1.2) * 0.8).astype(np.float32), SR, subtype='PCM_16')
print('peak in', round(float(peak), 3), 'duration', N / SR)
