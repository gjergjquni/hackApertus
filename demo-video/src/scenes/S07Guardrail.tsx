import React from 'react';
import SYNC from '../data/sync.json';
const K = SYNC.guardrail;
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {Backdrop, Vignette} from '../components/Backdrop';
import {Kicker, Reveal} from '../components/Primitives';
import {C, F} from '../styles/theme';
import {clamp, easeInOut, prog} from '../animation/ease';

export const SLAM = K.slam; // frame of the barrier impact; mirrored by tools/sound.py
const CONTROLS = ['MISSING_NUMBER', 'MISSING_TOTAL', 'MISSING_ISSUER_UID', 'MISSING_IBAN', 'IBAN_CHECK_DIGIT', 'UID_CHECK_DIGIT', 'BLACKLISTED',
  'UNKNOWN_VENDOR', 'IBAN_DIFFERS_FROM_REGISTERED', 'IBAN_BELONGS_TO_OTHER_VENDOR', 'ALREADY_PAID', 'TOTAL_INFLATED', 'VAT_NOT_ADDED_UP', 'VAT_WRONG_AMOUNT'];
const GX = 1180, LANE = 560;

const Token: React.FC<{x: number; label: string; color: string; o?: number; sub?: string}> = ({x, label, color, o = 1, sub}) => (
  <div style={{position: 'absolute', left: x, top: LANE, transform: 'translate(-50%,-50%)', opacity: o, textAlign: 'center'}}>
    <div style={{fontFamily: F.head, fontWeight: 700, fontSize: 38, color: C.white, padding: '12px 26px', borderRadius: 16, background: `${color}33`,
      border: `2px solid ${color}`, boxShadow: `0 0 30px ${color}88`, whiteSpace: 'nowrap'}}>{label}</div>
    {sub && <div style={{marginTop: 10, fontFamily: F.body, fontSize: 20, color: C.dim, whiteSpace: 'nowrap'}}>{sub}</div>}
  </div>
);

export const S07Guardrail: React.FC = () => {
  const f = useCurrentFrame();
  // barrier: open (raised) until the slam
  const lift = f < SLAM - 8 ? 1 : 1 - prog(f, SLAM - 8, SLAM, (t) => t * t);
  const shake = f >= SLAM && f < SLAM + 12 ? Math.sin((f - SLAM) * 2.4) * (12 - (f - SLAM)) * 0.9 : 0;
  const aX = interpolate(f, [24, 110], [560, 1680], {...clamp, easing: easeInOut});
  const bX = interpolate(f, [92, SLAM], [560, GX - 150], {...clamp, easing: (t) => t * (2 - t)});
  const failed = f >= SLAM;
  return (
    <AbsoluteFill style={{overflow: 'hidden', transform: `translate(${shake}px, ${shake * 0.4}px)`}}>
      <Backdrop mountain={0.4} />
      <div style={{position: 'absolute', left: 110, top: 64}}>
        <Kicker>Step 4 · Guardrail</Kicker>
        <Reveal at={10} dur={20} style={{marginTop: 10}}>
          <div style={{fontFamily: F.head, fontWeight: 700, fontSize: 62, color: C.white, letterSpacing: -1}}>14 deterministic payment controls</div>
        </Reveal>
      </div>
      <div style={{position: 'absolute', left: 110, top: 250}}>
        {CONTROLS.map((c, i) => {
          const p = prog(f, 14 + i * 4, 26 + i * 4);
          const hit = failed && c === 'IBAN_BELONGS_TO_OTHER_VENDOR' && false;
          return <div key={c} style={{fontFamily: F.mono, fontSize: 19, height: 37, color: hit ? C.red : 'rgba(245,245,245,0.72)', opacity: p, transform: `translateX(${(1 - p) * -20}px)`, display: 'flex', alignItems: 'center', gap: 10}}>
            <span style={{width: 8, height: 8, borderRadius: 4, background: C.magenta, boxShadow: `0 0 8px ${C.magenta}`}} />{c}</div>;
        })}
      </div>
      {/* lane */}
      <div style={{position: 'absolute', left: 520, right: 140, top: LANE + 56, height: 3, background: 'linear-gradient(90deg, transparent, rgba(255,46,126,0.6), transparent)'}} />
      {/* gate */}
      {[GX - 70, GX + 50].map((x, i) => (
        <div key={i} style={{position: 'absolute', left: x, top: 330, width: 26, height: 330, borderRadius: 8,
          background: 'linear-gradient(90deg, #2b303a, #7a8190 50%, #1c2027)', boxShadow: `0 0 24px rgba(255,46,126,0.45)`, border: '1px solid rgba(255,255,255,0.25)'}} />
      ))}
      <div style={{position: 'absolute', left: GX - 57, top: 300, width: 100, height: 40, borderRadius: 10, background: '#111', border: `2px solid ${C.magenta}`, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
        <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke={C.magenta} strokeWidth="2"><path d="M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5z" /></svg>
      </div>
      {/* barrier arm pivots at the left pillar */}
      <div style={{position: 'absolute', left: GX - 57, top: LANE - 70, width: 420, height: 30, transformOrigin: '0 50%', transform: `rotate(${-82 * lift}deg)`,
        borderRadius: 8, background: `repeating-linear-gradient(90deg, ${C.red} 0 40px, #f5f5f5 40px 80px)`, boxShadow: failed ? `0 0 40px ${C.red}` : '0 0 14px rgba(0,0,0,0.6)'}} />
      {/* PAY that passes */}
      <Token x={aX} label="PAY" color={C.green} o={prog(f, 22, 32)} sub={aX > GX + 100 ? 'all controls pass → PAY' : undefined} />
      {/* PAY that is blocked */}
      <Token x={bX} label={failed ? 'NOT_PAY' : 'PAY'} color={failed ? C.red : C.green} o={prog(f, 90, 100)} sub={failed ? 'a control fails → blocked' : undefined} />
      {/* rule: rejections are never reversed */}
      <div style={{position: 'absolute', left: 560, top: 760, display: 'flex', alignItems: 'center', gap: 22, opacity: prog(f, K.never - 6, K.never + 10)}}>
        <div style={{fontFamily: F.head, fontWeight: 700, fontSize: 30, color: C.white, padding: '8px 18px', borderRadius: 12, border: `2px solid ${C.red}`, background: `${C.red}22`}}>NOT_PAY</div>
        <div style={{fontFamily: F.head, fontSize: 34, color: C.dim}}>→</div>
        <div style={{fontFamily: F.head, fontWeight: 700, fontSize: 30, color: C.white, padding: '8px 18px', borderRadius: 12, border: `2px solid ${C.red}`, background: `${C.red}22`}}>NOT_PAY</div>
        <div style={{fontFamily: F.body, fontSize: 26, color: C.white}}>Code never turns a rejection into a payment.</div>
      </div>
      <div style={{position: 'absolute', left: 0, right: 0, top: 880, textAlign: 'center'}}>
        <Reveal at={K.tag} dur={20}><div style={{fontFamily: F.head, fontWeight: 700, fontSize: 56, color: C.white, letterSpacing: -1}}>
          AI intelligence. <span style={{color: C.magenta}}>Deterministic safety.</span></div></Reveal>
      </div>
      <Vignette />
    </AbsoluteFill>
  );
};
