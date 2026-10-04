"""
build_current_signals_report.py
=================================
`screen_current_signals.py`가 만든 results/screen_current_<날짜>.csv를 읽어
reports/current_signals.html(GitHub Pages 발행용)을 렌더링한다.

below/above 탭 분리, 섹터·채널기준 필터, 행 클릭 시 이탈범위 게이지 + 전체
주가 차트(지연 로딩, `build_current_signals_charts.py`가 만든 종목별 JSON을
fetch)를 보여준다.

주의: 템플릿에 CSS/JS가 많아 f-string 대신 문자열 치환(플레이스홀더)을 쓴다
(중괄호 이스케이프 지옥을 피하려는 목적).

실행:
    python build_current_signals_report.py
"""

from __future__ import annotations

import sys
from html import escape
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import pandas as pd

RESULTS_DIR = Path(__file__).parent / "results"
OUT_PATH = Path(__file__).parent / "reports" / "current_signals.html"
EXTREME_THRESHOLD = 50.0  # |dev_pct| 이 이상이면 "극단" 배지


def latest_csv() -> Path:
    candidates = sorted(RESULTS_DIR.glob("screen_current_*.csv"))
    candidates = [c for c in candidates if not c.stem.endswith("_exceptions")]
    if not candidates:
        raise SystemExit("results/screen_current_*.csv가 없습니다. screen_current_signals.py를 먼저 실행하세요.")
    return candidates[-1]


def render_rows(df: pd.DataFrame) -> str:
    out = []
    for _, r in df.iterrows():
        extreme = abs(r["dev_pct"]) >= EXTREME_THRESHOLD
        badge = ' <span class="badge extreme">극단</span>' if extreme else ""
        dev_class = "up" if r["side"] == "above" else "down"
        ticker = escape(str(r["ticker"]))
        name = escape(str(r["name"]))
        sector = escape(str(r["sector"]))
        search_key = f"{ticker.lower()} {name.lower()} {sector.lower()}"
        out.append(
            '      <tr class="datarow"'
            f' data-search="{search_key}"'
            f' data-sector="{sector}"'
            f' data-channel="{escape(str(r["channel"]))}"'
            f' data-side="{escape(str(r["side"]))}"'
            f' data-ticker="{ticker}"'
            f' data-mult="{r["mult"]:.1f}"'
            f' data-close="{r["close"]:.4f}"'
            f' data-trend="{r["trend_price"]:.4f}"'
            f' data-band="{r["band_edge"]:.4f}"'
            f' data-dev="{r["dev_pct"]:.2f}"'
            '>\n'
            f'        <td><strong>{ticker}</strong>{badge}</td>\n'
            f'        <td>{name}</td>\n'
            f'        <td>{sector}</td>\n'
            f'        <td>{escape(str(r["channel"]))}×{r["mult"]:.1f}</td>\n'
            f'        <td class="{dev_class}">{r["dev_pct"]:+.2f}%</td>\n'
            f'        <td>{r["close"]:,.2f}</td>\n'
            f'        <td>{r["band_edge"]:,.2f}</td>\n'
            '      </tr>'
        )
    return "\n".join(out)


