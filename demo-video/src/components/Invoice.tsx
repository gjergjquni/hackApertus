import React from 'react';
import {C, F} from '../styles/theme';
import {QR} from './Primitives';

export type InvoiceData = {
  supplier: string; street: string; city: string; uid: string; number: string; issued: string; due: string;
  currency: string; iban: string; subtotal: string; vat?: string; total: string; reference?: string;
};
type Row = {id: string; x: number; y: number; w: number; h: number; text: string; size?: number; weight?: number; color?: string; mono?: boolean; align?: 'left' | 'right'};

export const W = 640, H = 860;

export const invoiceRows = (d: InvoiceData, swiss: boolean): Row[] => [
  {id: 'title', x: 48, y: 46, w: 300, h: 50, text: 'INVOICE', size: 44, weight: 800},
  {id: 'langs', x: 50, y: 98, w: 340, h: 20, text: swiss ? 'Rechnung · Facture · Fattura' : 'Facture', size: 15, color: '#666'},
  {id: 'supplier', x: 48, y: 160, w: 330, h: 26, text: d.supplier, size: 21, weight: 700},
  {id: 'street', x: 48, y: 190, w: 300, h: 20, text: d.street, size: 15, color: '#444'},
  {id: 'city', x: 48, y: 212, w: 300, h: 20, text: d.city, size: 15, color: '#444'},
  {id: 'uid', x: 48, y: 240, w: 300, h: 22, text: `UID ${d.uid}`, size: 15, color: '#333', mono: true},
  {id: 'number', x: 392, y: 160, w: 200, h: 22, text: `No. ${d.number}`, size: 16, weight: 600, align: 'right'},
  {id: 'issued', x: 392, y: 188, w: 200, h: 20, text: `Date ${d.issued}`, size: 15, color: '#444', align: 'right'},
  {id: 'due', x: 392, y: 212, w: 200, h: 20, text: `Due ${d.due}`, size: 15, color: '#444', align: 'right'},
  {id: 'l1', x: 48, y: 318, w: 544, h: 20, text: 'Services rendered', size: 15, color: '#333'},
  {id: 'l2', x: 48, y: 350, w: 544, h: 20, text: 'Materials', size: 15, color: '#333'},
  {id: 'l3', x: 48, y: 382, w: 544, h: 20, text: 'Delivery', size: 15, color: '#333'},
  {id: 'subtotal', x: 312, y: 440, w: 280, h: 22, text: `Subtotal   ${d.currency} ${d.subtotal}`, size: 16, align: 'right'},
  ...(d.vat ? [{id: 'vat', x: 312, y: 468, w: 280, h: 22, text: `VAT 8.1%   ${d.currency} ${d.vat}`, size: 16, align: 'right' as const}] : []),
  {id: 'total', x: 272, y: 504, w: 320, h: 34, text: `Total   ${d.currency} ${d.total}`, size: 24, weight: 800, align: 'right'},
  {id: 'iban', x: 48, y: 640, w: 360, h: 22, text: `IBAN ${d.iban}`, size: 15, mono: true, color: '#222'},
  ...(d.reference ? [{id: 'reference', x: 48, y: 668, w: 360, h: 20, text: `Ref ${d.reference}`, size: 13, mono: true, color: '#444'}] : []),
];

export type Highlight = Record<string, {color: string; p: number}>;

