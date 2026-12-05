# InnovateZ: cinematic product demo (117 s)

A Remotion (React + TypeScript) project that renders the 1920×1080, 30 fps H.264 demo of the
InnovateZ invoice auditor for HackApertus Basel ("To Pay, or Not to Pay").

| Output | Path |
|---|---|
| Final video | `output/innovatez-demo.mp4` |
| Narration script (ElevenLabs-ready) | `output/narration.txt` |
| Subtitles | `output/subtitles.srt` |
| Mixed soundtrack / music+SFX only | `public/audio/mix.wav`, `public/audio/music_sfx.wav` |
| Per-scene voice tracks | `public/audio/vo_<scene>.wav` |

## Rebuild

```bash
npm install
python3 tools/narrate.py <kokoro_model_dir> public/audio   # voice, optional (see below)
python3 tools/sound.py                                     # music + SFX + mix -> public/audio/mix.wav
python3 tools/subtitles.py                                 # srt + narration.txt
npm run render                                             # -> output/innovatez-demo.mp4
npm run studio                                             # interactive editor
```

## Structure

- `src/data/timeline.json`: scene start, length and voice offset. Shared by the video and `tools/sound.py`.
- `src/data/content.ts`: every number and label on screen, with its source in the repository.
- `src/scenes/S01Hook.tsx` … `S10Finale.tsx`: one component per scene. Sound cue frames are exported
  constants (e.g. `SLAM`, `HOLD_AT`) mirrored in `tools/sound.py`.
- `src/components/`: shared set (backdrop, glass modules, invoice, architecture row).
- `public/images/`: the team's reference art. Only the alpine ridge (as a backdrop) and the
  blurred document vortex are used directly. Every label, number and invoice is rendered as live
  text, so no illustrative values from the art reach the screen.

## Narration

The voice in this render is **Kokoro-82M** (open weights, voice `af_heart`), a stand-in for
ElevenLabs. To swap in ElevenLabs:
1. Generate one WAV per scene from `output/narration.txt`, named `public/audio/vo_<scene>.wav`.
2. Adjust each scene's `dur` in `src/data/timeline.json` if a take is longer.
3. Rerun `tools/sound.py` and `tools/subtitles.py`, then `npm run render`. Keep the total under 118 s.

## Accuracy notes

- Sources: `technical_report.md`, `src/elsinore/reference_policy.py` (the 14 `CONTROL_VETO`
  controls), `artefacts/test/audit_trail.jsonl` and `submission.csv`.
- The read/verify/audit scenes use an **illustrative** invoice (Alpenblick Druck AG). It is labelled as such on screen.
- doc-ea01ca4f3e81 is real. Its fields are the pipeline's extracted values. The original PDF is not
  in the repository, so the page is a labelled reconstruction. Findings `UNKNOWN_VENDOR` and
  `IBAN_BELONGS_TO_OTHER_VENDOR` come from the code checks; the quoted reason is the Auditor's
  actual `reason_for_clerk`. The Auditor's own answer to Q5 did not flag the IBAN. The guardrail
  checks it either way, and the final decision is `not_pay`.
- 0.99807 is labelled as the Kaggle public leaderboard score, not real-world accuracy. Throughputs
  are labelled as separately measured model stages, not end-to-end.
- Sound design is synthesised from scratch in `tools/sound.py`. No third-party samples or music.