TEMPLATE = r"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>지금 채널을 벗어난 종목</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Serif+KR:wght@600;700&family=Noto+Sans+KR:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap">
<style>
  :root {
    --bg: #eef1f6; --surface: #ffffff; --surface-2: #f5f7fb; --border: #d9dee8;
    --text: #16213e; --muted: #5b6788; --accent: #a8531c; --accent-ink: #7a3c14;
    --up: #1a7a4c; --up-bg: #e6f4ea;
    --down: #b23b3b; --down-bg: #fbe9e9;
    --warn-bg: #fdf3df; --warn-border: #d9b667; --warn-text: #7a3c14;
    --serif: "Noto Serif KR", Georgia, serif; --sans: "Noto Sans KR", -apple-system, "Segoe UI", sans-serif;
    --mono: "JetBrains Mono", "Noto Sans KR", monospace;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg: #0e1320; --surface: #171d2c; --surface-2: #1c2335; --border: #2a3348;
      --text: #e8ecf6; --muted: #94a1c2; --accent: #e0904f; --accent-ink: #f0a86a;
      --up: #52d38b; --up-bg: #123320;
      --down: #f5807f; --down-bg: #3a1616;
      --warn-bg: #2a2412; --warn-border: #5c4a1d; --warn-text: #f0a86a;
    }
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 3rem 1.25rem 5rem;
    background: var(--bg); color: var(--text);
    font-family: var(--sans);
    line-height: 1.65;
  }
  .wrap { max-width: 1040px; margin: 0 auto; }
  a { color: var(--accent-ink); }
  .eyebrow { font: 600 11px/1 var(--mono); letter-spacing: .14em; text-transform: uppercase; color: var(--accent-ink); }
  .back { font-size: .88rem; color: var(--muted); text-decoration: none; }
  .back:hover { color: var(--accent-ink); }
  header { margin: 1rem 0 2.5rem; }
  header h1 { margin: .5rem 0 .4rem; font: 700 1.85rem/1.25 var(--serif); letter-spacing: -.01em; }
  header p.sub { margin: 0; color: var(--muted); font-size: 1.02rem; }
  header .meta { margin-top: .6rem; font-size: .82rem; color: var(--muted); }
  h2 { font-size: 1.1rem; margin: 0 0 .3rem; }
  p { margin: .7rem 0; }
  .note { font-size: .88rem; color: var(--muted); }
  .callout {
    background: var(--warn-bg); border: 1px solid var(--warn-border); color: var(--warn-text);
    border-radius: 10px; padding: .9rem 1.1rem; font-size: .9rem; margin: 1.2rem 0;
  }
  .stat-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: .8rem; margin: 1.2rem 0; }
  .tile { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: .9rem 1rem; }
  .tile .label { font-size: .78rem; color: var(--muted); }
  .tile .value { font: 600 1.3rem/1.2 var(--mono); margin-top: .2rem; font-variant-numeric: tabular-nums; }
  .tile .value.down { color: var(--down); }
  .tile .value.up { color: var(--up); }

  .tabs { display: flex; gap: .5rem; margin: 2rem 0 1rem; border-bottom: 1px solid var(--border); }
  .tab-btn {
    appearance: none; border: none; background: none; cursor: pointer;
    padding: .7rem 1.1rem; font-size: .95rem; font-weight: 600; color: var(--muted);
    border-bottom: 2px solid transparent; margin-bottom: -1px;
  }
  .tab-btn.active { color: var(--text); border-bottom-color: var(--accent); }
  .tab-btn .count { font-weight: 400; color: var(--muted); font-size: .85rem; }
  .tab-panel { display: none; }
  .tab-panel.active { display: block; }

  .filter-bar { display: flex; flex-wrap: wrap; gap: .7rem; align-items: center; margin: 1rem 0 1.2rem; }
  .filter-bar input[type=text], .filter-bar select {
    padding: .5rem .7rem; border-radius: 8px; border: 1px solid var(--border);
    background: var(--surface); color: var(--text); font-size: .88rem;
  }
  .filter-bar input[type=text] { min-width: 220px; }
  .chip-toggle { display: flex; gap: .35rem; }
  .chip-toggle label {
    font-size: .82rem; padding: .38rem .65rem; border-radius: 999px; border: 1px solid var(--border);
    background: var(--surface); cursor: pointer; user-select: none; color: var(--muted);
  }
  .chip-toggle input { display: none; }
  .chip-toggle input:checked + span { color: var(--text); }
  .chip-toggle label:has(input:checked) { border-color: var(--accent); background: var(--surface-2); }

  .table-scroll { overflow-x: auto; margin: 1rem 0 1.4rem; }
  table { width: 100%; min-width: 680px; border-collapse: collapse; font-size: .87rem; }
  th, td { padding: .5rem .6rem; border-bottom: 1px solid var(--border); text-align: right; }
  th:first-child, td:first-child, th:nth-child(2), td:nth-child(2), th:nth-child(3), td:nth-child(3) { text-align: left; }
  th { color: var(--muted); font-weight: 600; font-size: .78rem; }
  tbody tr.datarow { cursor: pointer; }
  tbody tr.datarow:hover { background: var(--surface); }
  tbody tr.datarow.selected { background: var(--surface-2); }
  td.up { color: var(--up); }
  td.down { color: var(--down); }
  .badge { font-size: .68rem; padding: .1rem .4rem; border-radius: 999px; margin-left: .3rem; white-space: nowrap; }
  .badge.extreme { background: var(--warn-bg); color: var(--warn-text); border: 1px solid var(--warn-border); }
  .empty-msg { color: var(--muted); font-size: .88rem; padding: 1.5rem 0; text-align: center; }

  .detail-panel {
    border: 1px solid var(--border); border-radius: 12px; padding: 1.2rem 1.3rem;
    margin: 0 0 1.5rem; background: var(--surface);
  }
  .detail-panel .placeholder { color: var(--muted); font-size: .9rem; text-align: center; padding: 1.5rem 0; }
  .detail-head { display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: .5rem; margin-bottom: .8rem; }
  .detail-head h3 { margin: 0; font-size: 1.15rem; }
  .detail-head .sub { font-size: .85rem; color: var(--muted); }
  .gauge-wrap { margin: .8rem 0 1.4rem; }
  .gauge-label { display: flex; justify-content: space-between; font-size: .76rem; color: var(--muted); margin-top: .3rem; }
  .chart-wrap { margin-top: 1rem; }
  .chart-wrap .chart-msg { font-size: .85rem; color: var(--muted); padding: 1rem 0; text-align: center; }
  .legend { display: flex; gap: 1rem; font-size: .78rem; color: var(--muted); margin-top: .5rem; flex-wrap: wrap; }
  .legend span { display: inline-flex; align-items: center; gap: .35rem; }
  .legend .swatch { width: 14px; height: 3px; display: inline-block; border-radius: 2px; }

  footer { margin-top: 3.5rem; font-size: .82rem; color: var(--muted); border-top: 1px solid var(--border); padding-top: 1.2rem; }
