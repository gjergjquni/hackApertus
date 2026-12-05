import {interpolate, spring, Easing} from 'remotion';

export const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
export const ease = Easing.bezier(0.22, 1, 0.36, 1);
export const easeInOut = Easing.bezier(0.65, 0, 0.35, 1);

/** 0→1 between frames a and b with a smooth ease-out. */
export const prog = (f: number, a: number, b: number, e = ease) =>
  interpolate(f, [a, b], [0, 1], {...clamp, easing: e});

/** Fade in at a..a+d, fade out at b-d..b. */
export const inOut = (f: number, a: number, b: number, d = 12) =>
  Math.min(prog(f, a, a + d), 1 - prog(f, b - d, b));

export const spr = (f: number, fps: number, delay = 0, damping = 14, mass = 0.8) =>
  spring({frame: f - delay, fps, config: {damping, mass, stiffness: 120}});

/** Deterministic pseudo random in [0,1). */
export const rnd = (seed: number) => {
  const x = Math.sin(seed * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
};
