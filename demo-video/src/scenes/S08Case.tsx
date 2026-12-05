import React from 'react';
import SYNC from '../data/sync.json';
const K = SYNC.case;
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {Backdrop, Vignette} from '../components/Backdrop';
import {Invoice} from '../components/Invoice';
import {Caption, Cross, glassStyle, Kicker, Path, Tick, Warn} from '../components/Primitives';
import {REAL_CASE as R} from '../data/content';
import {C, F} from '../styles/theme';
import {clamp, easeInOut, prog} from '../animation/ease';

export const HOLD_AT = K.hold; // frame of the HOLD stamp; mirrored by tools/sound.py
const INV = {x: 100, y: 205, s: 0.84};
const NAME_AT = K.name, UID_AT = K.uid - 10, IBAN_AT = K.iban - 9;

const Panel: React.FC<{title: string; y: number; p: number; children: React.ReactNode}> = ({title, y, p, children}) => (
  <div style={{position: 'absolute', left: 1010, top: y, width: 800, ...glassStyle(), padding: '20px 28px', opacity: p, transform: `translateX(${(1 - p) * 40}px)`}}>
    <div style={{fontFamily: F.head, fontWeight: 700, fontSize: 28, color: C.white, marginBottom: 12}}>{title}</div>{children}
  </div>
);
const Line: React.FC<{p: number; ok: boolean; label: React.ReactNode; result: string}> = ({p, ok, label, result}) => (
  <div style={{display: 'flex', alignItems: 'center', gap: 14, height: 46, opacity: 0.25 + 0.75 * Math.min(1, p * 3)}}>
    {ok ? <Tick size={30} p={p} /> : <Cross size={30} p={p} />}
    <div style={{flex: 1, fontFamily: F.body, fontSize: 21, color: C.white}}>{label}</div>
    <div style={{fontFamily: F.body, fontWeight: 700, fontSize: 21, color: ok ? C.green : C.red, opacity: p}}>{result}</div>
  </div>
);
const Finding: React.FC<{text: string; p: number}> = ({text, p}) => (
  <div style={{display: 'inline-flex', alignItems: 'center', gap: 12, marginTop: 12, padding: '10px 18px', borderRadius: 12, background: `${C.red}26`, border: `2px solid ${C.red}`,
    fontFamily: F.mono, fontWeight: 700, fontSize: 22, color: C.white, opacity: p, transform: `scale(${0.9 + p * 0.1})`, boxShadow: `0 0 ${p * 24}px ${C.red}88`}}><Warn size={26} />{text}</div>
);

