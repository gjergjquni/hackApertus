import React from 'react';
import {AbsoluteFill, Img, staticFile, useCurrentFrame} from 'remotion';
import {C} from '../styles/theme';
import {rnd} from '../animation/ease';

/** Shared cinematic set: obsidian-to-navy gradient, magenta horizon, reflective floor,
 * volumetric light rays, an alpine ridge (cropped from the reference art) and drifting dust. */
export const Backdrop: React.FC<{mountain?: number; glow?: number; rays?: number; dust?: number; drift?: number}> = ({
  mountain = 0.55, glow = 1, rays = 1, dust = 1, drift = 1,
}) => {
  const f = useCurrentFrame();
  const px = -f * 0.08 * drift;
  return (
    <AbsoluteFill style={{background: `radial-gradient(120% 90% at 50% 10%, #0b1a24 0%, ${C.black} 55%, #05070a 100%)`, overflow: 'hidden'}}>
      {/* alpine ridge, top right */}
      <div style={{position: 'absolute', right: -60 + px, top: -40, width: 1100, height: 640, opacity: mountain,
        WebkitMaskImage: 'radial-gradient(60% 65% at 62% 40%, black 30%, transparent 75%)',
        maskImage: 'radial-gradient(60% 65% at 62% 40%, black 30%, transparent 75%)'}}>
        <Img src={staticFile('images/hero.webp')} style={{position: 'absolute', width: 1672 * 2.45, left: -1230 * 2.45 + 80, top: -30 * 2.45, filter: 'blur(1.2px) saturate(1.1)'}} />
      </div>
      {/* horizon glow */}
      <div style={{position: 'absolute', left: -200, right: -200, top: 640, height: 260, opacity: 0.55 * glow,
        background: `radial-gradient(50% 50% at 50% 50%, rgba(255,46,126,0.35), transparent 70%)`, filter: 'blur(20px)'}} />
      {/* floor */}
      <div style={{position: 'absolute', left: 0, right: 0, top: 760, bottom: 0,
        background: 'linear-gradient(180deg, rgba(255,46,126,0.07), rgba(6,34,46,0.25) 40%, rgba(0,0,0,0.6))'}} />
      <div style={{position: 'absolute', left: 0, right: 0, top: 760, height: 2, opacity: 0.35 * glow,
        background: 'linear-gradient(90deg, transparent, rgba(255,46,126,0.8), transparent)'}} />
      {/* volumetric rays */}
      {[0, 1, 2, 3].map((i) => (
        <div key={i} style={{position: 'absolute', left: -260 + i * 70, top: -300, width: 120 + i * 40, height: 1400,
          transform: `rotate(${-32 + i * 5 + Math.sin(f / 90 + i) * 1.5}deg)`, transformOrigin: 'top center',
          background: 'linear-gradient(180deg, rgba(255,220,240,0.16), rgba(255,46,126,0.04) 50%, transparent 80%)',
          filter: 'blur(28px)', opacity: rays * (0.5 + 0.2 * Math.sin(f / 50 + i * 2))}} />
      ))}
      {/* dust */}
      {Array.from({length: 46}).map((_, i) => {
        const x = (rnd(i) * 1920 + f * (0.2 + rnd(i + 9) * 0.5) * drift) % 1960 - 20;
        const y = rnd(i + 3) * 1080 - ((f * (0.1 + rnd(i + 5) * 0.25)) % 1080);
        const yy = ((y % 1080) + 1080) % 1080;
        const s = 1 + rnd(i + 7) * 2.6;
        return <div key={i} style={{position: 'absolute', left: x, top: yy, width: s, height: s, borderRadius: s,
          background: i % 3 ? 'rgba(255,170,205,0.7)' : 'rgba(255,255,255,0.8)', opacity: dust * (0.25 + rnd(i + 11) * 0.5),
          boxShadow: '0 0 6px rgba(255,46,126,0.8)'}} />;
      })}
    </AbsoluteFill>
  );
};

export const Vignette: React.FC<{strength?: number}> = ({strength = 1}) => (
  <AbsoluteFill style={{pointerEvents: 'none', background: `radial-gradient(85% 80% at 50% 48%, transparent 55%, rgba(0,0,0,${0.75 * strength}) 100%)`}} />
);
