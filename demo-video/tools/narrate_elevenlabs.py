"""Generate the narration with ElevenLabs (one WAV per scene, same layout as tools/narrate.py).
The API key is never read here: the environment's network proxy adds the xi-api-key header.
Usage: python3 tools/narrate_elevenlabs.py public/audio [voice_id]"""
import json, subprocess, sys, time, urllib.request
import numpy as np, soundfile as sf

sys.path.insert(0, 'tools')
OUT = sys.argv[1]
VOICE = sys.argv[2] if len(sys.argv) > 2 else 'onwK4e9ZLuTAKqWW03F9'  # Daniel - Steady Broadcaster
MODEL, SR = 'eleven_multilingual_v2', 44100
from narrate_script import SCENES  # noqa: E402

def tts(text, prev, nxt):
    body = {'text': text, 'model_id': MODEL, 'previous_text': prev, 'next_text': nxt,
            'voice_settings': {'stability': 0.55, 'similarity_boost': 0.8, 'style': 0.15, 'use_speaker_boost': True, 'speed': 1.1}}
    req = urllib.request.Request(f'https://api.elevenlabs.io/v1/text-to-speech/{VOICE}?output_format=mp3_44100_192',
                                 data=json.dumps(body).encode(), headers={'Content-Type': 'application/json', 'xi-api-key': 'proxy-injected'})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                mp3 = r.read()
            pcm = subprocess.run(['ffmpeg', '-v', 'error', '-i', '-', '-f', 's16le', '-ac', '1', '-ar', str(SR), '-'], input=mp3, capture_output=True, check=True).stdout
            return np.frombuffer(pcm, dtype='<i2').astype(np.float32) / 32768
        except Exception as e:
            print('retry', attempt, e); time.sleep(2 * (attempt + 1))
    raise SystemExit('ElevenLabs request failed')

def trim(a, thr=0.01):
    idx = np.where(np.abs(a) > thr)[0]
    return a if len(idx) == 0 else a[max(0, idx[0] - int(0.02 * SR)): idx[-1] + int(0.08 * SR)]

flat = [t for _, lines in SCENES for t, _ in lines]
meta, k = [], 0
for name, lines in SCENES:
    parts, cues, t = [], [], 0.0
    for text, pause in lines:
        a = trim(tts(text, ' '.join(flat[max(0, k - 2):k]), ' '.join(flat[k + 1:k + 3])))
        k += 1
        cues.append({'start': round(t, 3), 'end': round(t + len(a) / SR, 3), 'spoken': text})
        parts += [a, np.zeros(int(pause * SR), dtype=np.float32)]
        t += len(a) / SR + pause
    audio = np.concatenate(parts)
    sf.write(f'{OUT}/vo_{name}.wav', audio, SR)
    meta.append({'scene': name, 'duration': round(len(audio) / SR, 3), 'cues': cues})
    print(name, round(len(audio) / SR, 2), flush=True)
json.dump(meta, open(f'{OUT}/narration_timing.json', 'w'), indent=1)
print('TOTAL', round(sum(m['duration'] for m in meta), 2))
