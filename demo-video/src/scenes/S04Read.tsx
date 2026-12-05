import React from 'react';
import SYNC from '../data/sync.json';
const K = SYNC.read;
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {Backdrop, Vignette} from '../components/Backdrop';
import {Invoice, invoiceRows} from '../components/Invoice';
import {Caption, Chip, glassStyle, Kicker, Module, Reveal} from '../components/Primitives';
import {ILLUSTRATIVE as D} from '../data/content';
import {C, F} from '../styles/theme';
import {clamp, easeInOut, prog, rnd} from '../animation/ease';

const INV = {x: 110, y: 230, s: 0.86};
const MOD = {x: 960, y: 560};
const JSON_X = 1270, JSON_Y = 300, LH = 52;
const FIELDS: {k: string; v: string; row: string}[] = [
  {k: 'issuer.name', v: `"${D.supplier}"`, row: 'supplier'},
  {k: 'number', v: `"${D.number}"`, row: 'number'},
  {k: 'issued_on', v: `"${D.issued}"`, row: 'issued'},
  {k: 'currency', v: `"${D.currency}"`, row: 'total'},
  {k: 'issuer.uid', v: `"${D.uid}"`, row: 'uid'},
  {k: 'payment.iban', v: `"${D.iban.replace(/ /g, '')}"`, row: 'iban'},
  {k: 'subtotal', v: '1000.00', row: 'subtotal'},
  {k: 'vat_amount', v: '81.00', row: 'vat'},
  {k: 'total', v: '1081.00', row: 'total'},
];
export const FIELD_T0 = K.title + 14, FIELD_DT = 14; // mirrored by tools/sound.py

