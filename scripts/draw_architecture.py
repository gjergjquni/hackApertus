# Draws docs/img/architecture.svg (numbers measured on the 200 test invoices, see docs/HOW_IT_WORKS_AND_WHATS_NEXT.md)
W,H=1600,820
AP="#B4232A"; APL="#FBEAEA"; GR="#3D4A5C"; GRL="#EEF1F5"; INK="#1C2430"; MUTED="#5B6676"; LINE="#8A94A3"
o=[]
def box(x,y,w,h,fill,stroke,title,lines,tcol=INK,bold=True,r=14,sw=2):
    o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
    o.append(f'<text x="{x+w/2}" y="{y+34}" text-anchor="middle" font-size="21" font-weight="{700 if bold else 500}" fill="{tcol}">{title}</text>')
    for i,l in enumerate(lines):
        o.append(f'<text x="{x+w/2}" y="{y+64+i*24}" text-anchor="middle" font-size="16" fill="{MUTED}">{l}</text>')
def arrow(x1,y1,x2,y2,c=LINE,dash=False):
    d=' stroke-dasharray="6 5"' if dash else ''
    o.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{c}" stroke-width="2.5" marker-end="url(#a)"{d}/>')
o.append(f'<text x="60" y="64" font-size="32" font-weight="700" fill="{INK}">ELSINORE invoice auditor: Apertus reads every invoice and explains every decision</text>')
o.append(f'<text x="60" y="98" font-size="18" fill="{MUTED}">Open models only (PP-OCRv5, Apertus v1.5 70B, Apertus v1.5 8B + our LoRA). Code verifies Apertus and can only block a payment, never approve one.</text>')
# main flow
Y=200; BW=250; BH=150; G=55; X0=60
steps=[
 ("1  Read the page",["PDF text layer, or","PP-OCRv5 OCR (CPU)","+ payment QR code"],GRL,GR,INK),
 ("2  Extract fields",["Apertus v1.5 70B","fills the invoice form","(number, dates, IBAN...)"],APL,AP,AP),
 ("3  Verify &amp; correct",["~35 rules: check digits,","QR code, arithmetic,","label positions"],GRL,GR,INK),
 ("4  Case file",["facts from company DB:","vendor list, blacklist,","paid invoices"],GRL,GR,INK),
 ("5  Decide",["Apertus v1.5 8B","fine-tuned by us","7 questions + reason"],APL,AP,AP),
]
for i,(t,l,f,s,tc) in enumerate(steps):
    x=X0+i*(BW+G); box(x,Y,BW,BH,f,s,t,l,tcol=tc,sw=3 if s==AP else 2)
    if i: arrow(x-G+4,Y+BH/2,x-6,Y+BH/2)
# input
o.append(f'<text x="{X0}" y="{Y-22}" font-size="17" fill="{MUTED}">Invoice PDF (scan, photo or digital)</text>')
# output
ox=X0+5*(BW+G)-G+20
# guardrail + output below step 5
gx=X0+4*(BW+G); gy=Y+BH+70
box(gx,gy,BW,120,GRL,GR,"Guardrail",["code re-checks controls:","can block, never approve"])
arrow(gx+BW/2,Y+BH+4,gx+BW/2,gy-6)
box(gx,gy+180,BW,110,"#E9F5EC","#2E7D4F","PAY  or  HOLD",["+ field values","+ plain-language reason"],tcol="#2E7D4F")
arrow(gx+BW/2,gy+124,gx+BW/2,gy+174)
# facts band
fy=Y+BH+70; fw=X0+4*(BW+G)-G-X0
o.append(f'<rect x="{X0}" y="{fy}" width="{fw}" height="300" rx="14" fill="#FFFFFF" stroke="{LINE}" stroke-width="1.5"/>')
o.append(f'<text x="{X0+28}" y="{fy+42}" font-size="22" font-weight="700" fill="{INK}">How much of the answer comes from Apertus (200 test invoices, measured)</text>')
facts=[
 (AP,"Apertus 70B","94% of the 3,000 field values are exactly what it returned;"," the other 6% were changed by rules: mostly to a value printed on the invoice, or to empty when printed nowhere."),
 (AP,"Apertus 8B","answered the 7 questions with evidence and a reason on all 200; agreed with the code controls on 187;"," on the other 13 it said pay where a control failed, and the guardrail held them. It never held one the controls passed."),
 (GR,"Code","check digits, arithmetic, database lookups: exact, free and auditable;"," run on the fields Apertus extracted. In the final file, every hold has a failed control behind it."),
]
for i,(c,h,a,b) in enumerate(facts):
    yy=fy+90+i*72
    o.append(f'<circle cx="{X0+38}" cy="{yy-6}" r="9" fill="{c}"/>')
    o.append(f'<text x="{X0+60}" y="{yy}" font-size="19" font-weight="700" fill="{c}">{h}</text>')
    o.append(f'<text x="{X0+200}" y="{yy}" font-size="17" fill="{INK}">{a}</text>')
    o.append(f'<text x="{X0+200}" y="{yy+24}" font-size="17" fill="{MUTED}">{b}</text>')
svg=f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Helvetica, Arial, sans-serif">
<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{LINE}"/></marker></defs>
<rect width="{W}" height="{H}" fill="#FFFFFF"/>
{chr(10).join(o)}
</svg>'''
open("/home/user/hackApertus/docs/img/architecture.svg","w", encoding="utf-8").write(svg)
