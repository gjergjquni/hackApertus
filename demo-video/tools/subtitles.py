"""Write output/subtitles.srt and output/narration.txt from the measured narration timing."""
import json
T = json.load(open('src/data/timeline.json'))
M = {m['scene']: m for m in json.load(open('public/audio/narration_timing.json'))}
WRITTEN = {
 'Meet Innovate Z.': 'Meet InnovateZ.', 'Innovate Z.': 'InnovateZ.',
 'Apertus seventy B transforms their contents into structured financial data.': 'Apertus 70B transforms their contents into structured financial data.',
 'Thirty-five deterministic rules check every extracted value against the printed evidence.': '35 deterministic rules check every extracted value against the printed evidence.',
 'Our fine-tuned Apertus eight B auditor answers seven audit questions, and explains its decision.': 'Our fine-tuned Apertus 8B auditor answers seven audit questions, and explains its decision.',
 'We trained it on six hundred and eighty-seven teacher traces, in thirty-two minutes, for about two dollars seventy.': 'We trained it on 687 teacher traces, in 32 minutes, for about $2.70.',
 'Fourteen payment controls add a final layer of protection.': '14 payment controls add a final layer of protection.',
 'Our pipeline achieved a public Kaggle score of zero point nine nine eight zero seven.': 'Our pipeline achieved a public Kaggle score of 0.99807.',
 'A fresh rerun reproduced all two hundred OCR outputs, and one hundred and ninety-nine of two hundred extractions.': 'A fresh rerun reproduced all 200 OCR outputs, and 199 of 200 extractions.',
}
def ts(x):
    h, r = divmod(x, 3600); m, s = divmod(r, 60)
    return f"{int(h):02}:{int(m):02}:{int(s):02},{int(round((s % 1) * 1000)) % 1000:03}"
srt, txt, n = [], [], 1
for s in T['scenes']:
    para = []
    for c in M[s['id']]['cues']:
        w = WRITTEN.get(c['spoken'], c['spoken'])
        a, b = s['start'] + s['vo'] + c['start'], s['start'] + s['vo'] + c['end'] + 0.15
        srt.append(f"{n}\n{ts(a)} --> {ts(b)}\n{w}\n"); n += 1; para.append(w)
    txt.append(f"[{ts(s['start'])[:8]}  {s['id']}]\n" + ' '.join(para))
open('output/subtitles.srt', 'w').write('\n'.join(srt))
open('output/narration.txt', 'w').write(
 'InnovateZ: demo narration (ElevenLabs-ready). Voice: ElevenLabs Daniel (eleven_multilingual_v2, speed 1.1). Delivery: calm, documentary;\n'
 'pauses after "asks a question", before "Payment held", and before "To pay, or not to pay".\n'
 'Each paragraph starts at the time shown; one WAV per scene keeps the sync (see README).\n\n' + '\n\n'.join(txt) + '\n')
print(n - 1, 'cues')
