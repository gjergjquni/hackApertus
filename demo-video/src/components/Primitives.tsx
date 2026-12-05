import React from 'react';
import {useCurrentFrame} from 'remotion';
import {C, F} from '../styles/theme';
import {prog, rnd} from '../animation/ease';

export const glassStyle = (accent = false): React.CSSProperties => ({
  background: accent
    ? 'linear-gradient(160deg, rgba(255,46,126,0.20), rgba(255,46,126,0.05) 45%, rgba(20,8,16,0.55))'
    : 'linear-gradient(160deg, rgba(255,255,255,0.10), rgba(255,255,255,0.03) 45%, rgba(8,11,16,0.6))',
  border: `1.5px solid ${accent ? 'rgba(255,46,126,0.75)' : C.glassBorder}`,
  boxShadow: accent
    ? '0 0 40px rgba(255,46,126,0.35), inset 0 0 30px rgba(255,46,126,0.18), 0 30px 60px rgba(0,0,0,0.55)'
    : 'inset 0 1px 0 rgba(255,255,255,0.18), 0 30px 60px rgba(0,0,0,0.5)',
  backdropFilter: 'blur(6px)',
  borderRadius: 22,
});

/** Text that rises out of a mask. */
export const Reveal: React.FC<{at: number; dur?: number; children: React.ReactNode; style?: React.CSSProperties; out?: number}> = ({at, dur = 18, children, style, out}) => {
  const f = useCurrentFrame();
  const p = prog(f, at, at + dur);
  const o = out !== undefined ? 1 - prog(f, out, out + 12) : 1;
  return (
    <div style={{overflow: 'hidden', padding: '0.06em 0 0.2em', ...style}}>
      <div style={{transform: `translateY(${(1 - p) * 110}%)`, opacity: Math.min(p * 1.4, 1) * o, filter: `blur(${(1 - p) * 6}px)`}}>{children}</div>
    </div>
  );
};

export const Kicker: React.FC<{children: React.ReactNode; color?: string}> = ({children, color = C.magenta}) => (
  <div style={{fontFamily: F.head, fontSize: 22, letterSpacing: 7, textTransform: 'uppercase', color, fontWeight: 500}}>{children}</div>
);

export const Slashes: React.FC<{h?: number}> = ({h = 60}) => (
  <svg width={h * 1.05} height={h} viewBox="0 0 42 40" style={{display: 'inline-block'}}>
    <polygon points="12,0 22,0 10,40 0,40" fill={C.magenta} />
    <polygon points="30,0 40,0 28,40 18,40" fill={C.magenta} />
  </svg>
);

export const Wordmark: React.FC<{size?: number}> = ({size = 150}) => (
  <div style={{display: 'flex', alignItems: 'center', gap: size * 0.18, fontFamily: F.head, fontWeight: 700, fontSize: size, color: C.white, letterSpacing: -size * 0.02, lineHeight: 1}}>
    <Slashes h={size * 0.72} />
    <span>Innovate<span style={{color: C.magenta}}>Z</span></span>
  </div>
);

export const Chip: React.FC<{children: React.ReactNode; color?: string; style?: React.CSSProperties; size?: number}> = ({children, color = C.magenta, style, size = 22}) => (
  <div style={{display: 'inline-flex', alignItems: 'center', gap: 10, padding: `${size * 0.4}px ${size * 0.8}px`, borderRadius: 999,
    border: `1.5px solid ${color}`, background: `${color}22`, color: C.white, fontFamily: F.body, fontWeight: 600, fontSize: size,
    boxShadow: `0 0 18px ${color}44`, whiteSpace: 'nowrap', ...style}}>{children}</div>
);

export const Tick: React.FC<{size?: number; color?: string; p?: number}> = ({size = 30, color = C.green, p = 1}) => (
  <svg width={size} height={size} viewBox="0 0 24 24">
    <rect x="1" y="1" width="22" height="22" rx="6" fill={`${color}22`} stroke={color} strokeWidth="1.6" opacity={Math.min(1, p * 2)} />
    <path d="M6 12.5l4 4 8-9" fill="none" stroke={color} strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"
      strokeDasharray="20" strokeDashoffset={20 * (1 - p)} />
  </svg>
);

export const Cross: React.FC<{size?: number; p?: number}> = ({size = 30, p = 1}) => (
  <svg width={size} height={size} viewBox="0 0 24 24">
    <rect x="1" y="1" width="22" height="22" rx="6" fill={`${C.red}22`} stroke={C.red} strokeWidth="1.6" opacity={Math.min(1, p * 2)} />
    <path d="M7 7l10 10M17 7L7 17" fill="none" stroke={C.red} strokeWidth="2.6" strokeLinecap="round" strokeDasharray="15" strokeDashoffset={15 * (1 - p)} />
  </svg>
);

export const Warn: React.FC<{size?: number; color?: string}> = ({size = 30, color = C.red}) => (
  <svg width={size} height={size} viewBox="0 0 24 24"><path d="M12 2.5L22.5 21h-21z" fill={`${color}22`} stroke={color} strokeWidth="1.8" strokeLinejoin="round" />
    <path d="M12 9v5.5M12 17.4v.2" stroke={color} strokeWidth="2.2" strokeLinecap="round" /></svg>
);

