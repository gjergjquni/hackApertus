"""Generate the narration with Kokoro-82M (open-weights TTS) as a stand-in for ElevenLabs.
Each scene is a list of (spoken_text, pause_after_seconds). Spoken text uses phonetic spellings
where needed; subtitles use the written form in narration.json."""
import json, sys, numpy as np, soundfile as sf
from kokoro_onnx import Kokoro

MODEL_DIR, OUT = sys.argv[1], sys.argv[2]
VOICE, SPEED = "af_heart", 1.0
SCENES = [
 ("hook", [("Every invoice asks a question.", 0.9), ("But not every invoice deserves to be paid.", 0.6)]),
 ("problem", [("Hundreds of documents arrive, in different formats and four languages.", 0.25),
              ("Behind them, duplicate payments, incorrect amounts, and changed bank accounts can hide in plain sight.", 0.6)]),
 ("reveal", [("Meet Innovate Zee.", 0.3), ("An intelligent invoice auditor, powered by Apertus.", 0.6)]),
 ("read", [("First, we read digital documents, scans, and payment QR codes.", 0.25),
           ("Apertus seventy B transforms their contents into structured financial data.", 0.6)]),
 ("verify", [("Thirty-five deterministic rules check every extracted value against the printed evidence.", 0.25),
             ("Company records then provide the facts needed to investigate each invoice.", 0.6)]),
 ("auditor", [("Our fine-tuned Apertus eight B auditor answers seven audit questions, and explains its decision.", 0.25),
              ("We trained it on six hundred and eighty-seven teacher traces, in thirty-two minutes, for about two dollars seventy.", 0.6)]),
 ("guardrail", [("Fourteen payment controls add a final layer of protection.", 0.2),
                ("Code can block a payment, but never override a rejection.", 0.6)]),
 ("case", [("Consider this actual test case.", 0.3), ("The supplier name looks legitimate.", 0.3),
           ("Yet the company identifier is unknown, and the bank account belongs to another vendor.", 1.0),
           ("Payment held, with an explanation a clerk can act on.", 0.6)]),
 ("results", [("Our pipeline achieved a public Kaggle score of zero point nine nine eight zero seven.", 0.25),
              ("A fresh rerun reproduced all two hundred OCR outputs, and one hundred and ninety-nine of two hundred extractions.", 0.6)]),
 ("finale", [("Open Swiss models.", 0.2), ("Deployable on the company's own infrastructure.", 0.2),
             ("Fewer manual checks, with evidence behind every decision.", 0.9),
             ("To pay, or not to pay.", 0.5), ("Innovate Zee.", 0.8)]),
]
k = Kokoro(f"{MODEL_DIR}/kokoro-v1.0.onnx", f"{MODEL_DIR}/voices-v1.0.bin")
meta, sr_out = [], None
for name, lines in SCENES:
    parts, cues, t = [], [], 0.0
    for text, pause in lines:
        a, sr = k.create(text, voice=VOICE, speed=SPEED, lang="en-us")
        sr_out = sr
        cues.append({"start": round(t, 3), "end": round(t + len(a) / sr, 3), "spoken": text})
        parts += [a, np.zeros(int(pause * sr), dtype=a.dtype)]
        t += len(a) / sr + pause
    audio = np.concatenate(parts)
    sf.write(f"{OUT}/vo_{name}.wav", audio, sr)
    meta.append({"scene": name, "duration": round(len(audio) / sr, 3), "cues": cues})
    print(name, round(len(audio) / sr, 2))
json.dump(meta, open(f"{OUT}/narration_timing.json", "w"), indent=1)
print("TOTAL", round(sum(m["duration"] for m in meta), 2))
