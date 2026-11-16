"""공유 리포트 디자인 시스템 — "조용한 리서치 저널".

`build_journal_analysis_report.py`에서 처음 만들어 4개 리포트(매매일지 분석·
카탈로그 분석·S8 확률·S8 수익률 모델)에 이미 쓰이던 것을 공개 랜딩 페이지
(`publish_report.py`)와 일일 대시보드(`build_daily_best5_dashboard.py`)까지
확장하기 위해 별도 모듈로 뺐다.

토큰
    세리프(Noto Serif KR) 헤딩 + 산스(Noto Sans KR) 본문 + 모노(JetBrains Mono)
    숫자·코드. 따뜻한 오프화이트/딥네이비 다크의 단일 액센트(호박색), 전략군을
    가리키는 점 두 색(돌파=호박, 채널=틴). 라이트/다크는 `prefers-color-scheme`로
    자동 전환된다.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

FONTS = ("<link rel='preconnect' href='https://fonts.googleapis.com'>"
         "<link rel='preconnect' href='https://fonts.gstatic.com' crossorigin>"
         "<link rel='stylesheet' href='https://fonts.googleapis.com/css2?"
         "family=Noto+Serif+KR:wght@500;600;700&family=Noto+Sans+KR:wght@400;500;600;700&"
         "family=JetBrains+Mono:wght@400;500;600&display=swap'>")

CSS = """
:root{
  color-scheme:light dark;
  --bg:#eef1f6; --surface:#ffffff; --surface-2:#f5f7fb; --ink:#16213e; --mut:#5b6788; --line:#d9dee8;
  --accent:#a8531c; --accent-ink:#7a3c14; --channel:#166e63; --breakout:#a8531c;
  --pos:#1a7a4c; --neg:#b23b3b; --warn-bg:#fdf3df; --warn-line:#d9b667;
  --note-bg:#f2f6ff; --note-line:#c7d6f5;
  --serif:"Noto Serif KR",Georgia,serif; --sans:"Noto Sans KR",-apple-system,"Segoe UI",sans-serif;
  --mono:"JetBrains Mono","Noto Sans KR",monospace;
}
@media (prefers-color-scheme:dark){
  :root:not([data-theme="light"]){
    --bg:#0e1320; --surface:#171d2c; --surface-2:#1c2335; --ink:#e8ecf6; --mut:#94a1c2; --line:#2a3348;
    --accent:#e0904f; --accent-ink:#f0a86a; --channel:#4fb6a6; --breakout:#e0904f;
    --pos:#52d38b; --neg:#f5807f; --warn-bg:#2a2412; --warn-line:#5c4a1d;
    --note-bg:#182238; --note-line:#2d4470;
  }
}
:root[data-theme="dark"]{
  --bg:#0e1320; --surface:#171d2c; --surface-2:#1c2335; --ink:#e8ecf6; --mut:#94a1c2; --line:#2a3348;
  --accent:#e0904f; --accent-ink:#f0a86a; --channel:#4fb6a6; --breakout:#e0904f;
  --pos:#52d38b; --neg:#f5807f; --warn-bg:#2a2412; --warn-line:#5c4a1d;
  --note-bg:#182238; --note-line:#2d4470;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.7 var(--sans);-webkit-font-smoothing:antialiased}
a{color:var(--accent-ink)}
.page{max-width:1320px;margin:0 auto;padding:36px 20px 100px;display:grid;grid-template-columns:200px minmax(0,1fr);gap:44px}
@media (max-width:980px){.page{grid-template-columns:1fr}}
.page.narrow{display:block;max-width:1180px}
.toc{position:sticky;top:24px;align-self:start;font-size:12.5px;display:flex;flex-direction:column;gap:2px}
@media (max-width:980px){.toc{position:static;flex-direction:row;overflow-x:auto;gap:14px;padding-bottom:10px;border-bottom:1px solid var(--line);margin-bottom:8px}}
.toc a{color:var(--mut);text-decoration:none;padding:6px 8px;border-radius:6px;white-space:nowrap;border-left:2px solid transparent}
.toc a:hover{color:var(--ink);background:var(--surface)}
@media (min-width:981px){.toc a{border-left:2px solid var(--line)}}
main{min-width:0}
nav.top{display:flex;gap:4px;flex-wrap:wrap;margin-bottom:18px;font-size:12.5px}
nav.top a{color:var(--mut);text-decoration:none;padding:6px 10px;border-radius:7px;border:1px solid transparent}
nav.top a:hover{color:var(--ink);background:var(--surface);border-color:var(--line)}
.eyebrow{font:600 11.5px/1 var(--mono);letter-spacing:.14em;text-transform:uppercase;color:var(--accent-ink)}
h1{font:700 30px/1.25 var(--serif);letter-spacing:-.01em;margin:10px 0 8px;text-wrap:balance}
.dek{color:var(--mut);max-width:66ch;margin:0 0 22px}
.statbar{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:1px;background:var(--line);border:1px solid var(--line);border-radius:12px;overflow:hidden;margin-bottom:8px}
.stat{background:var(--surface);padding:14px 16px}
.stat b{display:block;font:600 20px/1.2 var(--mono);font-variant-numeric:tabular-nums}
.stat span{font-size:11.5px;color:var(--mut)}
h2{font:700 21px/1.3 var(--serif);margin:52px 0 14px;padding-top:20px;border-top:1px solid var(--line);scroll-margin-top:20px}
h2 small{font:400 13px var(--sans);color:var(--mut);margin-left:6px}
h3{font:600 14.5px/1.4 var(--sans);margin:26px 0 10px;color:var(--mut);display:flex;align-items:center;gap:8px}
p{margin:10px 0;max-width:74ch}
.mut{color:var(--mut)}
.hero-card{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:22px 24px 18px;margin-bottom:6px}
.findings{display:flex;flex-direction:column;gap:10px;margin:18px 0}
.key{background:var(--surface);border:1px solid var(--line);border-radius:11px;padding:14px 16px 14px 52px;position:relative}
.key .n{position:absolute;left:14px;top:14px;width:26px;height:26px;border-radius:50%;background:var(--surface-2);border:1px solid var(--line);
  display:flex;align-items:center;justify-content:center;font:600 12.5px var(--mono);color:var(--accent-ink)}
.key b{display:block;font:600 14.5px/1.4 var(--sans);margin-bottom:3px}
.warn{background:var(--warn-bg);border:1px solid var(--warn-line);border-radius:11px;padding:14px 18px;margin:14px 0}
.note{background:var(--note-bg);border:1px solid var(--note-line);border-radius:11px;padding:14px 18px;margin:14px 0}
.scroll{overflow-x:auto;border:1px solid var(--line);border-radius:11px;background:var(--surface);margin:12px 0}
table{border-collapse:collapse;width:100%;font-size:12.5px;white-space:nowrap}
th,td{padding:8px 12px;border-bottom:1px solid var(--line);text-align:right}
th{background:var(--surface-2);position:sticky;top:0;font:600 11.5px var(--sans);color:var(--mut);
  text-transform:uppercase;letter-spacing:.03em}
th:first-child,td:first-child,th:nth-child(2),td:nth-child(2){text-align:left}
tbody tr:last-child td{border-bottom:0}
tbody tr:hover{background:var(--surface-2)}
td.num,td.labelcell{font-family:var(--mono);font-variant-numeric:tabular-nums;font-size:12px}
td:first-child,td:nth-child(2){font-family:var(--sans)}
td.num.pos{color:var(--pos)}
td.num.neg{color:var(--neg)}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:7px;flex:none}
.dot.breakout{background:var(--breakout)}
.dot.channel{background:var(--channel)}
.legend{display:flex;gap:18px;font-size:12.5px;color:var(--mut);margin:2px 0 16px}
.legend span{display:flex;align-items:center}
ul{margin:10px 0 10px 0;padding:0;list-style:none;display:flex;flex-direction:column;gap:10px}
li{padding-left:18px;position:relative;max-width:74ch}
li::before{content:"–";position:absolute;left:0;color:var(--mut)}
code{background:var(--surface-2);border:1px solid var(--line);padding:1px 6px;border-radius:5px;font:12px var(--mono)}
footer{margin-top:50px;padding-top:16px;border-top:1px solid var(--line);color:var(--mut);font-size:12px}
.price-pct{color:var(--mut);font-size:11px}
.dup{display:inline-block;background:var(--surface-2);color:var(--accent-ink);border:1px solid var(--line);
  border-radius:999px;padding:1px 7px;font-size:10px;font-weight:600;margin-left:5px}