/** Deterministic QR-like pattern (purely decorative). */
export const QR: React.FC<{size?: number; seed?: number; swiss?: boolean}> = ({size = 120, seed = 3, swiss = true}) => {
  const n = 25, c = size / n;
  const finder = (x: number, y: number) => (
    <g key={`${x}${y}`}><rect x={x * c} y={y * c} width={7 * c} height={7 * c} fill="#111" />
      <rect x={(x + 1) * c} y={(y + 1) * c} width={5 * c} height={5 * c} fill="#fff" />
      <rect x={(x + 2) * c} y={(y + 2) * c} width={3 * c} height={3 * c} fill="#111" /></g>
  );
  const cells: React.ReactNode[] = [];
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const inF = (x < 8 && y < 8) || (x > n - 9 && y < 8) || (x < 8 && y > n - 9);
    if (!inF && rnd(x * 31 + y * 7 + seed) > 0.52) cells.push(<rect key={`${x}-${y}`} x={x * c} y={y * c} width={c} height={c} fill="#111" />);
  }
  return (
    <svg width={size} height={size} style={{background: '#fff'}}>
      {cells}{finder(0, 0)}{finder(n - 7, 0)}{finder(0, n - 7)}
      {swiss && <g><rect x={size / 2 - c * 2.6} y={size / 2 - c * 2.6} width={c * 5.2} height={c * 5.2} fill="#fff" />
        <rect x={size / 2 - c * 2.1} y={size / 2 - c * 2.1} width={c * 4.2} height={c * 4.2} fill="#111" />
        <rect x={size / 2 - c * 0.45} y={size / 2 - c * 1.5} width={c * 0.9} height={c * 3} fill="#fff" />
        <rect x={size / 2 - c * 1.5} y={size / 2 - c * 0.45} width={c * 3} height={c * 0.9} fill="#fff" /></g>}
    </svg>
  );
};

/** Animated SVG connector drawn from 0 to p. */
export const Path: React.FC<{d: string; p: number; color?: string; width?: number; glow?: boolean; dash?: boolean}> = ({d, p, color = C.magenta, width = 3, glow = true, dash}) => (
  <g>
    {glow && <path d={d} fill="none" stroke={color} strokeWidth={width * 4} opacity={0.18} pathLength={1} strokeDasharray="1" strokeDashoffset={1 - p} strokeLinecap="round" />}
    <path d={d} fill="none" stroke={color} strokeWidth={width} pathLength={1} strokeDasharray={dash ? '0.012 0.01' : '1'} strokeDashoffset={dash ? 0 : 1 - p}
      opacity={dash ? p : 1} strokeLinecap="round" />
  </g>
);

export const MountainIcon: React.FC<{size?: number; color?: string}> = ({size = 70, color = C.magenta}) => (
  <svg width={size} height={size * 0.55} viewBox="0 0 100 55"><path d="M2 53 L32 12 L44 28 L58 4 L98 53" fill="none" stroke={color} strokeWidth="4" strokeLinejoin="round" />
    <path d="M26 20 l6 -8 l5 7 M53 12 l5 -8 l6 9" fill="none" stroke="#fff" strokeWidth="3" strokeLinejoin="round" /></svg>
);

/** Glowing glass AI module. */
export const Module: React.FC<{title: string; sub?: string; w?: number; h?: number; pulse?: number; accent?: boolean; icon?: React.ReactNode; style?: React.CSSProperties}> = ({title, sub, w = 380, h = 300, pulse = 0, accent = true, icon, style}) => (
  <div style={{position: 'relative', width: w, height: h, ...style}}>
    <div style={{position: 'absolute', inset: 0, ...glassStyle(accent), borderRadius: 34,
      boxShadow: `0 0 ${60 + pulse * 70}px rgba(255,46,126,${0.35 + pulse * 0.35}), inset 0 0 ${40 + pulse * 30}px rgba(255,46,126,0.25), 0 40px 80px rgba(0,0,0,0.6)`}} />
    <div style={{position: 'absolute', inset: 14, borderRadius: 24, border: '1px solid rgba(255,255,255,0.12)',
      background: 'radial-gradient(80% 60% at 50% 100%, rgba(255,46,126,0.35), transparent 70%)'}} />
    <div style={{position: 'absolute', inset: 0, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 10}}>
      {icon ?? <MountainIcon size={w * 0.24} />}
      <div style={{fontFamily: F.head, fontWeight: 700, fontSize: w * 0.12, color: C.white, textAlign: 'center', lineHeight: 1.02, textShadow: '0 0 24px rgba(255,46,126,0.8)'}}>{title}</div>
      {sub && <div style={{fontFamily: F.body, fontWeight: 600, fontSize: w * 0.055, color: '#ffc2da', letterSpacing: 1}}>{sub}</div>}
    </div>
    {/* floor reflection */}
    <div style={{position: 'absolute', left: '8%', right: '8%', top: h + 10, height: 40, borderRadius: '50%',
      background: 'radial-gradient(50% 50% at 50% 50%, rgba(255,46,126,0.55), transparent 70%)', filter: 'blur(10px)', opacity: 0.6 + pulse * 0.4}} />
  </div>
);

export const Caption: React.FC<{children: React.ReactNode; style?: React.CSSProperties}> = ({children, style}) => (
  <div style={{fontFamily: F.body, fontSize: 18, color: 'rgba(245,245,245,0.55)', letterSpacing: 0.4, ...style}}>{children}</div>
);
