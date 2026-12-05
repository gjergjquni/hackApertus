import React from 'react';
import SYNC from '../data/sync.json';
const K = SYNC.verify;
import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {Backdrop, Vignette} from '../components/Backdrop';
import {Caption, glassStyle, Kicker, Path, Reveal, Tick} from '../components/Primitives';
import {ILLUSTRATIVE as D} from '../data/content';
import {C, F} from '../styles/theme';
import {easeInOut, prog} from '../animation/ease';

export const CHECK_T0 = 34, CHECK_DT = 16; // mirrored by tools/sound.py
const CHECKS = [
  {k: 'issuer.name', v: D.supplier, rule: 'printed on the page'},
  {k: 'issuer.uid', v: D.uid, rule: 'UID check digit · mod 11'},
  {k: 'payment.iban', v: 'CH44 3199 …', rule: 'IBAN check digit · mod 97'},
  {k: 'payment.iban', v: 'CH44 3199 …', rule: 'matches QR-bill payload'},
  {k: 'total', v: 'CHF 1,081.00', rule: 'printed on the page'},
];
const DBS = ['Vendor registry', 'Bank accounts', 'Blacklist', 'Payment history'];
const SECTIONS = ['A · Printed on invoice', 'B · Check digits', 'C · Vendor master', 'D · Blacklist hits', 'E · Payment history', 'F · Arithmetic'];
export const DB_T0 = 186;

const Cyl: React.FC<{label: string; p: number; glow: number}> = ({label, p, glow}) => (
  <div style={{width: 170, opacity: p, transform: `translateY(${(1 - p) * -40}px)`, textAlign: 'center'}}>
    <svg width={110} height={120} viewBox="0 0 110 120" style={{filter: `drop-shadow(0 0 ${10 + glow * 20}px rgba(255,46,126,${0.4 + glow * 0.4}))`}}>
      <defs><linearGradient id="cy" x1="0" x2="1"><stop offset="0" stopColor="#2a2f38" /><stop offset="0.5" stopColor="#4a505c" /><stop offset="1" stopColor="#1b1f26" /></linearGradient></defs>
      <path d="M8 18 v84 a47 14 0 0 0 94 0 v-84" fill="url(#cy)" stroke="rgba(255,255,255,0.3)" />
      <ellipse cx="55" cy="18" rx="47" ry="14" fill="#5b6270" stroke="rgba(255,255,255,0.4)" />
      {[46, 74].map((y) => <path key={y} d={`M8 ${y} a47 14 0 0 0 94 0`} fill="none" stroke={C.magenta} strokeWidth="3" opacity={0.6 + glow * 0.4} />)}
    </svg>
    <div style={{fontFamily: F.body, fontWeight: 600, fontSize: 21, color: C.white, marginTop: 6}}>{label}</div>
  </div>
);

