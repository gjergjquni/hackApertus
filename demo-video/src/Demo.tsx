import React from 'react';
import {AbsoluteFill, Audio, Sequence, staticFile, useCurrentFrame, interpolate} from 'remotion';
import timeline from './data/timeline.json';
import {C} from './styles/theme';
import {S01Hook} from './scenes/S01Hook';
import {S02Problem} from './scenes/S02Problem';
import {S03Reveal} from './scenes/S03Reveal';
import {S04Read} from './scenes/S04Read';
import {S05Verify} from './scenes/S05Verify';
import {S06Auditor} from './scenes/S06Auditor';
import {S07Guardrail} from './scenes/S07Guardrail';
import {S08Case} from './scenes/S08Case';
import {S09Results} from './scenes/S09Results';
import {S10Finale} from './scenes/S10Finale';

const SCENES: Record<string, React.FC> = {
  hook: S01Hook, problem: S02Problem, reveal: S03Reveal, read: S04Read, verify: S05Verify,
  auditor: S06Auditor, guardrail: S07Guardrail, case: S08Case, results: S09Results, finale: S10Finale,
};
const XF = 14; // crossfade frames: the incoming scene fades in over the outgoing one

const FadeIn: React.FC<{children: React.ReactNode; first: boolean}> = ({children, first}) => {
  const f = useCurrentFrame();
  const o = first ? 1 : interpolate(f, [0, XF], [0, 1], {extrapolateRight: 'clamp'});
  return <AbsoluteFill style={{opacity: o}}>{children}</AbsoluteFill>;
};

export const Demo: React.FC<{withAudio?: boolean}> = ({withAudio = true}) => {
  const fps = timeline.fps;
  return (
    <AbsoluteFill style={{background: C.black}}>
      {timeline.scenes.map((s, i) => {
        const Comp = SCENES[s.id];
        const from = Math.round(s.start * fps);
        const last = i === timeline.scenes.length - 1;
        const dur = Math.round(s.dur * fps) + (last ? 0 : XF);
        return (
          <Sequence key={s.id} from={from} durationInFrames={dur} name={s.id}>
            <FadeIn first={i === 0}><Comp /></FadeIn>
          </Sequence>
        );
      })}
      {withAudio && <Audio src={staticFile('audio/mix.wav')} />}
    </AbsoluteFill>
  );
};
