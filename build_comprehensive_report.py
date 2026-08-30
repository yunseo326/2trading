"""지금까지의 채널·보조지표·선택방식 실험을 한 HTML 보고서로 통합한다."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
REPORTS = ROOT / "reports"

STRATEGY_LABELS = {
    "channel": "RANSAC 채널",
    "bollinger": "볼린저",
    "channel_riskmgd": "RANSAC+위험관리",
    "bollinger_riskmgd": "볼린저+위험관리",
    "channel_bollinger_and": "RANSAC∩볼린저",
    "channel_bollinger_and_riskmgd": "RANSAC∩볼린저+위험관리",
}

DEFINITIONS = [
    ("RANSAC 채널", "ATR/RMSE × 1.5/2.0 rolling 이탈", "below 복귀/60봉 · above ATR×2 트레일"),
    ("볼린저", "20일 볼린저 ±1.5/2.0σ 이탈", "below 복귀/60봉 · above ATR×2 트레일"),
    ("RANSAC+위험관리", "RANSAC 채널", "below ATR×2 고정손절 추가 · above ATR×3 익절 추가"),
    ("볼린저+위험관리", "볼린저", "동일 위험관리 추가"),
    ("RANSAC∩볼린저", "같은 방향으로 두 채널 모두 이탈", "기본 방향별 청산"),
    ("RANSAC∩볼린저+위험관리", "AND 신호", "동일 위험관리 추가"),
    ("계절성+실적거리", "상단 이탈 + train 최우수 월 + 실적거리 상태", "ATR×2 트레일+ATR×3 익절"),
    ("전환선/기준선+실적거리", "상단 이탈 + 일목 TK/KJ 상태 + 실적거리", "동일"),
    ("일목구름+수평 S/R", "상단 이탈 + 구름 위치 + 저항선 거리", "동일"),
    ("수평 S/R+실적거리", "상단 이탈 + 저항선 거리 + 실적거리", "동일"),
    ("하단 접촉 대리", "RMSE×1.5 하단 첫 종가 통과, 초과 이탈 10% 이하", "채널 복귀/60봉"),
    ("하단 접촉+눌림목", "하단 접촉 + 120봉 피보나치 38.2~61.8%", "동일"),
    ("하단 접촉+더블바텀", "하단 접촉 + 룩어헤드 보정 확정 패턴", "동일"),
    ("상단 기존 돌파+더블탑", "RMSE×2.0 상단 돌파 + 확정 더블탑", "ATR×2 트레일+ATR×3 익절"),
]


def fmt(v, digits=1):
    return "–" if pd.isna(v) else f"{float(v):.{digits}f}"


def definition_rows() -> str:
    return "".join(
        f"<tr><td>{name}</td><td>{signal}</td><td>{exit_rule}</td></tr>"
        for name, signal, exit_rule in DEFINITIONS
    )


def full_period_rows() -> str:
    df = pd.read_csv(RESULTS / "portfolio_backtest_summary.csv")
    rows = []
    for (strategy, side), g in df.groupby(["strategy", "side"], sort=False):
        best = g.sort_values("cagr_pct", ascending=False).iloc[0]
        rows.append(
            f"<tr><td>{STRATEGY_LABELS[strategy]}</td><td>{side}</td><td>{best.policy}</td>"
            f"<td>{best.final_capital/100000:.2f}</td><td>{best.cagr_pct:.1f}</td>"
            f"<td>{best.max_dd_pct:.1f}</td><td>{int(best.n_accepted):,}/{int(best.n_candidates):,}</td></tr>"
        )
    return "".join(rows)


def fair_rows() -> str:
    df = pd.read_csv(RESULTS / "combination_backtest_fair_summary.csv")
    df = df[df.n_candidates > 0]
    labels = {
        "combo_baseline": "기준선",
        "combo1_season_earnings": "계절성+실적거리",
        "combo2_tenkan_earnings": "전환선/기준선+실적거리",
        "combo3_cloud_sr": "일목구름+수평 S/R",
        "combo4_sr_earnings": "수평 S/R+실적거리",
    }
    rows = []
    for (strategy, side), g in df.groupby(["strategy", "side"], sort=False):
        best = g.sort_values("cagr_pct", ascending=False).iloc[0]
        rows.append(
            f"<tr class=\"{'base' if strategy == 'combo_baseline' else ''}\"><td>{labels[strategy]}</td>"
            f"<td>{side}</td><td>{best.policy}</td><td>{best.final_capital/100000:.2f}</td>"
            f"<td>{best.cagr_pct:.1f}</td><td>{best.max_dd_pct:.1f}</td>"
            f"<td>{best.avg_concurrent_positions:.1f}</td></tr>"
        )
    return "".join(rows)


def feature_combo_rows() -> str:
    df = pd.read_csv(RESULTS / "feature_combinations_oos.csv")
    rows = []
    for _, r in df.iterrows():
        if pd.notna(r.uplift_ci_low):
            verdict = "통과" if bool(r.oos_robust) else "미통과"
            ci = f"[{r.uplift_ci_low:.2f}, {r.uplift_ci_high:.2f}]"
        else:
            verdict, ci = "탐색" , "–"
        rows.append(
            f"<tr class=\"{'good' if verdict == '통과' else ''}\"><td>{r.side}</td><td>{int(r['size'])}</td>"
            f"<td>{r.combination}</td><td>{int(r.train_n):,}</td><td>{r.train_uplift_pct:.2f}</td>"
            f"<td>{int(r.test_n):,}</td><td>{r.test_mean_pct:.2f}</td><td>{r.test_uplift_pct:.2f}</td>"
            f"<td>{r.test_win_rate_pct:.1f}</td><td>{ci}</td><td>{verdict}</td></tr>"
        )
    return "".join(rows)


def actual_combo_rows() -> str:
    df = pd.read_csv(RESULTS / "all_feature_combinations_best_summary.csv")
    rows = []
    for _, r in df.sort_values("cagr_pct", ascending=False).iterrows():
        rows.append(
            f"<tr class=\"{'good' if r.cagr_pct >= 20 else ''}\"><td>{r.side}</td><td>{int(r['size'])}</td>"
            f"<td>{r.combination}</td><td>{r.prior_verdict}</td><td>{int(r.n_trades):,}</td>"
            f"<td>{r.trade_win_rate_pct:.1f}</td><td>{r.trade_avg_return_pct:.2f}</td>"
            f"<td>{r.policy}</td><td>{int(r.n_accepted):,}</td><td>{r.final_capital/100000:.2f}</td>"
            f"<td>{r.cagr_pct:.1f}</td><td>{r.max_dd_pct:.1f}</td></tr>"
        )
    return "".join(rows)


def selection_rows() -> str:
    df = pd.read_csv(RESULTS / "below_selection_summary.csv").sort_values("cagr_pct", ascending=False)
    rows = []
    for _, r in df.iterrows():
        random_range = f"{r.cagr_p05:.1f}~{r.cagr_p95:.1f}" if pd.notna(r.cagr_p05) else "–"
        rows.append(
            f"<tr class=\"{'good' if r.method.startswith('실적발표 21') else ''}\"><td>{r.method}</td>"
            f"<td>{r.final_capital/100000:.2f}</td><td>{r.cagr_pct:.1f}</td><td>{r.max_dd_pct:.1f}</td>"
            f"<td>{int(r.n_accepted):,}</td><td>{random_range}</td></tr>"
        )
    return "".join(rows)


def touch_pattern_rows() -> str:
    trades = pd.read_csv(RESULTS / "channel_touch_pattern_trade_summary.csv")
    portfolios = pd.read_csv(RESULTS / "channel_touch_pattern_portfolio_summary.csv")
    best = (portfolios.sort_values("cagr_pct", ascending=False)
            .groupby("strategy", as_index=False).first())
    merged = trades.merge(best[["strategy", "policy", "n_accepted", "final_capital",
                                "cagr_pct", "max_dd_pct"]], on="strategy", how="left")
    rows = []
    for _, r in merged.sort_values("cagr_pct", ascending=False).iterrows():
        rows.append(
            f"<tr class=\"{'good' if r.strategy == 'below_touch' else ''}\"><td>{r.label}</td>"
            f"<td>{r.side}</td><td>{int(r.n_trades):,}</td><td>{r.win_rate_pct:.1f}</td>"
            f"<td>{r.avg_return_pct:.2f}</td><td>{r.policy}</td><td>{int(r.n_accepted):,}</td>"
            f"<td>{r.final_capital/100000:.2f}</td><td>{r.cagr_pct:.1f}</td><td>{r.max_dd_pct:.1f}</td></tr>"
        )
    return "".join(rows)


def top5_rows() -> str:
    df = pd.read_csv(RESULTS / "top5_channel_combinations_best_summary.csv")
    return "".join(
        f"<tr><td>{r.label}</td><td>{int(r.n_trades):,}</td><td>{r.trade_win_rate_pct:.1f}</td>"
        f"<td>{r.policy}</td><td>{int(r.n_accepted):,}</td><td>{r.final_capital/100000:.2f}</td>"
        f"<td>{r.cagr_pct:.1f}</td><td>{r.max_dd_pct:.1f}</td></tr>"
        for _, r in df.sort_values("cagr_pct", ascending=False).iterrows()
    )


def extended_rows() -> str:
    df = pd.read_csv(RESULTS / "extended_validation_policy_summary.csv")
    best = (df.sort_values("cagr_pct", ascending=False)
            .groupby(["strategy", "label", "cap"], as_index=False).first()
            .sort_values("cagr_pct", ascending=False))
    return "".join(
        f"<tr class=\"{'good' if r.cagr_pct >= 20 else ''}\"><td>{r.label}</td><td>{int(r.cap)}</td>"
        f"<td>{r.priority}</td><td>{int(r.n_trades):,}</td><td>{int(r.n_accepted):,}</td>"
        f"<td>{r.final_capital/100000:.2f}</td><td>{r.cagr_pct:.1f}</td><td>{r.max_dd_pct:.1f}</td></tr>"
        for _, r in best.iterrows()
    )


def period_rows() -> str:
    df = pd.read_csv(RESULTS / "extended_validation_period_summary.csv")
    return "".join(
        f"<tr><td>{r.label}</td><td>{int(r.cap)}</td><td>{r.period}</td><td>{int(r.n_accepted):,}</td>"
        f"<td>{r.cagr_pct:.1f}</td><td>{r.max_dd_pct:.1f}</td></tr>"
        for _, r in df.iterrows()
    )


def random_rows() -> str:
    df = pd.read_csv(RESULTS / "extended_validation_random_summary.csv")
    return "".join(
        f"<tr><td>{r.label}</td><td>{int(r.cap)}</td><td>{r.cagr_median:.1f}</td>"
        f"<td>{r.cagr_p05:.1f}~{r.cagr_p95:.1f}</td><td>{r.mdd_median:.1f}</td>"
        f"<td>{r.final_median/100000:.2f}</td></tr>" for _, r in df.iterrows()
    )


def main() -> None:
    html = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>추세 채널 연구 종합 보고서</title>
<style>:root{{--bg:#fff;--fg:#171a1f;--muted:#626b76;--surface:#f5f7f9;--line:#d8dde4;--accent:#1769d2;--good:#e7f5eb;--base:#fff6db}}@media(prefers-color-scheme:dark){{:root{{--bg:#101318;--fg:#e8ebef;--muted:#9ba5b2;--surface:#181d24;--line:#303842;--accent:#68a7ff;--good:#15351f;--base:#332b13}}}}*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font:15px/1.65 system-ui,"Noto Sans KR",sans-serif}}main{{max-width:1240px;margin:auto;padding:44px 20px 72px}}h1{{font-size:30px;margin:.3em 0}}h2{{margin-top:42px;border-top:1px solid var(--line);padding-top:25px}}h3{{margin-top:26px}}.sub,.note{{color:var(--muted)}}.callout{{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:14px 0}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;min-width:850px;font-size:13px}}th,td{{padding:9px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}}th:first-child,td:first-child{{text-align:left}}tr.good{{background:var(--good)}}tr.base{{background:var(--base)}}details{{background:var(--surface);padding:12px 15px;border-radius:8px}}a{{color:var(--accent)}}</style></head><body><main>
<a href="../index.html">← 리포트 목록</a><h1>추세 채널 연구 종합 보고서</h1><p class="sub">채널·볼린저·위험관리·선행지표 결합·패턴 조합·동일조건 백테스트·below 종목선택 방식 총정리</p>
<div class="callout"><b>현재 결론:</b> 장기 성과의 중심은 RMSE 채널 하단 이탈 후 평균회귀다. 동일 조건(2023~2026, 종목당 한 포지션)에서 RMSE×2.0 below 최고 CAGR은 26.1%, 더 안쪽 RMSE×1.5 하단 접촉 대리는 21.6%였다. 눌림목·더블패턴 필터는 MDD를 줄였지만 신호 감소로 CAGR을 높이지 못했다. below 선택방식 중 21~60일 실적거리 우선은 26.6%였으나 무작위 95% 범위 안이어서 확정 우위는 아니다.</div>

<h2>1. 지금까지 사용한 신호·조합과 매매조건</h2><div class="scroll"><table><thead><tr><th>전략/조합</th><th>신호 조건</th><th>청산 조건</th></tr></thead><tbody>{definition_rows()}</tbody></table></div>
<p class="note">공통: 롱온리, 신호 다음 거래일 시가 진입, 거래비용·슬리피지 0%. below는 하단 이탈 반등, above는 상단 이탈 지속 베팅.</p>

<h2>2. 전체기간 전략 비교</h2><p>약 2016~2026년, 여러 채널/배수를 합친 기존 연구. 각 전략·방향에서 CAGR 최고 정책만 표시한다. 설정 중복과 동일종목 중복 가능성이 있어 탐색 결과로 본다.</p><div class="scroll"><table><thead><tr><th>전략</th><th>방향</th><th>최고 정책</th><th>최종배수</th><th>CAGR%</th><th>MDD%</th><th>채택/후보</th></tr></thead><tbody>{full_period_rows()}</tbody></table></div>

<h2>3. 동일 조건 공정 비교</h2><p>2023~2026, RMSE×2.0, 종목당 동시 한 포지션. 각 신호에서 CAGR 최고 정책.</p><div class="scroll"><table><thead><tr><th>신호</th><th>방향</th><th>정책</th><th>최종배수</th><th>CAGR%</th><th>MDD%</th><th>평균동시보유</th></tr></thead><tbody>{fair_rows()}</tbody></table></div>

<h2>4. 선행지표 2·3개 조합 결과</h2><p>2016~2022 조건 선택, 2023~2026 고정 검증. RMSE×2.0 기준, 최소 train 300/test 150. 통과는 훈련 상위 10개 중 ticker-cluster bootstrap 개선 CI가 0보다 큰 경우다.</p><details><summary>전체 62개 조합 결과 펼치기</summary><div class="scroll"><table><thead><tr><th>방향</th><th>개수</th><th>조합</th><th>train n</th><th>train 개선%p</th><th>test n</th><th>test 평균%</th><th>test 개선%p</th><th>승률%</th><th>개선 CI</th><th>판정</th></tr></thead><tbody>{feature_combo_rows()}</tbody></table></div></details>
<div class="callout">below 통과 0개. above 통과 4개: 계절성+실적거리, 전환선/기준선+실적거리, 일목구름+수평 S/R, 수평 S/R+실적거리.</div>

<h2>5. 62개 조합 전부 실제 포트폴리오 백테스트</h2><p>성공할 것으로 선별된 조합뿐 아니라 미통과·탐색·실패 예상 조합도 제외하지 않았다. 각 조합에 A/B/C 정책을 모두 실행한 총 186개 결과 중 조합별 CAGR 최고 정책을 표시한다. 공통 조건은 2023~2026, RMSE×2.0, 다음날 시가, 비용 0%, 동일종목 동시 한 포지션이다.</p><details open><summary>62개 전체 실제 성과표 펼치기/접기</summary><div class="scroll"><table><thead><tr><th>방향</th><th>개수</th><th>조합</th><th>기존 판정</th><th>거래</th><th>승률%</th><th>평균수익%</th><th>최고 정책</th><th>채택</th><th>최종배수</th><th>CAGR%</th><th>MDD%</th></tr></thead><tbody>{actual_combo_rows()}</tbody></table></div></details>
<div class="callout"><b>전체 실행 결론:</b> 62개 중 최고는 below 일목구름+전환선/기준선으로 CAGR 22.2%, MDD -6.1%였다. 다음은 below 일목구름+피보나치 19.4%, 전환선/기준선+피보나치 18.0%였다. 모두 필터 없는 below 기준선 26.1%보다 CAGR은 낮다. 실패할 것으로 보였던 조합까지 실행해도 기본 신호를 넘는 조합은 없었다.</div>

<h2>6. below 종목 선택 방식 비교</h2><p>동일 조건 below 후보가 슬롯을 다툴 때만 우선순위가 작동한다. 종목당 5%, 최대 20종목, 동시 한 종목 한 포지션. ‘FIFO’는 실제로 같은 날 티커 알파벳순이었다.</p><div class="scroll"><table><thead><tr><th>선택 방식</th><th>최종배수</th><th>CAGR%</th><th>MDD%</th><th>채택수</th><th>무작위 CAGR 5~95%</th></tr></thead><tbody>{selection_rows()}</tbody></table></div>
<h3>제안에 대한 판단</h3><ul><li><b>무작위 반복:</b> 반드시 필요한 비교군이며 200회 중앙값 23.6%, 5~95% 19.9~27.7%였다.</li><li><b>알파벳순/FIFO:</b> 26.1%지만 무작위 범위 안이다. 우수하다고 확정할 수 없다.</li><li><b>이탈폭:</b> 작은 순 23.1%, 큰 순 20.9%. 큰 이탈 우선은 현재 가장 약한 결정론적 방식이다.</li><li><b>RSI 낮은 순:</b> 23.7%로 무작위 중앙값과 비슷하다.</li><li><b>실적거리:</b> 단순 먼 순 24.3%보다 기존 P3 근거를 반영한 21~60일 우선이 26.6%로 높다. 그러나 무작위 95% 상단을 넘지는 못한다.</li><li><b>지지선 가까운 순:</b> 24.6%로 중상위.</li><li><b>낮은 변동성:</b> trailing 20일 실현변동성 기준 22.7%로 개선 없음.</li><li><b>섹터 균등:</b> 23.2%로 수익 개선은 없지만 분산 목적의 가치가 있을 수 있다.</li></ul>

<h2>7. 채널 접촉·눌림목·더블패턴 조합</h2><p>2023~2026. 하단은 RMSE×1.5 경계를 종가가 처음 통과한 시점을 접촉의 보수적 대리값으로 사용하고 경계 아래 초과 이탈폭 10% 초과를 제외했다. 상단은 기존 RMSE×2.0 돌파 규칙을 유지했다. 눌림목은 최근 120봉 피보나치 38.2~61.8%, 더블패턴은 확정 피벗을 지연 반영해 룩어헤드를 제거했다.</p><div class="scroll"><table><thead><tr><th>조합</th><th>방향</th><th>트레이드</th><th>승률%</th><th>평균수익%</th><th>최고 정책</th><th>채택</th><th>최종배수</th><th>CAGR%</th><th>MDD%</th></tr></thead><tbody>{touch_pattern_rows()}</tbody></table></div>
<div class="callout">하단 접촉 대리는 CAGR 21.6%, MDD -10.6%. 눌림목은 11.7%, 더블바텀은 6.2%, 둘의 교집합은 1.6%였다. 더블바텀은 MDD를 -1.0%로 줄였지만 표본이 249건으로 감소했다. 상단+더블탑은 0.3%로 기존 상단 10.7%를 개선하지 못했다.</div>

<h2>8. trading Top5 단독·채널 결합</h2><p>Top5 원본: A1 20일 Donchian, S8 Larry Williams, S13 NR7, S17 Fibonacci 눌림목, S3 Darvas Box. 단독은 원본 ATR×2.5(최소 2.5%) 스탑과 전략별 RR(4/4/2/3/3), 채널 AND는 기존 채널 청산을 사용했다.</p><div class="scroll"><table><thead><tr><th>전략</th><th>거래</th><th>승률%</th><th>최고 정책</th><th>채택</th><th>최종배수</th><th>CAGR%</th><th>MDD%</th></tr></thead><tbody>{top5_rows()}</tbody></table></div>
<div class="callout">2023~2026 단독 최고는 NR7 28.2%/-9.9%. 채널 AND 최고는 돌파 Top4 중 하나 8.8%/-15.2%로, Top5는 채널 확인필터보다 독립 신호로 운용할 때 강했다. A1과 S3는 진입 조건이 동일하고 스탑만 달라 AND 신호 결과도 같다.</div>

<h2>9. 전체기간 확장: 최대 5·10종목</h2><p>2016~2026 가용 공통기간. 기준선 2개, 지표조합 62개, 접촉·패턴 4개, Top5 단독·채널결합 10개 등 총 78개 전략. 5종목은 종목당 20%, 10종목은 10%. 각 전략·보유한도에서 FIFO와 강도순 중 CAGR 최고를 표시한다.</p><details open><summary>78개 전략 × 5·10종목 전체 결과</summary><div class="scroll"><table><thead><tr><th>전략</th><th>최대보유</th><th>우선순위</th><th>거래</th><th>채택</th><th>최종배수</th><th>CAGR%</th><th>MDD%</th></tr></thead><tbody>{extended_rows()}</tbody></table></div></details>
<div class="callout">전체기간 최고: S8 단독 10종목 강도순 22.4%/-24.2%. 하단 접촉 대리 5종목 FIFO 21.1%/-28.6%, NR7 5종목 강도순 20.6%/-28.2%, RMSE×2 below 10종목 FIFO 20.2%/-26.4%. 2023 이후보다 장기 MDD가 크게 확대됐다.</div>

<h2>10. 하위기간과 무작위 선택</h2><p>모든 78개 전략을 2016~2020, 2021~2023, 2024~2026으로 나눠 FIFO 검증했다. 지표조합은 2016~2022에 조건을 만든 훈련구간이 포함되므로 그 구간 수치는 독립 OOS가 아닌 참고용이다.</p><details><summary>전체 468개 구간 결과 펼치기</summary><div class="scroll"><table><thead><tr><th>전략</th><th>최대보유</th><th>기간</th><th>채택</th><th>CAGR%</th><th>MDD%</th></tr></thead><tbody>{period_rows()}</tbody></table></div></details>
<h3>대표 전략 무작위 10회</h3><div class="scroll"><table><thead><tr><th>전략</th><th>최대보유</th><th>CAGR 중앙값%</th><th>5~95%</th><th>MDD 중앙값%</th><th>최종배수 중앙값</th></tr></thead><tbody>{random_rows()}</tbody></table></div>
<div class="callout">NR7 무작위 중앙값은 5종목 19.7%, 10종목 19.7%였지만 2021~2023의 10종목 FIFO는 -2.3%였다. 아래 기준선 무작위 중앙값은 5종목 13.4%, 10종목 18.3%. 무작위 반복은 10회뿐이라 범위는 보조 지표로만 해석한다.</div>

<h2>11. 종합 판단과 다음 검증</h2><ol><li>Top5는 채널과 AND하기보다 독립 신호로 운용하는 편이 낫다. S8·NR7이 우선 후보다.</li><li>장기 최고 CAGR도 MDD가 -24~-28%로 커졌다. 2023 이후의 낮은 MDD만 보고 위험을 판단하면 안 된다.</li><li>NR7은 2021~2023 부진이 있어 단독 확정 전략이 아니라 기간별 재검증 대상이다.</li><li>below 기본 신호와 하단 접촉 대리는 여러 기간에 양수였지만 보유한도와 선택순서에 민감하다.</li><li>62개 지표조합의 장기 훈련구간 성과는 독립 검증이 아니며, 기존 2023 이후 OOS 판정을 우선한다.</li><li>현재 MDD는 청산 시점만 반영한 근사치이므로 일별 mark-to-market과 거래비용 포함 검증이 다음 단계다.</li></ol>
<p class="note">연구용 자료이며 투자 조언이 아니다. 과거 성과는 미래 성과를 보장하지 않는다.</p>
</main></body></html>"""
    REPORTS.mkdir(exist_ok=True)
    out = REPORTS / "comprehensive_report.html"
    out.write_text(html, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