</style>
</head>
<body>
  <div class="wrap">
    <a class="back" href="../index.html">← 리포트 목록</a>
    <header>
      <div class="eyebrow">Current Signals</div>
      <h1>지금 채널을 벗어난 종목</h1>
      <p class="sub">RANSAC 로그채널(1년창 / 1개월마다 재적합)을 SP500 500종목에 다시 적합시켜, 가장 최근 거래일 기준으로 채널을 벗어난 종목만 모았다</p>
      <p class="meta">기준일 __AS_OF__ · <a href="window-grid-robustness.html">엣지 검증 리포트</a> 및 <a href="p1-p2-leading-indicators.html">선행지표 리포트</a>의 실전 적용 화면</p>
    </header>

    <div class="callout">
      <strong>below(하단이탈, 반등 베팅)</strong>는 백테스트에서 손절 없이 채널복귀를 기다리는
      전략이 승률 75.8%·평균 +1.16%로 가장 좋았다(추가 개선 시도가 전부 역효과였음).
      <strong>above(상단이탈, 지속 베팅)</strong>는 트레일링 스톱만으로는 약하고, 고정 익절
      (ATR×3.0)을 병행해야 개선된다는 게 검증됐다 — 아래 above 신호는 그 전제로 봐야 한다.
      <strong>이탈폭(dev_pct)이 __EXTREME_THRESHOLD__%를 넘는 "극단" 신호</strong>는 최근
      급격한 레짐 변화(단기 폭등 등)로 채널 자체가 아직 못 따라온 경우가 많아, 백테스트 표본
      대부분보다 훨씬 벗어난 값이다 — 이 구간의 과거 성과 통계는 상대적으로 부족하니 참고만 할 것.
    </div>

    <div class="stat-tiles">
      <div class="tile"><div class="label">below 신호 종목</div><div class="value down">__N_BELOW__</div></div>
      <div class="tile"><div class="label">above 신호 종목</div><div class="value up">__N_ABOVE__</div></div>
      <div class="tile"><div class="label">below 극단치(≥__EXTREME_THRESHOLD__%)</div><div class="value">__N_BELOW_EXTREME__</div></div>
      <div class="tile"><div class="label">above 극단치(≥__EXTREME_THRESHOLD__%)</div><div class="value">__N_ABOVE_EXTREME__</div></div>
    </div>

    <div class="tabs">
      <button class="tab-btn active" data-tab="below" onclick="switchTab('below')">below — 반등 베팅 <span class="count">(__N_BELOW__)</span></button>
      <button class="tab-btn" data-tab="above" onclick="switchTab('above')">above — 지속 베팅 <span class="count">(__N_ABOVE__)</span></button>
    </div>

    <div class="filter-bar">
      <input type="text" id="search" placeholder="티커/종목명/섹터 검색…" oninput="applyFilters()">
      <select id="sector-filter" onchange="applyFilters()">
        <option value="">전체 섹터</option>