export const S05Verify: React.FC = () => {
  const f = useCurrentFrame();
  const eq = (i: number) => prog(f, 120 + i * 12, 134 + i * 12);
  const folder = prog(f, 200, 226);
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <Backdrop mountain={0.3} />
      <div style={{position: 'absolute', left: 110, top: 64}}>
        <Kicker>Step 2 · Verify + build evidence</Kicker>
        <Reveal at={K.title} dur={20} style={{marginTop: 10}}>
          <div style={{fontFamily: F.head, fontWeight: 700, fontSize: 62, color: C.white, letterSpacing: -1}}>35 deterministic grounding rules</div>
        </Reveal>
      </div>
      {/* field-by-field grounding */}
      <div style={{position: 'absolute', left: 110, top: 250, width: 820, padding: '24px 28px', ...glassStyle(), opacity: prog(f, 14, 30)}}>
        {CHECKS.map((c, i) => {
          const t = CHECK_T0 + i * CHECK_DT;
          const p = prog(f, t - 10, t);
          return (
            <div key={i} style={{display: 'flex', alignItems: 'center', height: 62, borderBottom: i < CHECKS.length - 1 ? '1px solid rgba(255,255,255,0.08)' : 'none', opacity: 0.25 + p * 0.75}}>
              <div style={{width: 200, fontFamily: F.mono, fontSize: 20, color: '#ff8cb7'}}>{c.k}</div>
              <div style={{width: 230, fontFamily: F.mono, fontSize: 20, color: C.white, whiteSpace: 'nowrap'}}>{c.v}</div>
              <div style={{flex: 1, fontFamily: F.body, fontSize: 20, color: C.dim, whiteSpace: 'nowrap'}}>{c.rule}</div>
              <Tick size={34} p={prog(f, t, t + 10)} />
            </div>
          );
        })}
        <div style={{marginTop: 14, fontFamily: F.body, fontSize: 20, color: C.white, opacity: prog(f, 118, 132)}}>
          Not printed → <span style={{fontFamily: F.mono, color: '#ff8cb7'}}>null</span>. Never invented, never silently corrected.</div>
      </div>
      {/* arithmetic */}
      <div style={{position: 'absolute', left: 110, top: 770, width: 820, height: 130, ...glassStyle(), display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 18,
        fontFamily: F.mono, fontSize: 27, color: C.white, whiteSpace: 'nowrap', opacity: prog(f, 112, 126)}}>
        <span style={{opacity: eq(0)}}>CHF 1,000.00</span>
        <span style={{opacity: eq(1), color: C.magenta}}>+</span>
        <span style={{opacity: eq(1)}}>CHF 81.00 <span style={{fontSize: 20, color: C.dim}}>VAT</span></span>
        <span style={{opacity: eq(2), color: C.magenta}}>=</span>
        <span style={{opacity: eq(2), padding: '6px 14px', borderRadius: 10, border: `2px solid ${C.green}`, boxShadow: `0 0 ${eq(3) * 24}px ${C.green}`}}>CHF 1,081.00</span>
        <Tick size={40} p={eq(3)} />
      </div>
      <Caption style={{position: 'absolute', left: 116, top: 912, opacity: prog(f, 150, 165)}}>Illustrative example · 8.1% of 1,000.00 = 81.00</Caption>
      {/* company records → evidence case file */}
      <div style={{position: 'absolute', left: 1010, top: 250, width: 800, display: 'flex', justifyContent: 'space-between'}}>
        {DBS.map((d, i) => <Cyl key={d} label={d} p={prog(f, DB_T0 + i * 8, DB_T0 + 18 + i * 8)} glow={prog(f, 226 + i * 14, 236 + i * 14) * (1 - prog(f, 250 + i * 14, 280 + i * 14))} />)}
      </div>
      <svg width={1920} height={1080} style={{position: 'absolute', left: 0, top: 0}}>
        {DBS.map((_, i) => {
          const x = 1010 + 85 + i * 210;
          return <Path key={i} d={`M ${x} 430 C ${x} 520, 1410 500, 1410 585`} p={prog(f, 222 + i * 14, 246 + i * 14, easeInOut)} width={2.5} />;
        })}
      </svg>
      <div style={{position: 'absolute', left: 1080, top: 590, width: 660, ...glassStyle(true), padding: '24px 30px', opacity: folder, transform: `scale(${0.9 + folder * 0.1})`}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 14, fontFamily: F.head, fontWeight: 700, fontSize: 34, color: C.white}}>
          <svg width="40" height="34" viewBox="0 0 24 20"><path d="M1 3a2 2 0 0 1 2-2h6l2 2h10a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2z" fill="rgba(255,46,126,0.25)" stroke={C.magenta} strokeWidth="1.5" /></svg>
          Evidence case file</div>
        <div style={{marginTop: 14, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px 18px'}}>
          {SECTIONS.map((s, i) => {
            const p = prog(f, 214 + i * 13, 226 + i * 13);
            return <div key={s} style={{display: 'flex', alignItems: 'center', gap: 10, fontFamily: F.body, fontSize: 19, color: C.white, whiteSpace: 'nowrap', opacity: 0.2 + p * 0.8}}><Tick size={24} p={p} />{s}</div>;
          })}
        </div>
      </div>
      <div style={{position: 'absolute', left: 1080, top: 900, width: 660, textAlign: 'center', fontFamily: F.head, fontSize: 28, color: C.white, opacity: prog(f, 300, 318)}}>
        Evidence, <span style={{color: C.magenta}}>not a verdict.</span></div>
      <Vignette />
    </AbsoluteFill>
  );
};
