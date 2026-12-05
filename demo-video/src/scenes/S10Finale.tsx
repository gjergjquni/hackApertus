import React from 'react';
import SYNC from '../data/sync.json';
const K = SYNC.finale;
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {Backdrop, Vignette} from '../components/Backdrop';
import {MiniDoc} from '../components/Invoice';
import {Caption, MountainIcon, Reveal, Wordmark} from '../components/Primitives';
import {C, F} from '../styles/theme';
import {clamp, easeInOut, prog, rnd} from '../animation/ease';

export const WORDMARK_AT = K.wordmark; // mirrored by tools/sound.py
const P = {x: 110, y: 230, w: 1040, h: 600};

const Rack: React.FC<{x: number; f: number; i: number}> = ({x, f, i}) => (
  <div style={{position: 'absolute', left: x, top: 150, width: 150, height: 300, borderRadius: 10, background: 'linear-gradient(90deg,#14171d,#2a2f39 50%,#101318)',
    border: '1px solid rgba(255,255,255,0.18)', boxShadow: '0 30px 60px rgba(0,0,0,0.6)'}}>
    {Array.from({length: 8}).map((_, k) => (
      <div key={k} style={{margin: '12px 14px 0', height: 22, borderRadius: 3, background: '#0b0d11', border: '1px solid rgba(255,255,255,0.08)', display: 'flex', alignItems: 'center', gap: 6, padding: '0 8px'}}>
        <div style={{width: 40, height: 3, background: C.magenta, opacity: 0.4 + 0.6 * ((Math.floor(f / 6) + k * 3 + i) % 5 === 0 ? 1 : 0.3), boxShadow: `0 0 6px ${C.magenta}`}} />
        <div style={{width: 5, height: 5, borderRadius: 3, background: (k + Math.floor(f / 9) + i) % 4 ? C.green : '#333'}} />
      </div>
    ))}
  </div>
);

