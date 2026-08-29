"""결합 신호 실제 체결/포트폴리오 백테스트 HTML 보고서를 만든다."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
REPORTS = ROOT / "reports"


def f(v, digits=2):
    return "–" if pd.isna(v) else f"{v:.{digits}f}"


def main() -> None:
    manifest = pd.read_csv(RESULTS / "combination_backtest_manifest.csv")
    portfolio = pd.read_csv(RESULTS / "combination_backtest_summary.csv")
    portfolio = portfolio[portfolio["side"] == "above"].copy()
    labels = dict(zip(manifest["prefix"], manifest["combination"]))

    trade_rows = []
    for _, item in manifest.iterrows():
        summary = pd.read_csv(RESULTS / f"{item.prefix}_backtest_above_summary.csv")
        row = summary[summary["channel"] == "ALL"].iloc[0]
        trade_rows.append({"prefix": item.prefix, "label": item.combination, **row.to_dict()})
    trades = pd.DataFrame(trade_rows)

    trade_html = "".join(
        f"<tr class=\"{'base' if r.prefix == 'combo_baseline' else ''}\"><td>{r.label}</td>"
        f"<td>{int(r.n_trades):,}</td><td>{f(r.avg_return_pct)}</td><td>{f(r.median_return_pct)}</td>"
        f"<td>{f(r.win_rate_pct,1)}</td><td>{f(r.avg_holding_bars,1)}</td></tr>"
        for _, r in trades.iterrows()
    )

    portfolio_html = "".join(
        f"<tr class=\"{'base' if r.strategy == 'combo_baseline' else ''}\"><td>{labels[r.strategy]}</td>"
        f"<td>{r.policy}</td><td>{f(r.final_capital/100000)}</td><td>{f(r.cagr_pct,1)}</td>"
        f"<td>{f(r.max_dd_pct,1)}</td><td>{int(r.n_accepted):,}/{int(r.n_candidates):,}</td>"
        f"<td>{f(r.avg_concurrent_positions,1)}</td></tr>" for _, r in portfolio.iterrows()
    )

    best_trade = trades[trades.prefix != "combo_baseline"].sort_values("avg_return_pct", ascending=False).iloc[0]
    combo_port = portfolio[portfolio.strategy != "combo_baseline"]
    best_combo_port = combo_port.sort_values("cagr_pct", ascending=False).iloc[0]
    base_best = portfolio[portfolio.strategy == "combo_baseline"].sort_values("cagr_pct", ascending=False).iloc[0]
    html = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>선행지표 결합 신호 실제 백테스트</title>
<style>:root{{--bg:#fff;--fg:#171a1f;--muted:#626b76;--surface:#f5f7f9;--line:#d8dde4;--accent:#1769d2;--base:#fff6db}}@media(prefers-color-scheme:dark){{:root{{--bg:#101318;--fg:#e8ebef;--muted:#9ba5b2;--surface:#181d24;--line:#303842;--accent:#68a7ff;--base:#332b13}}}}*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font:15px/1.65 system-ui,"Noto Sans KR",sans-serif}}main{{max-width:1180px;margin:auto;padding:44px 20px 72px}}h1{{font-size:30px;margin:.3em 0}}h2{{margin-top:40px;border-top:1px solid var(--line);padding-top:24px}}.sub,.note{{color:var(--muted)}}.callout{{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:16px 18px}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;min-width:850px;font-size:13px}}th,td{{padding:9px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}}th:first-child,td:first-child{{text-align:left}}tr.base{{background:var(--base)}}a{{color:var(--accent)}}</style></head><body><main>
<a href="../index.html">← 리포트 목록</a><h1>선행지표 결합 신호 실제 백테스트</h1>
<p class="sub">2023~2026 RMSE×2.0 상단 이탈 · 다음날 시가 진입 · ATR×2 트레일링 · ATR×3 익절 · 최대 60봉</p>
<div class="callout"><b>결론:</b> 네 결합 모두 트레이드 평균수익률과 낙폭은 필터 없는 기준선보다 개선됐다. 가장 높은 트레이드 평균은 <b>{best_trade.label} {best_trade.avg_return_pct:.2f}%</b>였다. 다만 신호 감소로 평균 동시보유가 낮아져, 결합 중 최고 포트폴리오 CAGR은 <b>{labels[best_combo_port.strategy]} {best_combo_port.cagr_pct:.1f}%</b>로 기준선 최고 <b>{base_best.cagr_pct:.1f}%</b>보다 낮았다. 결합은 수익 극대화보다 신호 품질·낙폭 개선 필터에 가깝다.</div>
<h2>1. 트레이드 단위</h2><div class="scroll"><table><thead><tr><th>조건</th><th>거래수</th><th>평균수익률%</th><th>중앙값%</th><th>승률%</th><th>평균보유봉</th></tr></thead><tbody>{trade_html}</tbody></table></div>
<h2>2. 포트폴리오 단위</h2><div class="scroll"><table><thead><tr><th>조건</th><th>정책</th><th>최종배수</th><th>CAGR%</th><th>MDD%</th><th>채택/후보</th><th>평균동시보유</th></tr></thead><tbody>{portfolio_html}</tbody></table></div>
<h2>읽을 때 주의</h2><ul><li>거래비용·슬리피지는 0%인 gross 결과다.</li><li>포트폴리오 MDD는 일별 mark-to-market이 아니라 청산 시점 손익만 반영한 근사치다.</li><li>A/B는 종목당 5%·최대 20종목이며 B는 같은 날 신호강도 우선, C는 종목당 2%·슬롯 무제한이다.</li><li>결합 조건은 2016~2022년에 선택되고 2023년 이후에 고정됐지만, 미래 성과를 보장하지 않는다.</li></ul>
</main></body></html>"""
    REPORTS.mkdir(exist_ok=True)
    out = REPORTS / "combination_backtest.html"
    out.write_text(html, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