export const Invoice: React.FC<{d: InvoiceData; swiss?: boolean; highlight?: Highlight; ocr?: number; qr?: boolean; redact?: number; style?: React.CSSProperties}> = ({d, swiss = true, highlight = {}, ocr = -1, qr = true, style}) => {
  const rows = invoiceRows(d, swiss);
  return (
    <div style={{position: 'relative', width: W, height: H, borderRadius: 6, overflow: 'hidden',
      background: 'linear-gradient(165deg, #ffffff 0%, #f3f1f4 60%, #e7e3e8 100%)',
      boxShadow: '0 50px 120px rgba(0,0,0,0.65), 0 0 0 1px rgba(255,255,255,0.4)', fontFamily: F.body, color: '#111', ...style}}>
      {/* paper fibre */}
      <div style={{position: 'absolute', inset: 0, opacity: 0.35, background: 'repeating-linear-gradient(115deg, rgba(0,0,0,0.018) 0 2px, transparent 2px 5px)'}} />
      {swiss && <div style={{position: 'absolute', right: 48, top: 50, width: 46, height: 46, background: '#DA291C', borderRadius: 4}}>
        <div style={{position: 'absolute', left: 19, top: 9, width: 8, height: 28, background: '#fff'}} />
        <div style={{position: 'absolute', left: 9, top: 19, width: 28, height: 8, background: '#fff'}} /></div>}
      <div style={{position: 'absolute', left: 48, right: 48, top: 296, height: 1, background: '#ccc'}} />
      <div style={{position: 'absolute', left: 48, right: 48, top: 420, height: 1, background: '#ddd'}} />
      {['l1', 'l2', 'l3'].map((id, i) => (
        <div key={id} style={{position: 'absolute', right: 48, top: 318 + i * 32, fontSize: 15, color: '#333'}}>{['640.00', '290.00', '70.00'][i]}</div>
      ))}
      <div style={{position: 'absolute', left: 0, right: 0, top: 600, borderTop: '1.5px dashed #bbb'}} />
      <div style={{position: 'absolute', left: 48, top: 612, fontSize: 12, letterSpacing: 2, color: '#777', fontWeight: 600}}>{swiss ? 'PAYMENT PART · QR-BILL' : 'PAIEMENT'}</div>
      {qr && <div style={{position: 'absolute', right: 48, top: 626}}><QR size={170} swiss={swiss} /></div>}
      {rows.map((r) => {
        const hl = highlight[r.id];
        const seen = ocr >= 0 && r.y + r.h < ocr;
        return (
          <React.Fragment key={r.id}>
            {hl && <div style={{position: 'absolute', left: r.x - 8, top: r.y - 5, width: r.w + 16, height: r.h + 10, borderRadius: 6,
              background: `${hl.color}30`, border: `2px solid ${hl.color}`, opacity: hl.p, boxShadow: `0 0 18px ${hl.color}88`}} />}
            {seen && <div style={{position: 'absolute', left: r.x - 5, top: r.y - 4, width: r.w + 10, height: r.h + 8,
              border: `1.5px solid ${C.magenta}`, borderRadius: 3, background: 'rgba(255,46,126,0.06)'}} />}
            <div style={{position: 'absolute', left: r.x, top: r.y, width: r.w, height: r.h, fontSize: r.size ?? 16, fontWeight: r.weight ?? 400,
              color: r.color ?? '#111', fontFamily: r.mono ? F.mono : F.body, textAlign: r.align ?? 'left', whiteSpace: 'nowrap', lineHeight: `${r.h}px`}}>{r.text}</div>
          </React.Fragment>
        );
      })}
    </div>
  );
};

/** Small abstract document card used in crowds. */
export const MiniDoc: React.FC<{kind: number; w?: number}> = ({kind, w = 150}) => {
  const h = w * 1.35;
  const scan = kind % 3 === 1, photo = kind % 3 === 2;
  return (
    <div style={{width: w, height: h, borderRadius: 4, padding: w * 0.1, boxSizing: 'border-box',
      background: scan ? 'linear-gradient(170deg,#e9e6df,#cfcac0)' : photo ? 'linear-gradient(170deg,#f2eee9,#bdb7b0)' : 'linear-gradient(170deg,#fff,#ece9ee)',
      boxShadow: '0 20px 40px rgba(0,0,0,0.5)', filter: photo ? 'contrast(0.9)' : undefined, transform: photo ? 'skewY(-2deg)' : undefined}}>
      <div style={{height: w * 0.09, width: '55%', background: '#222', borderRadius: 2, marginBottom: w * 0.08}} />
      {Array.from({length: 7}).map((_, i) => (
        <div key={i} style={{height: w * 0.035, width: `${90 - ((i * 23) % 45)}%`, background: '#9a9a9a', borderRadius: 2, marginBottom: w * 0.05, opacity: 0.8}} />
      ))}
      <div style={{display: 'flex', justifyContent: 'space-between', marginTop: w * 0.06}}>
        <div style={{width: '40%', height: w * 0.06, background: '#333', borderRadius: 2}} />
        <div style={{width: w * 0.22, height: w * 0.22, background: 'repeating-conic-gradient(#222 0 25%, #fff 0 50%) 0 0/6px 6px'}} />
      </div>
    </div>
  );
};
