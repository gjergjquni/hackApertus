import React from 'react';
import SYNC from '../data/sync.json';
const K = SYNC.auditor;
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {Backdrop, Vignette} from '../components/Backdrop';
import {glassStyle, Kicker, Module, Path, Reveal, Tick} from '../components/Primitives';
import {QUESTIONS} from '../data/content';
import {C, F} from '../styles/theme';
import {clamp, easeInOut, prog} from '../animation/ease';

const M = {x: 960, y: 440};
const POS = [
  {x: 960, y: 175}, {x: 470, y: 290}, {x: 400, y: 440}, {x: 470, y: 590},
  {x: 1450, y: 290}, {x: 1520, y: 440}, {x: 1450, y: 590},
];
export const Q_T0 = K.q - 17, Q_DT = 12, A_T0 = K.a, A_DT = 7; // mirrored by tools/sound.py
const STATS = [
  {big: '687', small: 'teacher traces from Apertus 70B', at: K.s0},
  {big: 'r16 · 2 ep', small: 'LoRA · incl. counterfactual cases', at: K.s1},
  {big: '32 min', small: 'on one NVIDIA H200', at: K.s2},
  {big: '≈ $2.70', small: 'fine-tuning cost', at: K.s3},
];

export const S06Auditor: React.FC = () => {
  const f = useCurrentFrame();
  const inP = prog(f, 0, 40, easeInOut);
  const mod = prog(f, 10, 40);
  const pulse = 0.5 + 0.5 * Math.sin(f / 5);
  const decision = prog(f, K.decision - 6, K.decision + 16) * (1 - prog(f, K.s0 - 26, K.s0 - 12));
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <Backdrop mountain={0.45} />
      <div style={{position: 'absolute', left: 110, top: 64}}>
        <Kicker>Step 3 · Audit</Kicker>
      </div>
      {/* case file flies into the auditor */}
      {inP < 1 && <div style={{position: 'absolute', left: interpolate(inP, [0, 1], [1250, M.x]), top: interpolate(inP, [0, 1], [760, M.y]), transform: `translate(-50%,-50%) scale(${1 - inP * 0.8})`,
        opacity: 1 - prog(f, 30, 40), width: 360, height: 120, ...glassStyle(true), display: 'flex', alignItems: 'center', justifyContent: 'center',
        fontFamily: F.head, fontWeight: 700, fontSize: 30, color: C.white}}>Evidence case file</div>}
      <svg width={1920} height={1080} style={{position: 'absolute'}}>
        {POS.map((p, i) => <Path key={i} d={`M ${M.x} ${M.y} L ${p.x} ${p.y}`} p={prog(f, Q_T0 + i * Q_DT, Q_T0 + i * Q_DT + 14)} width={2} />)}
      </svg>
      <div style={{position: 'absolute', left: M.x - 190, top: M.y - 150, opacity: mod, transform: `scale(${0.85 + mod * 0.15})`}}>
        <Module title="Apertus 8B" sub="v1.5 + LoRA · Auditor" w={380} h={300} pulse={f > 36 && f < 40 ? 1 : pulse * 0.6} />
      </div>
      {POS.map((p, i) => {
        const a = prog(f, Q_T0 + i * Q_DT + 6, Q_T0 + i * Q_DT + 20);
        return (
          <div key={i} style={{position: 'absolute', left: p.x, top: p.y, transform: `translate(-50%,-50%) scale(${0.85 + a * 0.15})`, opacity: a,
            ...glassStyle(), borderRadius: 18, padding: '16px 22px', display: 'flex', alignItems: 'center', gap: 16, minWidth: 300}}>
            <div style={{fontFamily: F.mono, fontSize: 18, color: C.magenta}}>Q{i + 1}</div>
            <div style={{flex: 1, fontFamily: F.head, fontWeight: 500, fontSize: 28, color: C.white, whiteSpace: 'nowrap'}}>{QUESTIONS[i]}</div>
            <Tick size={34} p={prog(f, A_T0 + i * A_DT, A_T0 + i * A_DT + 8)} />
          </div>
        );
      })}
      {/* explained, proposed decision */}
      <div style={{position: 'absolute', left: 300, top: 800, width: 1320, ...glassStyle(true), padding: '22px 30px', display: 'flex', gap: 30, alignItems: 'center', opacity: decision}}>
        <div style={{fontFamily: F.head, fontWeight: 700, fontSize: 40, color: C.green, padding: '8px 22px', border: `2px solid ${C.green}`, borderRadius: 14, boxShadow: `0 0 20px ${C.green}66`}}>PAY</div>
        <div>
          <div style={{fontFamily: F.mono, fontSize: 18, color: C.dim}}>proposed decision · reason_for_clerk</div>
          <div style={{fontFamily: F.body, fontStyle: 'italic', fontSize: 25, color: C.white, marginTop: 4}}>
            {'Complete and consistent; vendor and bank details on record; not blacklisted; not paid before; amounts add up.'.slice(0, Math.max(0, Math.floor((f - K.decision - 4) * 3.2)))}</div>
        </div>
      </div>
      {/* fine-tuning facts */}
      <div style={{position: 'absolute', left: 160, top: 790, width: 1600, display: 'flex', gap: 24}}>
        {STATS.map((s) => {
          const p = prog(f, s.at, s.at + 18);
          return (
            <div key={s.big} style={{flex: 1, ...glassStyle(), padding: '20px 26px', opacity: p, transform: `translateY(${(1 - p) * 30}px)`}}>
              <div style={{fontFamily: F.head, fontWeight: 700, fontSize: 52, color: C.white, letterSpacing: -1}}>{s.big}</div>
              <div style={{fontFamily: F.body, fontSize: 20, color: C.dim, marginTop: 4}}>{s.small}</div>
            </div>
          );
        })}
      </div>
      <div style={{position: 'absolute', left: 0, right: 0, top: 735, textAlign: 'center', opacity: prog(f, K.s0 - 12, K.s0 + 4)}}>
        <Reveal at={K.s0 - 12}><div style={{fontFamily: F.head, fontSize: 26, letterSpacing: 6, color: C.magenta, textTransform: 'uppercase'}}>Fine-tuned for this task</div></Reveal>
      </div>
      <Vignette />
    </AbsoluteFill>
  );
};
