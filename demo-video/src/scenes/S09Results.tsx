import React from 'react';
import SYNC from '../data/sync.json';
const K = SYNC.results;
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {Backdrop, Vignette} from '../components/Backdrop';
import {glassStyle, Kicker} from '../components/Primitives';
import {C, F} from '../styles/theme';
import {clamp, easeInOut, prog} from '../animation/ease';

export const CARD_T0 = K.cards + 11, CARD_DT = 16, TP_T0 = K.cards + 110; // mirrored by tools/sound.py
const CARDS = [
  {big: '0.9990', label: 'Validation extraction score', note: 'held-out validation set, 80 invoices'},
  {big: '200/200', label: 'Identical OCR outputs', note: 'fresh rerun from the PDFs'},
  {big: '199/200', label: 'Identical extractions', note: 'fresh rerun, uncached 70B'},
  {big: '0.9798 / 0.914', label: 'Held-out lockbox estimate', note: 'extraction / decision balanced accuracy'},
];

export const S09Results: React.FC = () => {
  const f = useCurrentFrame();
  const through = prog(f, 0, 22, easeInOut);
  const count = prog(f, K.score - 18, K.score + 66, (t) => 1 - Math.pow(1 - t, 3));
  const up = prog(f, K.cards - 17, K.cards + 15, easeInOut);
  const TARGET = '0.99807';
  const locked = Math.floor(count * TARGET.length + 0.0001);
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <Backdrop mountain={0.45} />
      {/* HOLD stamp flies through the camera */}
      {through < 1 && <div style={{position: 'absolute', left: 960, top: 540, transform: `translate(-50%,-50%) rotate(-9deg) scale(${1 + through * 7})`, opacity: 1 - through,
        fontFamily: F.head, fontWeight: 700, fontSize: 190, color: C.red, border: `12px solid ${C.red}`, borderRadius: 30, padding: '0 50px', filter: `blur(${through * 10}px)`}}>HOLD</div>}
      <div style={{position: 'absolute', left: 110, top: 64, opacity: prog(f, 14, 30)}}><Kicker>Results</Kicker></div>
      <div style={{position: 'absolute', left: 960, top: interpolate(up, [0, 1], [470, 205]), transform: `translate(-50%,-50%) scale(${interpolate(up, [0, 1], [1, 0.62])})`, textAlign: 'center', opacity: prog(f, 18, 34)}}>
        <div style={{fontFamily: F.head, fontWeight: 700, fontSize: 250, letterSpacing: -6, color: C.white, lineHeight: 1, fontVariantNumeric: 'tabular-nums',
          textShadow: `0 0 ${40 + prog(f, K.score + 64, K.score + 76) * 40}px rgba(255,46,126,0.55)`}}>
          {TARGET.split('').map((ch, i) => i < locked || ch === '.' ? <span key={i}>{ch}</span>
            : <span key={i} style={{opacity: 0.12, filter: 'blur(14px)'}}>{String((Math.floor(f / 2) * 7 + i * 3) % 10)}</span>)}</div>
        <div style={{fontFamily: F.head, fontSize: 46, color: C.magenta, marginTop: 10}}>Kaggle public leaderboard score</div>
        <div style={{fontFamily: F.body, fontSize: 26, color: C.dim, marginTop: 10, opacity: prog(f, K.score + 68, K.score + 84)}}>Challenge test-set score, not a measured real-world accuracy rate.</div>
      </div>
      <div style={{position: 'absolute', left: 110, right: 110, top: 410, display: 'flex', gap: 24}}>
        {CARDS.map((c, i) => {
          const p = prog(f, CARD_T0 + i * CARD_DT, CARD_T0 + i * CARD_DT + 18);
          return (
            <div key={c.big} style={{flex: 1, ...glassStyle(i === 1 || i === 2), padding: '26px 28px', opacity: p, transform: `translateY(${(1 - p) * 40}px)`}}>
              <div style={{fontFamily: F.head, fontWeight: 700, fontSize: i === 3 ? 50 : 66, color: C.white, letterSpacing: -1.5, whiteSpace: 'nowrap', lineHeight: 1.15}}>{c.big}</div>
              <div style={{fontFamily: F.body, fontWeight: 600, fontSize: 24, color: C.white, marginTop: 8}}>{c.label}</div>
              <div style={{fontFamily: F.body, fontSize: 19, color: C.dim, marginTop: 4}}>{c.note}</div>
            </div>
          );
        })}
      </div>
      <div style={{position: 'absolute', left: 110, right: 110, top: 690, display: 'flex', gap: 24}}>
        {[{big: '~5,300', u: 'invoices / hour', l: 'Reader · Apertus 70B · 24 parallel requests'}, {big: '~1,600', u: 'invoices / hour', l: 'Auditor · Apertus 8B + LoRA · one H200, batched'}].map((t, i) => {
          const p = prog(f, TP_T0 + i * 18, TP_T0 + 18 + i * 18);
          return (
            <div key={t.big} style={{flex: 1, ...glassStyle(), padding: '22px 30px', display: 'flex', alignItems: 'center', gap: 26, opacity: p, transform: `translateY(${(1 - p) * 30}px)`}}>
              <div style={{fontFamily: F.head, fontWeight: 700, fontSize: 64, color: C.white, letterSpacing: -1.5}}>{t.big}</div>
              <div><div style={{fontFamily: F.body, fontWeight: 600, fontSize: 24, color: C.magenta}}>{t.u}</div>
                <div style={{fontFamily: F.body, fontSize: 21, color: C.dim, marginTop: 2}}>{t.l}</div></div>
            </div>
          );
        })}
      </div>
      <div style={{position: 'absolute', left: 110, right: 110, top: 880, textAlign: 'center', fontFamily: F.body, fontSize: 23, color: C.dim, opacity: prog(f, TP_T0 + 40, TP_T0 + 56)}}>
        Model stages measured separately, not end-to-end throughput. CPU OCR on scanned pages remains the bottleneck.</div>
      <Vignette />
    </AbsoluteFill>
  );
};