export const S04Read: React.FC = () => {
  const f = useCurrentFrame();
  const rows = invoiceRows(D, true);
  const beam = interpolate(f, [14, 112], [-20, 880], {...clamp, easing: easeInOut});
  const mod = prog(f, 96, 130);
  const card = prog(f, 150, 175);
  const pulse = 0.5 + 0.5 * Math.sin(f / 6);
  const hl: Record<string, {color: string; p: number}> = {};
  FIELDS.forEach((fl, i) => { const t = FIELD_T0 + i * FIELD_DT; const p = prog(f, t, t + 6) * (1 - prog(f, t + 24, t + 40)); if (p > 0) hl[fl.row] = {color: C.magenta, p}; });
  return (
    <AbsoluteFill style={{overflow: 'hidden'}}>
      <Backdrop mountain={0.3} />
      <div style={{position: 'absolute', left: 110, top: 64}}>
        <Kicker>Step 1 · Read + extract</Kicker>
        <Reveal at={K.title} dur={20} style={{marginTop: 10}}>
          <div style={{fontFamily: F.head, fontWeight: 700, fontSize: 62, color: C.white, letterSpacing: -1}}>Apertus v1.5 70B</div>
        </Reveal>
        <Reveal at={K.title + 12} dur={20}>
          <div style={{fontFamily: F.body, fontSize: 30, color: C.dim}}>Unstructured documents <span style={{color: C.magenta}}>→</span> structured data</div>
        </Reveal>
      </div>
      <div style={{position: 'absolute', right: 100, top: 72, display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 12}}>
        {['Digital PDF → existing text layer', 'Scan or phone photo → PP-OCRv5', 'Swiss QR-bill · EPC/SEPA code decoded'].map((t, i) => {
          const c0 = [K.chip0, K.chip1, K.chip2][i] - 16; const p = prog(f, c0, c0 + 18);
          return <div key={t} style={{opacity: p * (1 - prog(f, 140, 155)), transform: `translateX(${(1 - p) * 40}px)`}}><Chip size={21} color={i === 2 ? C.white : C.magenta}>{t}</Chip></div>;
        })}
      </div>
      {/* the invoice, read by a scanning beam */}
      <div style={{position: 'absolute', left: INV.x, top: INV.y, transformOrigin: '0 0', transform: `scale(${INV.s})`, perspective: 1600}}>
        <div style={{transform: `rotateY(${interpolate(f, [0, 330], [12, 6])}deg)`, transformOrigin: 'left center', position: 'relative'}}>
          <Invoice d={D} ocr={beam} highlight={hl} />
          {f < 125 && <div style={{position: 'absolute', left: -30, right: -30, top: beam - 3, height: 6, background: '#fff',
            boxShadow: `0 0 30px 10px ${C.magenta}, 0 0 80px 30px rgba(255,46,126,0.4)`, opacity: prog(f, 12, 20) * (1 - prog(f, 112, 124))}} />}
          {/* QR-bill decode brackets */}
          {(() => { const p = prog(f, 98, 114); return <div style={{position: 'absolute', right: 34, top: 612, width: 198, height: 198, opacity: p * (1 - prog(f, 160, 175)),
            border: `3px solid ${C.magenta}`, borderRadius: 10, boxShadow: `0 0 26px ${C.magenta}`, transform: `scale(${1.2 - p * 0.2})`}}>
            <div style={{position: 'absolute', top: -46, right: 0, fontFamily: F.mono, fontSize: 20, color: C.white, background: C.magenta, padding: '4px 10px', borderRadius: 6}}>QR decoded</div></div>; })()}
        </div>
      </div>
      <Caption style={{position: 'absolute', left: INV.x, top: INV.y + 860 * INV.s + 18}}>Illustrative invoice</Caption>
      {/* text stream into the model */}
      {Array.from({length: 36}).map((_, i) => {
        const t0 = 112 + (i % 18) * 4 + Math.floor(i / 18) * 2;
        const p = prog(f, t0, t0 + 26, easeInOut);
        if (p <= 0 || p >= 1) return null;
        const sy = INV.y + 120 + rnd(i) * 600, ex = MOD.x - 120, ey = MOD.y + (rnd(i + 3) - 0.5) * 120;
        const x = interpolate(p, [0, 1], [INV.x + 560, ex]), y = interpolate(p, [0, 1], [sy, ey]) + Math.sin(p * Math.PI) * -40 * rnd(i + 8);
        return <div key={i} style={{position: 'absolute', left: x, top: y, width: 16 + rnd(i + 1) * 30, height: 7, borderRadius: 3, background: i % 4 ? '#ffd1e3' : C.magenta, opacity: Math.sin(p * Math.PI), boxShadow: `0 0 10px ${C.magenta}`}} />;
      })}
      {/* Apertus 70B */}
      <div style={{position: 'absolute', left: MOD.x - 165, top: MOD.y - 140, opacity: mod, transform: `scale(${0.85 + mod * 0.15})`}}>
        <Module title="Apertus 70B" sub="v1.5 · Reader" w={330} h={280} pulse={f > 120 && f < 300 ? pulse : 0.2} />
      </div>
      {/* JSON output */}
      <div style={{position: 'absolute', left: JSON_X - 40, top: JSON_Y - 70, width: 600, height: FIELDS.length * LH + 120, ...glassStyle(), opacity: card, transform: `translateX(${(1 - card) * 60}px)`}}>
        <div style={{position: 'absolute', left: 26, top: 16, fontFamily: F.mono, fontSize: 20, color: C.dim}}>invoice.json · strict schema</div>
        <div style={{position: 'absolute', left: 26, top: 46, fontFamily: F.mono, fontSize: 26, color: C.magenta}}>{'{'}</div>
        <div style={{position: 'absolute', left: 26, top: 48 + FIELDS.length * LH + 22, fontFamily: F.mono, fontSize: 26, color: C.magenta}}>{'}'}</div>
      </div>
      {FIELDS.map((fl, i) => {
        const t = FIELD_T0 + i * FIELD_DT;
        const row = rows.find((r) => r.id === fl.row)!;
        const sx = INV.x + (row.x + 20) * INV.s, sy = INV.y + row.y * INV.s;
        const ex = JSON_X + 10, ey = JSON_Y + i * LH;
        const a = prog(f, t, t + 10, easeInOut), b = prog(f, t + 10, t + 22, easeInOut);
        const x = b > 0 ? interpolate(b, [0, 1], [MOD.x, ex]) : interpolate(a, [0, 1], [sx, MOD.x]);
        const y = b > 0 ? interpolate(b, [0, 1], [MOD.y, ey]) : interpolate(a, [0, 1], [sy, MOD.y]);
        const landed = prog(f, t + 20, t + 26);
        return (
          <React.Fragment key={fl.k}>
            {a > 0 && landed < 1 && <div style={{position: 'absolute', left: x, top: y, width: 14, height: 14, borderRadius: 7, background: '#fff', boxShadow: `0 0 20px 6px ${C.magenta}`, transform: 'translate(-50%,-50%)'}} />}
            <div style={{position: 'absolute', left: ex, top: ey - 4, opacity: landed, transform: `translateX(${(1 - landed) * 16}px)`, fontFamily: F.mono, fontSize: 23, whiteSpace: 'nowrap'}}>
              <span style={{color: '#ff8cb7'}}>"{fl.k}"</span><span style={{color: C.dim}}>: </span><span style={{color: C.white}}>{fl.v}</span><span style={{color: C.dim}}>,</span>
            </div>
          </React.Fragment>
        );
      })}
      <Vignette />
    </AbsoluteFill>
  );
};
