"""Derive scene timing and animation sync frames from the measured narration.
Writes src/data/timeline.json (scene lengths) and src/data/sync.json (scene-relative frames),
both read by the video and by tools/sound.py. Phrase times are interpolated by character
position within the sentence they belong to."""
import json
FPS = 30
M = {m['scene']: m for m in json.load(open('public/audio/narration_timing.json'))}
VO = {'hook': 1.0, 'problem': 0.3, 'reveal': 0.4, 'read': 0.3, 'verify': 0.3, 'auditor': 0.3,
      'guardrail': 0.3, 'case': 0.4, 'results': 0.3, 'finale': 0.4}
DUR = {'hook': 8, 'problem': 13.3, 'reveal': 6.6, 'read': 10.5, 'verify': 12.0, 'auditor': 14.6,
       'guardrail': 8.0, 'case': 15.0, 'results': 14.7, 'finale': 14.3}
order = list(VO)
t, scenes = 0.0, []
for s in order:
    need = VO[s] + M[s]['duration']
    assert need <= DUR[s] + 1e-6, (s, need, DUR[s])
    scenes.append({'id': s, 'start': round(t, 3), 'dur': DUR[s], 'vo': VO[s]}); t += DUR[s]
assert t <= 118, t
json.dump({'fps': FPS, 'total': round(t, 3), 'scenes': scenes}, open('src/data/timeline.json', 'w'), indent=1)

def fr(scene, cue, phrase=None, end=False, add=0):
    c = M[scene]['cues'][cue]
    if end: x = c['end']
    elif phrase is None: x = c['start']
    else:
        i = c['spoken'].index(phrase)
        x = c['start'] + (c['end'] - c['start']) * i / len(c['spoken'])
    return round((VO[scene] + x) * FPS + add)

SYNC = {
 'hook': {'line1': fr('hook', 0), 'line2': fr('hook', 1)},
 'problem': {'dup': fr('problem', 1, 'duplicate'), 'amounts': fr('problem', 1, 'incorrect'), 'iban': fr('problem', 1, 'changed'),
             'calm': fr('problem', 1, 'hide'), 'text': fr('problem', 1, 'plain', add=-6)},
 'reveal': {'wordmark': fr('reveal', 0, add=-6), 'sub': fr('reveal', 1)},
 'read': {'chip0': fr('read', 0, 'digital'), 'chip1': fr('read', 0, 'scans'), 'chip2': fr('read', 0, 'QR', add=-8), 'title': fr('read', 1, add=-4)},
 'verify': {'title': fr('verify', 0, add=-4), 'db': fr('verify', 1)},
 'auditor': {'q': fr('auditor', 0, 'answers'), 'a': fr('auditor', 0, 'explains', add=-12), 'decision': fr('auditor', 0, 'explains'),
             's0': fr('auditor', 1, 'six'), 's1': fr('auditor', 1, 'teacher'), 's2': fr('auditor', 1, 'thirty'), 's3': fr('auditor', 1, 'two dollars')},
 'guardrail': {'title': fr('guardrail', 0, add=-4), 'slam': fr('guardrail', 1, 'block'), 'never': fr('guardrail', 1, 'never'), 'tag': fr('guardrail', 1, end=True, add=-8)},
 'case': {'name': fr('case', 1, 'supplier'), 'uid': fr('case', 2, 'company'), 'iban': fr('case', 2, 'bank'), 'hold': fr('case', 3)},
 'results': {'score': fr('results', 0, 'Kaggle', add=-20), 'cards': fr('results', 1), 'tp': fr('results', 1, end=True, add=-10)},
 'finale': {'l0': fr('finale', 0), 'l1': fr('finale', 1, add=-4), 'l2': fr('finale', 2), 'end': fr('finale', 2, end=True, add=-8),
            'topay': fr('finale', 3, add=-6), 'wordmark': fr('finale', 4, add=-4)},
}
json.dump(SYNC, open('src/data/sync.json', 'w'), indent=1)
print(json.dumps(SYNC))
print('total', t)
