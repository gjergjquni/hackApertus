import React from 'react';
import {useCurrentFrame} from 'remotion';
import {C, F} from '../styles/theme';
import {glassStyle, MountainIcon} from './Primitives';
import {prog} from '../animation/ease';

export const STAGES = [
  {t: 'Read page', s: 'text layer · PP-OCRv5 · QR', ai: false, icon: 'doc'},
  {t: 'Extract', s: 'Apertus v1.5 70B', ai: true, icon: 'mtn'},
  {t: 'Verify', s: '35 grounding rules', ai: false, icon: 'check'},
  {t: 'Case file', s: 'company records', ai: false, icon: 'db'},
  {t: 'Audit', s: 'Apertus v1.5 8B + LoRA', ai: true, icon: 'mtn'},
  {t: 'Guardrail', s: '14 payment controls', ai: false, icon: 'shield'},
  {t: 'PAY / NOT_PAY', s: 'with a reason', ai: false, icon: 'out'},
];
const NW = 250, NH = 230, GAP = 80;
export const ARCH_W = STAGES.length * NW + (STAGES.length - 1) * GAP;

const Icon: React.FC<{k: string}> = ({k}) => {
  const s = {width: 64, height: 64, viewBox: '0 0 24 24', fill: 'none', stroke: '#fff', strokeWidth: 1.5, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const};
  if (k === 'mtn') return <MountainIcon size={96} />;
  if (k === 'doc') return <svg {...s}><path d="M6 2h9l4 4v16H6z" /><path d="M9 9h7M9 13h7M9 17h4" stroke={C.magenta} /><path d="M3 5V3h2M21 19v2h-2M3 19v2h2M21 5V3h-2" stroke={C.magenta} /></svg>;
  if (k === 'check') return <svg {...s}><path d="M4 6h3M4 12h3M4 18h3" /><path d="M10 6l1.5 1.5L14 5M10 12l1.5 1.5L14 11M10 18l1.5 1.5L14 17" stroke={C.green} /><path d="M17 6h3M17 12h3M17 18h3" /></svg>;
  if (k === 'db') return <svg {...s}><ellipse cx="12" cy="5" rx="7" ry="2.5" /><path d="M5 5v14c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5V5" /><path d="M5 12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5" stroke={C.magenta} /></svg>;
  if (k === 'shield') return <svg {...s}><path d="M12 2l8 3v6c0 5-3.5 9-8 11-4.5-2-8-6-8-11V5z" /><path d="M10 9l-2 2.5 2 2.5M14 9l2 2.5-2 2.5" stroke={C.magenta} /></svg>;
  return <svg {...s}><rect x="3" y="4" width="18" height="7" rx="2" stroke={C.red} /><rect x="3" y="13" width="18" height="7" rx="2" stroke={C.green} /></svg>;
};

/** The six-stage pipeline plus outcome, laid out on one line. `appear` staggers the nodes in,
 * `token` (0..STAGES.length-1) moves an invoice along the energy path. */
export const Architecture: React.FC<{appear: number; token?: number; glowStage?: number}> = ({appear, token = -1, glowStage = -1}) => {
  const f = useCurrentFrame();
  const y = NH / 2;
  return (
    <div style={{position: 'relative', width: ARCH_W, height: NH + 90}}>
      <svg width={ARCH_W} height={NH} style={{position: 'absolute', left: 0, top: 0, overflow: 'visible'}}>
        <line x1={NW / 2} y1={y} x2={ARCH_W - NW / 2} y2={y} stroke={C.magenta} strokeWidth={10} opacity={0.15 * appear} />
        <line x1={NW / 2} y1={y} x2={NW / 2 + (ARCH_W - NW) * appear} y2={y} stroke={C.magenta} strokeWidth={3} />
        {Array.from({length: 18}).map((_, i) => {
          const px = ((f * 6 + i * 140) % (ARCH_W - NW)) + NW / 2;
          return px < NW / 2 + (ARCH_W - NW) * appear ? <circle key={i} cx={px} cy={y} r={3} fill="#fff" opacity={0.8} /> : null;
        })}
      </svg>
      {STAGES.map((st, i) => {
        const p = prog(appear * 100, i * 11, i * 11 + 30);
        const glow = glowStage === i ? 1 : token >= 0 ? Math.max(0, 1 - Math.abs(token - i) * 1.4) : 0;
        return (
          <div key={st.t} style={{position: 'absolute', left: i * (NW + GAP), top: 0, width: NW, height: NH, opacity: p,
            transform: `translateY(${(1 - p) * 40}px) scale(${1 + glow * 0.06})`}}>
            <div style={{position: 'absolute', inset: 0, ...glassStyle(st.ai), borderRadius: 26,
              boxShadow: st.ai || glow > 0 ? `0 0 ${40 + glow * 60}px rgba(255,46,126,${0.35 + glow * 0.4}), inset 0 0 30px rgba(255,46,126,0.2)` : glassStyle().boxShadow}} />
            <div style={{position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 12}}>
              <Icon k={st.icon} />
              <div style={{fontFamily: F.head, fontSize: 32, fontWeight: 700, color: C.white}}>{st.t}</div>
            </div>
            <div style={{position: 'absolute', top: NH + 20, left: -20, right: -20, textAlign: 'center', fontFamily: F.body, fontWeight: 600, fontSize: 21,
              color: st.ai ? '#ff8cb7' : 'rgba(245,245,245,0.7)'}}>{st.s}</div>
          </div>
        );
      })}
      {token >= 0 && (() => {
        const x = NW / 2 + token * (NW + GAP);
        return <div style={{position: 'absolute', left: x - 26, top: y - 34 - 150, width: 52, height: 68, borderRadius: 4, background: 'linear-gradient(170deg,#fff,#e6e2e8)',
          boxShadow: '0 0 30px rgba(255,46,126,0.9), 0 10px 20px rgba(0,0,0,0.5)', transform: `translateY(${Math.sin(f / 8) * 4}px)`}}>
          {[0, 1, 2, 3].map((k) => <div key={k} style={{margin: '8px 8px 0', height: 4, background: '#999', borderRadius: 2, width: k === 0 ? 20 : 34}} />)}
        </div>;
      })()}
    </div>
  );
};