.sort-col button{border:0;background:transparent;padding:0;color:inherit;font:inherit;font-weight:600;cursor:pointer}
.sort-col button:hover,.sort-col button:focus{color:var(--accent-ink)}
.sort-col span{display:inline-block;min-width:12px;color:var(--mut)}
details.guide{background:var(--surface);border:1px solid var(--line);border-radius:11px;padding:10px 18px;margin:14px 0}
details.guide summary{cursor:pointer;font-weight:600;color:var(--mut);padding:4px 0}
details.guide p{font-size:13px}
.pulse{display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--pos);margin-right:6px;
  box-shadow:0 0 0 3px color-mix(in srgb,var(--pos) 22%,transparent)}
.card-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px;margin:14px 0 8px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:16px 18px;
  display:flex;flex-direction:column;height:100%;text-decoration:none;color:inherit;
  transition:border-color .15s ease,transform .15s ease}
.card:hover{border-color:var(--accent);transform:translateY(-1px)}
.card h3{margin:0 0 6px;color:var(--accent-ink);font:600 14.5px/1.4 var(--sans)}
.card p{margin:0 0 10px;font-size:12.5px;color:var(--ink);max-width:none}
.card .meta{margin-top:auto;font-size:11px;color:var(--mut);font-variant-numeric:tabular-nums}
.btn{display:inline-flex;align-items:center;gap:6px;background:var(--accent);color:#fff;
  text-decoration:none;padding:9px 16px;border-radius:8px;font:600 13px var(--sans);white-space:nowrap}