export const S10Finale: React.FC = () => {
  const f = useCurrentFrame();
  const zoom = interpolate(f, [0, 60], [1.25, 1], {...clamp, easing: easeInOut});
  const end = prog(f, K.end, K.end + 30, easeInOut);
  const wm = prog(f, WORDMARK_AT, WORDMARK_AT + 26);
  const fadeOut = prog(f, 409, 429);
  return (
    <AbsoluteFill style={{overflow: 'hidden', background: C.black}}>
      <AbsoluteFill style={{opacity: 1 - end}}>
        <Backdrop mountain={0.55} />
        <div style={{position: 'absolute', inset: 0, transform: `scale(${zoom})`, transformOrigin: '40% 50%'}}>
          {/* protected perimeter */}
          <div style={{position: 'absolute', left: P.x, top: P.y, width: P.w, height: P.h, borderRadius: 30, border: `2.5px dashed ${C.magenta}`,
            background: 'linear-gradient(160deg, rgba(255,46,126,0.08), rgba(6,34,46,0.25))', boxShadow: `0 0 60px rgba(255,46,126,0.3), inset 0 0 60px rgba(255,46,126,0.12)`}}>
            <div style={{position: 'absolute', left: 30, top: -26, padding: '8px 20px', borderRadius: 12, background: C.black, border: `2px solid ${C.magenta}`,
              fontFamily: F.head, fontWeight: 700, fontSize: 30, color: C.white}}>Customer infrastructure · on-prem</div>
            {[200, 370, 540].map((x, i) => <Rack key={x} x={x} f={f} i={i} />)}
            <div style={{position: 'absolute', left: 215, top: 470, width: 460, textAlign: 'center', fontFamily: F.body, fontSize: 21, color: C.dim}}>
              Apertus 70B Reader · Apertus 8B Auditor · rules + guardrail</div>
            {/* outcomes */}
            <div style={{position: 'absolute', right: 30, top: 150, padding: '12px 20px', borderRadius: 14, border: `2px solid ${C.green}`, background: `${C.green}22`, fontFamily: F.head, fontWeight: 700, fontSize: 26, color: C.white}}>PAY · routine</div>
            <div style={{position: 'absolute', right: 30, top: 330, padding: '12px 20px', borderRadius: 14, border: `2px solid ${C.amber}`, background: `${C.amber}22`, fontFamily: F.head, fontWeight: 700, fontSize: 26, color: C.white, textAlign: 'center'}}>
              Human review<div style={{fontFamily: F.body, fontWeight: 400, fontSize: 18, color: C.dim}}>each with a reason</div></div>
          </div>
          {/* invoices flowing: enter, get processed, exit to PAY or review, never leaving the perimeter */}
          {Array.from({length: 14}).map((_, i) => {
            const t = ((f + i * 22) % 150) / 150;
            const exception = i % 4 === 1;
            const x = interpolate(t, [0, 0.25, 0.6, 1], [P.x - 40, P.x + 130, P.x + 700, P.x + P.w - 270]);
            const y = interpolate(t, [0, 0.25, 0.6, 1], [P.y + 300, P.y + 300, P.y + 300, P.y + (exception ? 360 : 180)]);
            const o = interpolate(t, [0, 0.06, 0.82, 0.95], [0, 1, 1, 0], clamp);
            return <div key={i} style={{position: 'absolute', left: x, top: y, opacity: o * (f > 10 ? 1 : 0), transform: `translate(-50%,-50%) rotate(${(rnd(i) - 0.5) * 16}deg)`,
              filter: t > 0.6 ? `drop-shadow(0 0 10px ${exception ? C.amber : C.green})` : `drop-shadow(0 0 8px ${C.magenta})`}}><MiniDoc kind={i} w={46} /></div>;
          })}
        </div>
        <div style={{position: 'absolute', left: 1225, top: 360, display: 'flex', flexDirection: 'column', gap: 34}}>
          {[{t: 'Open Swiss models.', a: K.l0}, {t: 'On-premises deployment.', a: K.l1}, {t: 'Every decision explained.', a: K.l2}].map((l) => (
            <Reveal key={l.t} at={l.a} dur={20}><div style={{display: 'flex', alignItems: 'center', gap: 18, fontFamily: F.head, fontWeight: 700, fontSize: 44, color: C.white, letterSpacing: -1, whiteSpace: 'nowrap'}}>
              <MountainIcon size={56} />{l.t}</div></Reveal>
          ))}
        </div>
        <Caption style={{position: 'absolute', left: P.x, top: P.y + P.h + 40, width: 1100, opacity: prog(f, 70, 90)}}>
          Production design. Hackathon runs used the shared Apertus gateway and Hugging Face Jobs GPUs.</Caption>
        <Vignette />
      </AbsoluteFill>
      {/* finale */}
      <AbsoluteFill style={{opacity: end * (1 - fadeOut), alignItems: 'center', justifyContent: 'center', background: `radial-gradient(60% 50% at 50% 50%, rgba(255,46,126,${0.12 * end}), transparent 70%)`}}>
        <div style={{position: 'absolute', top: 250, width: '100%', textAlign: 'center'}}>
          <Reveal at={K.end + 2} dur={20}><div style={{fontFamily: F.head, fontWeight: 500, fontSize: 42, color: C.dim, letterSpacing: 0.5}}>
            Apertus reads. Apertus explains. <span style={{color: C.white, fontWeight: 700}}>Code verifies.</span></div></Reveal>
        </div>
        <div style={{position: 'absolute', top: 360, width: '100%', textAlign: 'center'}}>
          <Reveal at={K.topay} dur={22}><div style={{fontFamily: F.head, fontWeight: 700, fontSize: 104, color: C.white, letterSpacing: -2}}>
            To Pay, or <span style={{color: C.magenta}}>Not to Pay.</span></div></Reveal>
        </div>
        <div style={{position: 'absolute', top: 600, left: 0, right: 0, display: 'flex', justifyContent: 'center', opacity: wm, transform: `scale(${0.92 + wm * 0.08})`, filter: `blur(${(1 - wm) * 10}px)`}}>
          <Wordmark size={120} />
        </div>
        <div style={{position: 'absolute', top: 770, width: '100%', textAlign: 'center', fontFamily: F.body, fontSize: 30, letterSpacing: 6, color: C.dim, textTransform: 'uppercase', opacity: prog(f, WORDMARK_AT + 24, WORDMARK_AT + 44)}}>
          InnovateZ — HackApertus Basel</div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
