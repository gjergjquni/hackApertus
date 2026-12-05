import React from 'react';
import SYNC from '../data/sync.json';
const K = SYNC.hook;
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {Invoice} from '../components/Invoice';
import {Reveal} from '../components/Primitives';
import {ILLUSTRATIVE} from '../data/content';
import {C, F} from '../styles/theme';
import {clamp, easeInOut, prog} from '../animation/ease';

export const HEARTBEAT = {first: 18, period: 33}; // frames; mirrored by tools/sound.py

export const S01Hook: React.FC = () => {
  const f = useCurrentFrame();
  const beat = (() => {
    const k = (f - HEARTBEAT.first) % HEARTBEAT.period;
    if (f < HEARTBEAT.first) return 0;
    return Math.exp(-k / 4) + 0.6 * Math.exp(-Math.max(0, k - 7) / 4) * (k >= 7 ? 1 : 0);
  })();
  const reveal = prog(f, 0, 110, easeInOut);
  const scale = interpolate(f, [0, 240], [2.15, 2.75], clamp) + interpolate(f, [222, 240], [0, 1.4], {...clamp, easing: easeInOut});
  const blur = interpolate(f, [0, 70], [10, 0], clamp) + interpolate(f, [225, 240], [0, 6], clamp);
  const hole = 260 + reveal * 520 + beat * 26;
  return (
    <AbsoluteFill style={{background: C.black, overflow: 'hidden'}}>
      {/* invoice, extreme close-up on the bank details */}
      <AbsoluteFill style={{perspective: 1600}}>
        <div style={{position: 'absolute', left: 1180, top: 560, transform: `translate(-50%,-50%) rotateX(14deg) rotateY(-20deg) rotateZ(5deg) scale(${scale})`, transformOrigin: '50% 50%'}}>
          <div style={{transform: 'translate(90px, -260px)', filter: `blur(${blur}px) brightness(${0.65 + beat * 0.12})`}}>
            <Invoice d={ILLUSTRATIVE} highlight={{iban: {color: C.magenta, p: prog(f, K.line2 + 6, K.line2 + 36) * (0.7 + beat * 0.3)}}} />
          </div>
        </div>
      </AbsoluteFill>
      {/* spotlight from darkness */}
      <AbsoluteFill style={{background: `radial-gradient(${hole}px ${hole * 0.75}px at 66% 52%, transparent 0%, rgba(8,11,16,0.55) 45%, ${C.black} 100%)`}} />
      <AbsoluteFill style={{background: `radial-gradient(500px 360px at 66% 52%, rgba(255,46,126,${0.05 + beat * 0.08}), transparent 70%)`}} />
      <AbsoluteFill style={{background: 'linear-gradient(90deg, rgba(8,11,16,0.92) 0%, rgba(8,11,16,0.55) 38%, transparent 60%)'}} />
      <div style={{position: 'absolute', left: 120, top: 390, width: 1150, opacity: 1 - prog(f, 222, 238)}}>
        <Reveal at={K.line1} dur={22}>
          <div style={{fontFamily: F.head, fontWeight: 500, fontSize: 66, color: C.white, letterSpacing: -1, lineHeight: 1.1}}>Every invoice asks a question.</div>
        </Reveal>
        <Reveal at={K.line2} dur={22} style={{marginTop: 26}}>
          <div style={{fontFamily: F.head, fontWeight: 700, fontSize: 66, color: C.magenta, letterSpacing: -1, lineHeight: 1.1, textShadow: '0 0 30px rgba(255,46,126,0.45)'}}>Does it deserve to be paid?</div>
        </Reveal>
      </div>
    </AbsoluteFill>
  );
};