.btn:hover{background:var(--accent-ink)}
"""


TRADE_STATUS_CSS = '''
.trade-state{display:inline-flex;align-items:center;gap:4px;padding:4px 9px;border:1px solid var(--line);border-radius:999px;font-size:12px;font-weight:750;line-height:1.4;white-space:nowrap}
.trade-state.exit-profit{color:var(--pos);background:color-mix(in srgb,var(--pos) 14%,var(--surface));border-color:color-mix(in srgb,var(--pos) 45%,var(--line))}
.trade-state.exit-loss{color:var(--neg);background:color-mix(in srgb,var(--neg) 14%,var(--surface));border-color:color-mix(in srgb,var(--neg) 45%,var(--line))}
.trade-state.exit-flat,.trade-state.holding{color:var(--muted);background:color-mix(in srgb,var(--muted) 10%,var(--surface))}
'''


def esc(x) -> str:
    return str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def dot(family: str) -> str:
    cls = "breakout" if family == "돌파" else "channel"
    return f"<i class='dot {cls}'></i>"


def tbl(df: pd.DataFrame) -> str:
    head = "".join(f"<th>{esc(c)}</th>" for c in df.columns)
    rows = []
    for r in df.itertuples(index=False):
        cells = []
        for v in r:
            klass = ""
            if isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool):
                sign = " pos" if v > 0 else (" neg" if v < 0 else "")
                klass = f" class='num{sign}'"
                v = f"{v:,.2f}" if isinstance(v, (float, np.floating)) else f"{v:,}"
            cells.append(f"<td{klass}>{esc(v)}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return (f"<div class='scroll'><table><thead><tr>{head}</tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></div>")