__SECTOR_OPTIONS__
      </select>
      <div class="chip-toggle">
        <label><input type="checkbox" value="rmse" class="channel-filter" checked onchange="applyFilters()"><span>rmse</span></label>
        <label><input type="checkbox" value="atr" class="channel-filter" checked onchange="applyFilters()"><span>atr</span></label>
      </div>
      <label style="font-size:.82rem;color:var(--muted);display:flex;align-items:center;gap:.35rem;">
        <input type="checkbox" id="extreme-only" onchange="applyFilters()"> 극단치만
      </label>
    </div>

    <div id="detail-panel" class="detail-panel">
      <div class="placeholder">아래 표에서 종목 행을 클릭하면 이탈범위와 전체 주가 차트가 여기 표시됩니다.</div>
    </div>

    <div id="tab-below" class="tab-panel active">
      <p class="note">이탈폭 작은(채널에 가까운) 순으로 정렬. 채널 기준(rmse/atr)마다 종목당 가장 강한(mult 큰) 신호만 남김. 행을 클릭해보세요.</p>
      <div class="table-scroll">
        <table>
          <thead><tr><th>티커</th><th>종목명</th><th>섹터</th><th>채널×배수</th><th>이탈폭</th><th>현재가</th><th>밴드경계가</th></tr></thead>
          <tbody>
__BELOW_ROWS__
          </tbody>
        </table>
      </div>
      <div class="empty-msg" id="empty-below" style="display:none;">필터에 맞는 종목이 없습니다.</div>
    </div>

    <div id="tab-above" class="tab-panel">
      <p class="note">이탈폭 큰 순으로 정렬 — 위쪽일수록 "극단" 배지가 많다(레짐변화 급등주 위주이니 주의). 행을 클릭해보세요.</p>
      <div class="table-scroll">
        <table>
          <thead><tr><th>티커</th><th>종목명</th><th>섹터</th><th>채널×배수</th><th>이탈폭</th><th>현재가</th><th>밴드경계가</th></tr></thead>
          <tbody>