export const S08Case: React.FC = () => {
  const f = useCurrentFrame();
  const dim = prog(f, HOLD_AT - 32, HOLD_AT - 6) * (1 - prog(f, HOLD_AT, HOLD_AT + 30)) ;
  const stamp = prog(f, HOLD_AT - 6, HOLD_AT, (t) => t * t);
  const shake = f >= HOLD_AT && f < HOLD_AT + 14 ? Math.sin((f - HOLD_AT) * 2.6) * (14 - (f - HOLD_AT)) : 0;
  const after = prog(f, HOLD_AT + 16, HOLD_AT + 36);
  const hl = {
    supplier: {color: C.green, p: prog(f, NAME_AT, NAME_AT + 12)},
    uid: {color: C.red, p: prog(f, UID_AT, UID_AT + 12)},
    iban: {color: C.red, p: prog(f, IBAN_AT, IBAN_AT + 12)},
  };
  const ix = (x: number) => INV.x + x * INV.s, iy = (y: number) => INV.y + y * INV.s;
  return (
    <AbsoluteFill style={{overflow: 'hidden', transform: `translate(${shake}px, ${shake * 0.5}px)`}}>
      <Backdrop mountain={0.35} />
      <div style={{position: 'absolute', left: 100, top: 60, display: 'flex', alignItems: 'baseline', gap: 26}}>
        <Kicker color={C.white}>Real test case</Kicker>
        <div style={{fontFamily: F.mono, fontSize: 30, color: C.magenta}}>{R.id}</div>
      </div>
      <div style={{position: 'absolute', left: 100, top: 110, fontFamily: F.head, fontWeight: 700, fontSize: 52, color: C.white, opacity: prog(f, 6, 24)}}>A legitimate-looking supplier.</div>
      <div style={{position: 'absolute', left: INV.x, top: INV.y, transformOrigin: '0 0', transform: `scale(${INV.s})`, opacity: prog(f, 0, 20)}}>
        <Invoice d={R} swiss={false} qr={false} highlight={hl} />
      </div>
      <Caption style={{position: 'absolute', left: INV.x, top: INV.y + 860 * INV.s + 12, width: 560, fontSize: 16}}>
        Reconstructed from the pipeline's extracted fields · line items abstracted · original PDF not stored in the repository</Caption>
      <svg width={1920} height={1080} style={{position: 'absolute'}}>
        <Path d={`M ${ix(360)} ${iy(250)} C 820 ${iy(250)}, 880 330, 1010 330`} p={prog(f, UID_AT + 6, UID_AT + 28, easeInOut) * (1 - after)} color={C.red} />
        <Path d={`M ${ix(420)} ${iy(650)} C 840 ${iy(650)}, 880 650, 1010 650`} p={prog(f, IBAN_AT + 6, IBAN_AT + 28, easeInOut) * (1 - after)} color={C.red} />
      </svg>
      <Panel title="Vendor registry" y={225} p={prog(f, 70, 90) * (1 - after)}>
        <Line p={prog(f, NAME_AT + 6, NAME_AT + 18)} ok label={<span>Name <b>{R.supplier}</b></span>} result="matches a vendor" />
        <Line p={prog(f, UID_AT + 24, UID_AT + 36)} ok={false} label={<span>UID <span style={{fontFamily: F.mono}}>{R.uid}</span></span>} result="not registered" />
        <Finding text="UNKNOWN_VENDOR" p={prog(f, UID_AT + 34, UID_AT + 46)} />
      </Panel>
      <Panel title="Bank accounts" y={560} p={prog(f, IBAN_AT - 10, IBAN_AT + 8) * (1 - after)}>
        <Line p={prog(f, IBAN_AT + 24, IBAN_AT + 36)} ok={false} label={<span style={{fontFamily: F.mono, fontSize: 19}}>{R.iban}</span>} result="another vendor's" />
        <Finding text="IBAN_BELONGS_TO_OTHER_VENDOR" p={prog(f, IBAN_AT + 34, IBAN_AT + 46)} />
      </Panel>
      {/* the pause before the verdict */}
      <AbsoluteFill style={{background: `rgba(0,0,0,${dim * 0.55})`}} />
      {/* HOLD */}
      {f >= HOLD_AT - 6 && (
        <div style={{position: 'absolute', left: 1410, top: 470, transform: `translate(-50%,-50%) rotate(-9deg) scale(${interpolate(stamp, [0, 1], [2.6, 1])}) translateY(${-after * 205}px) scale(${1 - after * 0.25})`, opacity: stamp}}>
          <div style={{fontFamily: F.head, fontWeight: 700, fontSize: 190, color: C.red, letterSpacing: 6, padding: '0 50px', border: `12px solid ${C.red}`, borderRadius: 30,
            background: 'rgba(40,6,10,0.75)', textShadow: '0 0 40px rgba(239,68,68,0.7)', boxShadow: '0 0 80px rgba(239,68,68,0.55)', lineHeight: 1.15}}>HOLD</div>
          <div style={{textAlign: 'center', fontFamily: F.mono, fontSize: 26, color: C.white, marginTop: 10}}>final decision: not_pay</div>
        </div>
      )}
      {/* explanation a clerk can act on */}
      <div style={{position: 'absolute', left: 1010, top: 560, width: 800, ...glassStyle(true), padding: '22px 30px', opacity: after, transform: `translateY(${(1 - after) * 30}px)`}}>
        <div style={{fontFamily: F.mono, fontSize: 18, color: '#ff8cb7'}}>Auditor reason for the clerk · Apertus 8B + LoRA</div>
        <div style={{fontFamily: F.body, fontStyle: 'italic', fontSize: 25, lineHeight: 1.4, color: C.white, marginTop: 8}}>“{R.reason}”</div>
        <div style={{marginTop: 14, fontFamily: F.body, fontSize: 20, color: C.dim}}>Code checks: <span style={{fontFamily: F.mono, color: C.white}}>UNKNOWN_VENDOR · IBAN_BELONGS_TO_OTHER_VENDOR</span></div>
      </div>
      <div style={{position: 'absolute', left: 1010, width: 800, top: 905, fontFamily: F.head, fontSize: 30, lineHeight: 1.3, color: C.white, opacity: after}}>
        Held: the UID is not registered, and the IBAN belongs to <span style={{color: C.magenta}}>another vendor.</span></div>
      <Vignette />
    </AbsoluteFill>
  );
};
