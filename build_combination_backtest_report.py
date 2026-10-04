"""결합 신호 실제 체결/포트폴리오 백테스트 HTML 보고서를 만든다."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from report_design import CSS, FONTS

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
REPORTS = ROOT / "reports"


def f(v, digits=2):
    return "–" if pd.isna(v) else f"{v:.{digits}f}"


def main() -> None:
    manifest = pd.read_csv(RESULTS / "combination_backtest_manifest.csv")
    portfolio = pd.read_csv(RESULTS / "combination_backtest_fair_summary.csv")
    portfolio = portfolio[portfolio["n_candidates"] > 0].copy()
    labels = dict(zip(manifest["prefix"], manifest["combination"]))

    trade_rows = []
    for _, item in manifest.iterrows():
        sides = ("below", "above") if item.prefix == "combo_baseline" else ("above",)
        for side in sides:
            summary = pd.read_csv(RESULTS / f"{item.prefix}_backtest_{side}_summary.csv")
            row = summary[summary["channel"] == "ALL"].iloc[0]
            label = f"기준선 {side}" if item.prefix == "combo_baseline" else item.combination
            trade_rows.append({"prefix": item.prefix, "side": side, "label": label, **row.to_dict()})
    trades = pd.DataFrame(trade_rows)

    trade_html = "".join(
        f"<tr class=\"{'base' if r.prefix == 'combo_baseline' else ''}\"><td>{r.label}</td>"
        f"<td>{int(r.n_trades):,}</td><td>{f(r.avg_return_pct)}</td><td>{f(r.median_return_pct)}</td>"
        f"<td>{f(r.win_rate_pct,1)}</td><td>{f(r.avg_holding_bars,1)}</td></tr>"
        for _, r in trades.iterrows()
    )

    portfolio_html = "".join(
        f"<tr class=\"{'base' if r.strategy == 'combo_baseline' else ''}\"><td>{('기준선 '+r.side) if r.strategy == 'combo_baseline' else labels[r.strategy]}</td>"
        f"<td>{r.policy}</td><td>{f(r.final_capital/100000)}</td><td>{f(r.cagr_pct,1)}</td>"
        f"<td>{f(r.max_dd_pct,1)}</td><td>{int(r.n_accepted):,}/{int(r.n_candidates):,}</td>"
        f"<td>{f(r.avg_concurrent_positions,1)}</td></tr>" for _, r in portfolio.iterrows()
    )

    best_trade = trades[trades.prefix != "combo_baseline"].sort_values("avg_return_pct", ascending=False).iloc[0]
    combo_port = portfolio[portfolio.strategy != "combo_baseline"]
    best_combo_port = combo_port.sort_values("cagr_pct", ascending=False).iloc[0]
    base_above = portfolio[(portfolio.strategy == "combo_baseline") & (portfolio.side == "above")].sort_values("cagr_pct", ascending=False).iloc[0]
    base_below = portfolio[(portfolio.strategy == "combo_baseline") & (portfolio.side == "below")].sort_values("cagr_pct", ascending=False).iloc[0]
    html = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>채널·선행지표 결합 백테스트</title>
{FONTS}<style>{CSS}
tr.base{{background:var(--warn-bg)}}
</style></head><body><div class="page narrow"><main>
<nav class="top"><a href="../index.html">리포트 목록</a></nav>
<span class="eyebrow">Combination Backtest</span>
<h1>채널과 선행지표 결합 동일 조건 백테스트</h1>
<p class="dek">2023~2026 · RMSE×2.0 · 다음날 시가 진입 · 종목당 동시 1포지션 · 비용 0%</p>
<div class="note"><b>결론:</b> 하단 반등 기준선 최고 CAGR은 <b>{base_below.cagr_pct:.1f}%</b>, 상단 지속 기준선은 <b>{base_above.cagr_pct:.1f}%</b>였다. 상단 결합 중 최고는 <b>{labels[best_combo_port.strategy]} {best_combo_port.cagr_pct:.1f}%</b>로 상단 기준선보다 낮았다. 네 결합은 트레이드당 품질과 MDD는 개선했지만 신호 감소로 전체 복리수익은 낮아졌다. 기존 보고서의 20%대 수치는 방향이 다른 하단 반등 전략이며, 동일 조건에서도 강한 성과가 유지됐다.</div>
<h2>1. 트레이드 단위</h2><div class="scroll"><table><thead><tr><th>조건</th><th>거래수</th><th>평균수익률%</th><th>중앙값%</th><th>승률%</th><th>평균보유봉</th></tr></thead><tbody>{trade_html}</tbody></table></div>
<h2>2. 포트폴리오 단위</h2><div class="scroll"><table><thead><tr><th>조건</th><th>정책</th><th>최종배수</th><th>CAGR%</th><th>MDD%</th><th>채택/후보</th><th>평균동시보유</th></tr></thead><tbody>{portfolio_html}</tbody></table></div>
<h2>읽을 때 주의</h2><ul><li>below는 채널 복귀 또는 60봉 청산, above는 ATR×2 트레일링+ATR×3 익절이다. 방향 특성 때문에 청산 규칙은 다르다.</li><li>거래비용·슬리피지는 0%인 gross 결과다.</li><li>포트폴리오 MDD는 일별 mark-to-market이 아니라 청산 시점 손익만 반영한 근사치다.</li><li>모든 정책에서 한 종목은 동시에 한 포지션만 허용했다. A/B는 종목당 5%·최대 20종목이며 B는 같은 날 신호강도 우선, C는 종목당 2%·슬롯 무제한이다.</li><li>결합 조건은 2016~2022년에 선택되고 2023년 이후에 고정됐지만, 미래 성과를 보장하지 않는다.</li></ul>
</main></div></body></html>"""
    REPORTS.mkdir(exist_ok=True)
    out = REPORTS / "combination_backtest.html"
    out.write_text(html, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
