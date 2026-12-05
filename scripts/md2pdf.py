# usage: md2pdf.py in.md out.pdf  (markdown -> styled HTML -> PDF via Chromium)
import sys, subprocess, pathlib, markdown
src, out = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
body = markdown.markdown(src.read_text(encoding="utf-8"), extensions=["tables", "fenced_code", "sane_lists"])
css = """@page{size:A4;margin:14mm 15mm}
body{font-family:Helvetica,Arial,sans-serif;font-size:9.6pt;line-height:1.38;color:#1c2430}
h1{font-size:17pt;margin:0 0 6px} h2{font-size:12.5pt;margin:14px 0 5px;border-bottom:1px solid #d5dae1;padding-bottom:2px}
h3{font-size:10.5pt;margin:10px 0 4px} p,li{margin:3px 0} ul{padding-left:18px;margin:3px 0}
table{border-collapse:collapse;width:100%;margin:5px 0;font-size:8.4pt} th,td{border:1px solid #d5dae1;padding:3px 5px;vertical-align:top;text-align:left}
th{background:#eef1f5} code{font-size:8.2pt;background:#f3f5f8;padding:0 2px;word-break:break-all} pre{background:#f3f5f8;padding:6px;font-size:8pt;white-space:pre-wrap}
img{max-width:100%} a{color:#1c4f8a;text-decoration:none}"""
html = src.with_suffix(".render.html")
html.write_text(f"<html><head><meta charset='utf-8'><base href='file://{src.parent}/'><style>{css}</style></head><body>{body}</body></html>", encoding="utf-8")
js = f"""const {{chromium}}=require('playwright');(async()=>{{const b=await chromium.launch();const p=await b.newPage();
await p.goto('file://{html}');await p.pdf({{path:'{out}',format:'A4',printBackground:true}});await b.close()}})()"""
subprocess.run(["node", "-e", js], check=True, cwd="/tmp")
html.unlink()
