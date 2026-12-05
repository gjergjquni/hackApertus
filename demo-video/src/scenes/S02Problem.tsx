import React from 'react';
import SYNC from '../data/sync.json';
const K = SYNC.problem;
import {AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame} from 'remotion';
import {Backdrop, Vignette} from '../components/Backdrop';
import {Invoice, MiniDoc} from '../components/Invoice';
import {Chip, Reveal, Warn} from '../components/Primitives';
import {ILLUSTRATIVE} from '../data/content';
import {C, F} from '../styles/theme';
import {clamp, easeInOut, inOut, prog, rnd} from '../animation/ease';

const N = 64;
const Problem: React.FC<{at: number; x: number; y: number; title: string; detail: React.ReactNode; out: number}> = ({at, x, y, title, detail, out}) => {
  const f = useCurrentFrame();
  const p = prog(f, at, at + 16);
  const o = p * (1 - prog(f, out, out + 15));
  return (
    <div style={{position: 'absolute', left: x, top: y, opacity: o, transform: `translateY(${(1 - p) * 30}px) scale(${0.92 + p * 0.08})`,
      padding: '18px 24px', borderRadius: 18, background: 'linear-gradient(160deg, rgba(239,68,68,0.22), rgba(20,8,10,0.85))',
      border: `1.5px solid ${C.red}`, boxShadow: '0 0 40px rgba(239,68,68,0.35), 0 30px 60px rgba(0,0,0,0.6)', minWidth: 360}}>
      <div style={{display: 'flex', gap: 14, alignItems: 'center', fontFamily: F.head, fontWeight: 700, fontSize: 30, color: C.white}}><Warn size={34} />{title}</div>
      <div style={{marginTop: 8, fontFamily: F.mono, fontSize: 19, color: 'rgba(245,245,245,0.75)'}}>{detail}</div>
    </div>
  );
};

export const S02Problem: React.FC = () => {
  const f = useCurrentFrame();
  // time warp: the vortex decelerates into silence
  const tw = f < K.calm ? f : K.calm + 45 * (1 - Math.exp(-(f - K.calm) / 22));
  const calm = prog(f, K.calm + 2, K.calm + 42, easeInOut);
  const single = 1 - prog(f, 40, 75);
  const sScale = interpolate(f, [0, 60], [1.9, 0.62], {...clamp, easing: easeInOut});
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <Backdrop mountain={0.35} />
      <Img src={staticFile('images/problem.webp')} style={{position: 'absolute', width: 2100, left: -90 - f * 0.25, top: -330, opacity: 0.2 * (1 - calm * 0.6), filter: 'blur(9px)'}} />
      {/* vortex */}
      <AbsoluteFill style={{perspective: 1400, filter: `blur(${calm * 5}px)`, opacity: 1 - calm * 0.72}}>
        {Array.from({length: N}).map((_, i) => {
          const spawn = prog(f, 25 + i * 1.2, 75 + i * 1.2, easeInOut);
          const r = (180 + rnd(i) * 900) * spawn;
          const ang = rnd(i + 1) * Math.PI * 2 + tw * (0.012 + 2.4 / (r + 260));
          const z = rnd(i + 2);
          const x = 960 + Math.cos(ang) * r * 1.25;
          const y = 520 + Math.sin(ang) * r * 0.5 + (z - 0.5) * 180;
          const s = 0.45 + z * 0.75;
          return (
            <div key={i} style={{position: 'absolute', left: x, top: y, opacity: spawn * (0.45 + z * 0.55), zIndex: Math.round(z * 100),
              transform: `translate(-50%,-50%) scale(${s}) rotateZ(${ang * 57 + rnd(i + 4) * 40}deg) rotateY(${Math.sin(tw / 20 + i) * 35}deg)`,
              filter: `blur(${(1 - z) * 3}px)`}}>
              <MiniDoc kind={i} w={130} />
            </div>
          );
        })}
      </AbsoluteFill>
      {/* the single invoice we came from */}
      {single > 0 && (
        <div style={{position: 'absolute', left: 960, top: 540, opacity: single, transform: `translate(-50%,-50%) scale(${sScale}) rotateZ(${f * 0.08}deg)`, zIndex: 200}}>
          <Invoice d={ILLUSTRATIVE} />
        </div>
      )}
      {/* formats and languages */}
      {[
        {t: 'DE', x: 300, y: 250, a: 40}, {t: 'FR', x: 1540, y: 230, a: 52}, {t: 'IT', x: 1620, y: 640, a: 64}, {t: 'EN', x: 260, y: 700, a: 76},
        {t: 'Digital PDF', x: 640, y: 170, a: 58}, {t: 'Scan', x: 1180, y: 860, a: 70}, {t: 'Phone photo', x: 560, y: 880, a: 82},
      ].map((c, i) => {
        const o = inOut(f, c.a, K.calm + 10, 14);
        return <div key={c.t} style={{position: 'absolute', left: c.x, top: c.y + Math.sin(f / 25 + i) * 10, opacity: o, zIndex: 300}}>
          <Chip size={c.t.length > 2 ? 22 : 30}>{c.t}</Chip></div>;
      })}
      {/* what hides inside */}
      <div style={{position: 'absolute', inset: 0, zIndex: 400}}>
        <Problem at={K.dup - 8} x={150} y={360} out={K.calm} title="Duplicate payment" detail="same invoice number, already paid" />
        <Problem at={K.amounts - 8} x={1230} y={380} out={K.calm} title="Incorrect amounts" detail="total ≠ subtotal + VAT" />
        <Problem at={K.iban - 8} x={640} y={640} out={K.calm} title="Changed bank account" detail={<span><s style={{opacity: 0.6}}>CH93 0076 …</s> → CH56 0483 …</span>} />
      </div>
      <Vignette />
      <AbsoluteFill style={{alignItems: 'center', justifyContent: 'center', zIndex: 500}}>
        <Reveal at={K.text} dur={24}>
          <div style={{fontFamily: F.head, fontWeight: 700, fontSize: 92, color: C.white, letterSpacing: -2, textAlign: 'center'}}>
            One wrong payment is <span style={{color: C.magenta}}>one too many.</span></div>
        </Reveal>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