__ABOVE_ROWS__
          </tbody>
        </table>
      </div>
      <div class="empty-msg" id="empty-above" style="display:none;">필터에 맞는 종목이 없습니다.</div>
    </div>

    <footer>
      연구용 자료입니다. 투자 조언이 아닙니다. 과거 성과가 미래 수익을 보장하지 않습니다.
      거래비용/슬리피지 미반영 수치 기준의 백테스트 결론입니다.
    </footer>
  </div>

  <script>
    var chartCache = {};

    function switchTab(name) {
      document.querySelectorAll('.tab-btn').forEach(function (b) {
        b.classList.toggle('active', b.dataset.tab === name);
      });
      document.querySelectorAll('.tab-panel').forEach(function (p) {
        p.classList.toggle('active', p.id === 'tab-' + name);
      });
    }

    function applyFilters() {
      var q = document.getElementById('search').value.trim().toLowerCase();
      var sector = document.getElementById('sector-filter').value;
      var extremeOnly = document.getElementById('extreme-only').checked;
      var channels = Array.prototype.slice.call(document.querySelectorAll('.channel-filter:checked')).map(function (c) { return c.value; });

      ['below', 'above'].forEach(function (side) {
        var visible = 0;
        document.querySelectorAll('#tab-' + side + ' tbody tr.datarow').forEach(function (tr) {
          var hay = tr.getAttribute('data-search') || '';
          var okSearch = !q || hay.indexOf(q) !== -1;
          var okSector = !sector || tr.getAttribute('data-sector') === sector;
          var okChannel = channels.indexOf(tr.getAttribute('data-channel')) !== -1;
          var okExtreme = !extremeOnly || Math.abs(parseFloat(tr.getAttribute('data-dev'))) >= __EXTREME_THRESHOLD__;
          var show = okSearch && okSector && okChannel && okExtreme;
          tr.style.display = show ? '' : 'none';
          if (show) visible++;
        });
        var emptyMsg = document.getElementById('empty-' + side);
        if (emptyMsg) emptyMsg.style.display = visible === 0 ? 'block' : 'none';
      });
    }

    function fmt(n) {
      return n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    }

    function buildGaugeSvg(side, trend, band, close) {
      var lo = Math.min(trend, band, close), hi = Math.max(trend, band, close);
      var pad = (hi - lo) * 0.15 || hi * 0.02 || 1;
      lo -= pad; hi += pad;
      var W = 640, H = 70;
      function x(v) { return 10 + (v - lo) / (hi - lo) * (W - 20); }
      var color = side === 'above' ? 'var(--up)' : 'var(--down)';
      var svg = '<svg viewBox="0 0 ' + W + ' ' + H + '" width="100%" height="' + H + '" preserveAspectRatio="none" style="overflow:visible;">';
      svg += '<line x1="' + x(lo) + '" y1="40" x2="' + x(hi) + '" y2="40" stroke="var(--border)" stroke-width="2"/>';
      svg += '<line x1="' + x(trend) + '" y1="25" x2="' + x(trend) + '" y2="55" stroke="var(--muted)" stroke-width="2"/>';
      svg += '<text x="' + x(trend) + '" y="18" font-size="11" fill="var(--muted)" text-anchor="middle">추세선 ' + fmt(trend) + '</text>';
      svg += '<line x1="' + x(band) + '" y1="25" x2="' + x(band) + '" y2="55" stroke="var(--warn-text)" stroke-width="2" stroke-dasharray="4 2"/>';
      svg += '<text x="' + x(band) + '" y="68" font-size="11" fill="var(--warn-text)" text-anchor="middle">밴드경계 ' + fmt(band) + '</text>';
      svg += '<circle cx="' + x(close) + '" cy="40" r="6" fill="' + color + '"/>';
      svg += '<text x="' + x(close) + '" y="18" font-size="11" font-weight="700" fill="' + color + '" text-anchor="middle">현재가 ' + fmt(close) + '</text>';
      svg += '</svg>';
      return svg;
    }

    function buildLineChartSvg(dates, close, trendLog, base, mult, side) {
      var n = close.length;
      var upper = [], lower = [], trendPrice = [];
      for (var i = 0; i < n; i++) {
        if (trendLog[i] == null || base[i] == null) { upper.push(null); lower.push(null); trendPrice.push(null); continue; }
        trendPrice.push(Math.exp(trendLog[i]));
        upper.push(Math.exp(trendLog[i] + mult * base[i]));
        lower.push(Math.exp(trendLog[i] - mult * base[i]));
      }
      var allVals = close.concat(upper, lower, trendPrice).filter(function (v) { return v != null && isFinite(v) && v > 0; });
      var lo = Math.min.apply(null, allVals), hi = Math.max.apply(null, allVals);
      // 로그 스케일: 채널 자체가 log(가격) 기준으로 적합되므로(추세선 기울기·밴드 폭 전부
      // 로그공간 값), y축도 로그로 그려야 밴드 폭이 실제처럼(가격 구간과 무관하게 %로
      // 일정하게) 보인다. 선형 y축이면 고가 구간에서 밴드가 착시적으로 벌어져 보인다.
      var logLo = Math.log(lo), logHi = Math.log(hi);
      var pad = (logHi - logLo) * 0.06 || 0.05;
      logLo -= pad; logHi += pad;

      var W = 900, H = 280, ML = 55, MR = 10, MT = 10, MB = 24;
      function x(i) { return ML + i / (n - 1) * (W - ML - MR); }
      function y(v) { return MT + (1 - (Math.log(v) - logLo) / (logHi - logLo)) * (H - MT - MB); }

      function pathFor(arr) {
        var d = '', started = false;
        for (var i = 0; i < n; i++) {
          if (arr[i] == null || !isFinite(arr[i]) || arr[i] <= 0) { started = false; continue; }
          d += (started ? 'L' : 'M') + x(i).toFixed(1) + ',' + y(arr[i]).toFixed(1) + ' ';
          started = true;
        }
        return d;
      }

      var svg = '<svg viewBox="0 0 ' + W + ' ' + H + '" width="100%" height="' + H + '" preserveAspectRatio="none">';
      // y축 그리드 4줄 (로그공간에서 균등 분할 -> 눈금 값 자체는 지수적으로 커짐)
      for (var g = 0; g <= 4; g++) {
        var v = Math.exp(logLo + (logHi - logLo) * g / 4);
        var yy = y(v);
        svg += '<line x1="' + ML + '" y1="' + yy + '" x2="' + (W - MR) + '" y2="' + yy + '" stroke="var(--border)" stroke-width="1"/>';
        svg += '<text x="' + (ML - 6) + '" y="' + (yy + 3) + '" font-size="10" fill="var(--muted)" text-anchor="end">' + v.toFixed(v >= 100 ? 0 : 2) + '</text>';
      }
      svg += '<path d="' + pathFor(upper) + '" fill="none" stroke="var(--warn-text)" stroke-width="1.2" stroke-dasharray="4 3"/>';
      svg += '<path d="' + pathFor(lower) + '" fill="none" stroke="var(--warn-text)" stroke-width="1.2" stroke-dasharray="4 3"/>';
      svg += '<path d="' + pathFor(trendPrice) + '" fill="none" stroke="var(--muted)" stroke-width="1.4"/>';
      svg += '<path d="' + pathFor(close) + '" fill="none" stroke="' + (side === 'above' ? 'var(--up)' : 'var(--down)') + '" stroke-width="1.8"/>';
      svg += '<text x="' + ML + '" y="' + (H - 6) + '" font-size="10" fill="var(--muted)">' + dates[0] + '</text>';
      svg += '<text x="' + (W - MR) + '" y="' + (H - 6) + '" font-size="10" fill="var(--muted)" text-anchor="end">' + dates[n - 1] + '</text>';
      svg += '</svg>';
      return svg;
    }

    function showDetail(tr) {
      document.querySelectorAll('tr.datarow.selected').forEach(function (r) { r.classList.remove('selected'); });
      tr.classList.add('selected');

      var ticker = tr.getAttribute('data-ticker');
      var side = tr.getAttribute('data-side');
      var channel = tr.getAttribute('data-channel');
      var mult = parseFloat(tr.getAttribute('data-mult'));
      var close = parseFloat(tr.getAttribute('data-close'));
      var trend = parseFloat(tr.getAttribute('data-trend'));
      var band = parseFloat(tr.getAttribute('data-band'));
      var dev = parseFloat(tr.getAttribute('data-dev'));

      var panel = document.getElementById('detail-panel');
      panel.innerHTML =
        '<div class="detail-head"><h3>' + ticker + '</h3>' +
        '<div class="sub">' + channel + '×' + mult.toFixed(1) + ' · 이탈폭 ' + (dev > 0 ? '+' : '') + dev.toFixed(2) + '%</div></div>' +
        '<div class="gauge-wrap">' + buildGaugeSvg(side, trend, band, close) + '</div>' +
        '<div class="chart-wrap" id="chart-' + ticker + '"><div class="chart-msg">주가 차트 불러오는 중…</div></div>';

      var chartHost = document.getElementById('chart-' + ticker);
      var render = function (data) {
        var base = channel === 'rmse' ? data.rmse : data.atr;
        chartHost.innerHTML = buildLineChartSvg(data.dates, data.close, data.trend_log, base, mult, side) +
          '<div class="legend">' +
          '<span><span class="swatch" style="background:' + (side === 'above' ? 'var(--up)' : 'var(--down)') + '"></span>종가</span>' +
          '<span><span class="swatch" style="background:var(--muted)"></span>추세선</span>' +
          '<span><span class="swatch" style="background:var(--warn-text);border-top:2px dashed var(--warn-text);height:0;"></span>채널 밴드(' + channel + '×' + mult.toFixed(1) + ')</span>' +
          '<span>· y축 로그 스케일(채널이 log가격 기준이라 밴드 폭이 %로 일정하게 보이도록)</span>' +
          '</div>';
      };

      if (chartCache[ticker]) {
        render(chartCache[ticker]);
        return;
      }
      fetch('../data/current_signals/' + ticker + '.json')
        .then(function (res) { if (!res.ok) throw new Error(res.status); return res.json(); })
        .then(function (data) { chartCache[ticker] = data; render(data); })
        .catch(function () {
          chartHost.innerHTML = '<div class="chart-msg">차트 데이터를 불러오지 못했습니다.</div>';
        });
    }

    document.querySelectorAll('tr.datarow').forEach(function (tr) {
      tr.addEventListener('click', function () { showDetail(tr); });
    });
  </script>
