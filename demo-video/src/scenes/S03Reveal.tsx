import React from 'react';
import SYNC from '../data/sync.json';
const K = SYNC.reveal;
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {Backdrop, Vignette} from '../components/Backdrop';
import {Architecture, ARCH_W} from '../components/Architecture';
import {MiniDoc} from '../components/Invoice';
import {Wordmark} from '../components/Primitives';
import {C, F} from '../styles/theme';
import {clamp, easeInOut, prog, rnd} from '../animation/ease';

export const S03Reveal: React.FC = () => {
  const f = useCurrentFrame();
  const path = prog(f, 0, 34, easeInOut);
  const wm = prog(f, K.wordmark + 10, K.wordmark + 48);
  const up = prog(f, 92, 128, easeInOut);
  const arch = prog(f, 104, 168, easeInOut);
  const cam = interpolate(f, [104, 196], [1.12, 0.74], {...clamp, easing: easeInOut});
  const camX = interpolate(f, [104, 196], [380, 0], {...clamp, easing: easeInOut});
  const token = interpolate(f, [128, 196], [0, 2.4], {...clamp, easing: easeInOut});
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <Backdrop mountain={0.55} />
      {/* frozen documents recede */}
      {Array.from({length: 22}).map((_, i) => {
        const o = (1 - prog(f, 10, 60)) * 0.35;
        return <div key={i} style={{position: 'absolute', left: rnd(i) * 1800, top: rnd(i + 5) * 900, opacity: o,
          transform: `scale(${0.5 + rnd(i + 2) * 0.5 - prog(f, 10, 60) * 0.2}) rotate(${rnd(i + 3) * 80 - 40}deg)`, filter: 'blur(4px)'}}><MiniDoc kind={i} w={120} /></div>;
      })}
      {/* energy path */}
      <svg width={1920} height={1080} style={{position: 'absolute', opacity: 1 - up}}>
        <path d="M -40 640 C 400 640, 600 520, 960 540 S 1500 460, 1960 470" fill="none" stroke={C.magenta} strokeWidth={14} opacity={0.18} pathLength={1} strokeDasharray="1" strokeDashoffset={1 - path} />
        <path d="M -40 640 C 400 640, 600 520, 960 540 S 1500 460, 1960 470" fill="none" stroke="#ffd1e3" strokeWidth={3} pathLength={1} strokeDasharray="1" strokeDashoffset={1 - path} />
      </svg>
      {/* wordmark */}
      <div style={{position: 'absolute', left: 960, top: interpolate(up, [0, 1], [470, 120]), transform: `translate(-50%,-50%) scale(${interpolate(up, [0, 1], [1, 0.48]) * (0.94 + wm * 0.06)})`,
        opacity: wm, filter: `blur(${(1 - wm) * 12}px)`, textAlign: 'center'}}>
        <Wordmark size={170} />
        <div style={{marginTop: 26, fontFamily: F.head, fontSize: 44, color: C.white, opacity: prog(f, K.sub - 12, K.sub + 13) * (1 - up * 0.2), letterSpacing: 1}}>
          AI invoice auditing with <span style={{color: C.magenta, fontWeight: 700}}>Apertus</span></div>
      </div>
      {/* architecture tracking shot */}
      <div style={{position: 'absolute', left: 960 + camX, top: 600, opacity: arch > 0 ? 1 : 0, perspective: 1800,
        transform: `translate(-50%,-50%) scale(${cam})`}}>
        <div style={{transform: `rotateX(${interpolate(f, [104, 196], [16, 8], clamp)}deg)`, width: ARCH_W}}>
          <Architecture appear={arch} token={f > 128 ? token : -1} />
        </div>
      </div>
      <Vignette />
    </AbsoluteFill>
  );
};