</body>
</html>
"""


def main() -> None:
    csv_path = latest_csv()
    df = pd.read_csv(csv_path)
    as_of = df["as_of_date"].iloc[0] if len(df) else "?"

    below = df[df["side"] == "below"].sort_values("dev_pct").reset_index(drop=True)
    above = df[df["side"] == "above"].sort_values("dev_pct", ascending=False).reset_index(drop=True)

    n_below_tickers = below["ticker"].nunique()
    n_above_tickers = above["ticker"].nunique()
    n_below_extreme = int((below["dev_pct"].abs() >= EXTREME_THRESHOLD).sum())
    n_above_extreme = int((above["dev_pct"].abs() >= EXTREME_THRESHOLD).sum())

    sectors = sorted(df["sector"].dropna().unique().tolist())
    sector_options = "\n".join(
        f'        <option value="{escape(s)}">{escape(s)}</option>' for s in sectors
    )

    html = (
        TEMPLATE
        .replace("__AS_OF__", escape(str(as_of)))
        .replace("__EXTREME_THRESHOLD__", f"{EXTREME_THRESHOLD:.0f}")
        .replace("__N_BELOW__", str(n_below_tickers))
        .replace("__N_ABOVE__", str(n_above_tickers))
        .replace("__N_BELOW_EXTREME__", str(n_below_extreme))
        .replace("__N_ABOVE_EXTREME__", str(n_above_extreme))
        .replace("__SECTOR_OPTIONS__", sector_options)
        .replace("__BELOW_ROWS__", render_rows(below))
        .replace("__ABOVE_ROWS__", render_rows(above))
    )

    OUT_PATH.parent.mkdir(exist_ok=True)
    OUT_PATH.write_text(html, encoding="utf-8")
    print(f"작성 완료: {OUT_PATH} ({OUT_PATH.stat().st_size/1024:.1f}KB), 소스: {csv_path.name}")
    print(f"below {len(below)}행({n_below_tickers}종목), above {len(above)}행({n_above_tickers}종목)")


if __name__ == "__main__":
    main()
