/**
 * artifact_smoke_test.js
 * ======================
 * SP500 추세 스크리너 Artifact(단일 HTML)의 헤드리스 회귀 테스트.
 *
 * 아티팩트는 브라우저에서만 도는 단일 HTML이라 파이썬 테스트로는 검증이 안 된다.
 * jsdom으로 실제 DOM에 올려 사용자 조작(탭 전환, 범례 클릭, 드래그, 슬라이더)을
 * 흉내내고 결과를 확인한다. 실제로 이 방식으로 "범례 클릭이 이중 토글되어 무반응"
 * 버그를 잡았다.
 *
 * 실행:
 *   source ~/miniconda3/etc/profile.d/conda.sh   # node 25 (conda base)
 *   cd tests && npm install jsdom                # 최초 1회
 *   node artifact_smoke_test.js [경로]
 *
 * 경로를 안 주면 아래 DEFAULT_ARTIFACT를 쓴다.
 */
const fs = require("fs");
const path = require("path");
const { JSDOM, VirtualConsole } = require("jsdom");

// 저장소 안의 durable한 사본을 본다. Claude의 tool-results 디렉터리는 세션마다
// 달라지고 정리되면 사라지므로, 거기를 가리키면 다음 세션에서 테스트가 죽는다.
const DEFAULT_ARTIFACT = path.join(__dirname, "..", "artifact", "sp500_screener.html");

const artifactPath = process.argv[2] || DEFAULT_ARTIFACT;
if (!fs.existsSync(artifactPath)) {
  console.error(`아티팩트 HTML을 찾을 수 없습니다: ${artifactPath}\n` +
    `경로를 인자로 넘기거나, 배포본을 artifact/sp500_screener.html로 복사하세요.`);
  process.exit(2);
}

// 화면 좌표계 상수 — renderChart()의 viewBox/여백과 맞춰둔 값.
const SVG_RECT = { width: 860, height: 372, left: 10, top: 10, right: 870, bottom: 382 };
const PLOT_TOP = 16;              // mT
const PLOT_BOTTOM = 380 - 28;     // viewH - mB

const failures = [];
const notes = [];
function check(cond, msg) {
  if (cond) notes.push("  ok   " + msg);
  else failures.push("FAIL  " + msg);
}

function wait(ms) { return new Promise(r => setTimeout(r, ms)); }

function setup() {
  const html = fs.readFileSync(artifactPath, "utf8");
  // jsdom 내부 에러와 페이지의 console.error는 성격이 다르다. 후자는 클립보드
  // 폴백처럼 정상적인 경로에서도 날 수 있어, 섞으면 양성 오류를 구분할 수 없다.
  const jsdomErrors = [];
  const consoleErrors = [];
  const vc = new VirtualConsole();
  vc.on("jsdomError", e => jsdomErrors.push(e.message));
  vc.on("error", (...a) => consoleErrors.push(a.join(" ")));

  const dom = new JSDOM(html, {
    runScripts: "dangerously",
    pretendToBeVisual: true,
    url: "https://example.com/",
    virtualConsole: vc,
  });
  const { window } = dom;

  const runtimeErrors = [];
  window.addEventListener("error", e =>
    runtimeErrors.push(e.error ? (e.error.stack || e.error.message) : e.message));

  // jsdom은 레이아웃 엔진이 없어 getBoundingClientRect()가 전부 0이다.
  // 차트 좌표 계산이 rect.width로 나누므로 그럴듯한 크기를 물려준다.
  window.Element.prototype.getBoundingClientRect = function () {
    if (this.tagName === "svg") return { ...SVG_RECT };
    return { width: 900, height: 500, left: 0, top: 0, right: 900, bottom: 500 };
  };
  // Pointer Capture API도 jsdom에 없다 (실제 브라우저엔 있음).
  window.Element.prototype.setPointerCapture = function () {};
  window.Element.prototype.releasePointerCapture = function () {};
  window.Element.prototype.hasPointerCapture = function () { return false; };

  return { window, runtimeErrors, jsdomErrors, consoleErrors };
}

// 조건이 참이 될 때까지 기다리되, 시간이 다 되면 조용히 넘어가지 않고 실패로 남긴다.
// 그냥 for 루프로 기다리면 "끝났다"와 "예산 소진"을 구분하지 못해, 느린 기기에서
// 계산이 안 끝난 채 다음 단계로 진입해 엉뚱한 예외로 죽는다.
async function waitUntil(pred, { timeoutMs, label }) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    if (pred()) return true;
    await wait(100);
  }
  check(false, `${label} — ${(timeoutMs / 1000).toFixed(0)}초 안에 끝나지 않음 (타임아웃)`);
  return false;
}

function firePointer(el, type, clientX, clientY) {
  el.dispatchEvent(new el.ownerDocument.defaultView.PointerEvent(type, {
    bubbles: true, cancelable: true, clientX, clientY, pointerId: 1,
  }));
}

// path의 d 속성에서 y좌표만 뽑아 플롯 영역 밖으로 잘렸는지 본다.
// 좌표를 하나도 못 읽으면 null을 돌려준다 — {Infinity, -Infinity}를 그대로 넘기면
// "min >= 상단 && max <= 하단"이 양쪽 다 참이 되어 검사가 무조건 통과해버린다.
// 구분자는 공백/쉼표 둘 다 받는다 (SVG에서 둘 다 유효).
function yRangeOfPaths(paths) {
  let min = Infinity, max = -Infinity, found = 0;
  for (const p of paths) {
    for (const m of p.getAttribute("d").matchAll(/[ML]\s*-?[\d.]+[\s,]+(-?[\d.]+)/g)) {
      const y = parseFloat(m[1]);
      if (!Number.isFinite(y)) continue;
      found++;
      if (y < min) min = y;
      if (y > max) max = y;
    }
  }
  return found ? { min, max, found } : null;
}

async function main() {
  const { window, runtimeErrors, jsdomErrors, consoleErrors } = setup();
  await wait(400);
  const doc = window.document;
  const $ = sel => doc.querySelector(sel);

  // ── 1. 차트 탭: 전체기간 추세선 + RMSE/ATR 밴드 ──
  $('.tab-btn[data-tab="chart"]').click();
  window.selectTicker("MMM");
  await wait(50);
  check(!!$("#chartSvgWrap svg"), "차트 SVG가 렌더된다");

  for (const s of ["trendFull", "trendFullRmse", "trendFullAtr"]) {
    $(`.legend-item[data-series="${s}"]`).click();
    await wait(30);
  }
  const s3 = [...doc.querySelectorAll("#chartSvgWrap svg path")]
    .filter(p => p.getAttribute("stroke") === "var(--series-3)");
  check(s3.length === 3, `전체기간 선+RMSE밴드+ATR밴드 3개가 그려진다 (실제 ${s3.length}개)`);

  const yr = yRangeOfPaths(s3);
  check(yr !== null, "전체기간 계열 path에서 좌표를 읽을 수 있다");
  check(yr !== null && yr.min >= PLOT_TOP && yr.max <= PLOT_BOTTOM,
    `전체기간 계열이 플롯 영역(${PLOT_TOP}~${PLOT_BOTTOM}) 안에 들어온다` +
    (yr ? ` (실제 ${yr.min.toFixed(1)}~${yr.max.toFixed(1)}, 좌표 ${yr.found}개)` : " (좌표 파싱 실패)"));

  const labels = [...doc.querySelectorAll("#chartReadout .label")].map(e => e.textContent);
  for (const want of ["전체기간 추세", "전체기간 RMSE 채널", "전체기간 ATR 채널"]) {
    check(labels.includes(want), `readout 타일 "${want}" 존재`);
  }

  // RANSAC 파라미터가 백엔드와 맞는지: 창 구간을 같은 공식으로 재적합했을 때
  // 저장된 d.rmse와 가까워야 한다. 이게 어긋나면 채널 폭 정의가 갈라진 것.
  const rmseAgreement = window.eval(`(function(){
    var errs = [];
    for (var t of Object.keys(CHART_DATA).slice(0, 120)) {
      var d = CHART_DATA[t];
      var n = d.c.length;
      var xs = [], ys = [];
      for (var i = 0; i < n; i++) { xs.push(i); ys.push(Math.log(d.c[i])); }
      var r = ransacLinReg(xs, ys, {
        iterations: 1000, threshold: backendThreshold(d),
        minInliers: 10, rng: mulberry32(hashString(t)),
      });
      if (r) errs.push(Math.abs(r.rmse - d.rmse) / d.rmse);
    }
    errs.sort(function(a,b){return a-b;});
    return errs[Math.floor(errs.length/2)];
  })()`);
  check(rmseAgreement < 0.10,
    `JS RANSAC의 RMSE가 백엔드 d.rmse와 일치 (중앙 오차 ${(rmseAgreement * 100).toFixed(2)}%, 기준 <10%)`);

  // 배수 슬라이더는 창/전체 밴드에 동시에 걸린다.
  // fill이 --series-3인 path는 전체기간 RMSE 밴드 하나뿐이다 (ATR 밴드는 fill="none").
  const rmseBandD = () => {
    const p = [...doc.querySelectorAll("#chartSvgWrap svg path")]
      .find(el => el.getAttribute("fill") === "var(--series-3)");
    return p ? p.getAttribute("d") : null;
  };
  const widthSlider = $("#widthMultSlider");
  const before = rmseBandD();
  check(before !== null, "전체기간 RMSE 밴드 path를 찾을 수 있다");
  widthSlider.value = "4.0";
  widthSlider.dispatchEvent(new window.Event("input", { bubbles: true }));
  await wait(40);
  const after = rmseBandD();
  check(before !== null && after !== null && before !== after,
    "RMSE 배수 슬라이더가 전체기간 밴드에도 반영된다");
  widthSlider.value = "2.0";
  widthSlider.dispatchEvent(new window.Event("input", { bubbles: true }));
  await wait(40);

  // 히스토리가 19개월뿐인 최단 종목에서도 죽지 않아야 한다.
  window.selectTicker("SNDK");
  await wait(60);
  check(!!$("#chartSvgWrap svg"), "히스토리 최단 종목(SNDK)에서도 차트가 렌더된다");

  // 전체 히스토리 배경을 켠 상태에서도 밴드가 살아있어야 한다.
  window.selectTicker("MMM");
  await wait(50);
  const fh = $("#fullHistoryToggle");
  // disabled를 억지로 풀면 안 된다. renderChart는 useFull = showFullHistory &&
  // hasFullHistory로 판단하므로, 데이터가 없어 비활성인 종목에서 강제로 켜봐야
  // 아무 일도 일어나지 않고 아래 검사가 공허하게 통과한다.
  check(!fh.disabled, "MMM은 전체 히스토리 데이터가 있어 토글이 활성이다");
  fh.checked = true;
  fh.dispatchEvent(new window.Event("change", { bubbles: true }));
  await wait(60);
  check(window.eval("showFullHistory") === true, "전체 히스토리 배경이 실제로 켜졌다");
  const s3full = [...doc.querySelectorAll("#chartSvgWrap svg path")]
    .filter(p => p.getAttribute("stroke") === "var(--series-3)");
  check(s3full.length === 3, `전체 히스토리 배경 ON에서도 전체기간 계열 3개 유지 (실제 ${s3full.length}개)`);
  fh.checked = false;
  fh.dispatchEvent(new window.Event("change", { bubbles: true }));
  await wait(50);

  // ── 2. 직전 세션 기능 회귀 (측정 / 그리기) ──
  $('#chartCursorMode .mode-btn[data-mode="measure"]').click();
  await wait(30);
  let catcher = $("#hoverCatcher");
  firePointer(catcher, "pointerdown", 200, 150);
  firePointer(catcher, "pointermove", 350, 150);
  firePointer(catcher, "pointerup", 500, 150);
  await wait(30);
  check($("#measureBox").style.display !== "none" && /수익률/.test($("#measureBox").innerHTML),
    "수익률 측정 드래그가 결과 박스를 띄운다");

  $('#chartCursorMode .mode-btn[data-mode="draw"]').click();
  await wait(30);
  catcher = $("#hoverCatcher");
  firePointer(catcher, "pointerdown", 150, 200);
  firePointer(catcher, "pointermove", 400, 100);
  firePointer(catcher, "pointerup", 400, 100);
  await wait(30);
  check(doc.querySelectorAll("#userLineLayer line[data-line-id]").length === 1,
    "선 그리기로 사용자 추세선이 1개 생성된다");
  $('#chartCursorMode .mode-btn[data-mode="default"]').click();
  await wait(30);

  // ── 3. 이탈 이벤트 분석 탭 ──
  $('.tab-btn[data-tab="event"]').click();
  // 500종목 RANSAC은 청크로 돌아가므로 완료까지 넉넉히 기다린다.
  const fullDone = await waitUntil(() => $("#eventProgress").hidden === true,
    { timeoutMs: 240000, label: "전체기간 이벤트 계산" });
  await wait(200);

  const evCount = window.eval("window.__breachEvents ? window.__breachEvents.length : -1");
  check(evCount > 5000,
    `전체기간 기준 이벤트가 수집된다 (${evCount.toLocaleString()}건, 사전 조사 기준 수만 건대)`);

  // 계산이 안 끝났으면 아래 검사들은 의미가 없다 — 엉뚱한 예외로 죽는 대신 여기서 멈춘다.
  if (!fullDone || evCount <= 0) {
    report();
    return;
  }

  const summaryVals = [...doc.querySelectorAll("#eventSummary .value")].map(e => e.textContent);
  check(summaryVals.length >= 5 && summaryVals.every(v => v !== "–" && v.trim() !== ""),
    "집계 카드 5종이 모두 채워진다");

  check(doc.querySelectorAll("#eventBreakdownBody tr").length === 8,
    `설정4종 × 방향2종 = 8행 분해표가 나온다 (실제 ${doc.querySelectorAll("#eventBreakdownBody tr").length}행)`);

  const detailRows = doc.querySelectorAll("#eventBody tr[data-ticker]").length;
  check(detailRows > 0 && detailRows <= 200,
    `상세표가 상한(200행) 안에서 렌더된다 (실제 ${detailRows}행)`);

  // 결과 분류가 유의미하게 갈리는지 — 전부 한 쪽으로 쏠리면 로직이 깨진 것.
  const dist = window.eval(`(function(){
    var c = {reversion:0, continuation:0, stall:0};
    for (var e of window.__breachEvents) c[e.outcome]++;
    var t = window.__breachEvents.length;
    return {r: c.reversion/t, c: c.continuation/t, s: c.stall/t};
  })()`);
  check(dist.r > 0.5 && dist.r < 0.98 && dist.c > 0.01,
    `결과 분류가 갈린다 (회귀 ${(dist.r*100).toFixed(1)}% / 지속 ${(dist.c*100).toFixed(1)}% / 횡보 ${(dist.s*100).toFixed(1)}%)`);

  // absIdx는 나중에 지표를 붙일 때 쓸 조인 키 — 반드시 유효해야 한다.
  const absOk = window.eval(`(function(){
    return window.__breachEvents.every(function(e){
      var d = CHART_DATA[e.ticker];
      return Number.isInteger(e.absIdx) && e.absIdx >= 0 && e.absIdx < d.full_c.length;
    });
  })()`);
  check(absOk, "모든 이벤트의 absIdx가 전체 히스토리 범위 안의 정수다 (지표 조인 키)");

  // 슬라이더는 재적합 없이 분류만 다시 해야 하므로 즉시 반응해야 한다.
  const beforeH = window.eval("window.__breachEvents.filter(e=>e.outcome==='reversion').length");
  const hz = $("#eventHorizonSlider");
  hz.value = "3";
  hz.dispatchEvent(new window.Event("input", { bubbles: true }));
  await wait(300);
  const afterH = window.eval("window.__breachEvents.filter(e=>e.outcome==='reversion').length");
  check(afterH < beforeH,
    `관찰기간을 12→3개월로 줄이면 회귀 판정이 줄어든다 (${beforeH.toLocaleString()} → ${afterH.toLocaleString()})`);
  hz.value = "12";
  hz.dispatchEvent(new window.Event("input", { bubbles: true }));
  await wait(300);

  // CSV: 헤더 1줄 + 이벤트 수만큼의 행
  const csvCheck = window.eval(`(function(){
    var csv = eventsToCsv(window.__breachEvents);
    var lines = csv.split("\\n");
    return { lines: lines.length, cols: lines[0].split(",").length, events: window.__breachEvents.length };
  })()`);
  check(csvCheck.lines === csvCheck.events + 1,
    `CSV 행 수가 이벤트 수 + 헤더와 일치 (${csvCheck.lines} = ${csvCheck.events} + 1)`);
  check(csvCheck.cols === 21, `CSV 컬럼 21개 (실제 ${csvCheck.cols}개)`);

  // 7년 창 기준으로 전환해도 동작해야 한다.
  $('#eventBasisToggle .mode-btn[data-basis="window"]').click();
  await waitUntil(() => $("#eventProgress").hidden === true,
    { timeoutMs: 120000, label: "7년 창 이벤트 계산" });
  await wait(300);
  const winCount = window.eval("window.__breachEvents.length");
  check(winCount > 500 && winCount < evCount,
    `7년 창 기준으로 전환되고 이벤트가 전체기간보다 적다 (${winCount.toLocaleString()} < ${evCount.toLocaleString()})`);
  check(window.eval("window.__breachEvents.every(e=>e.basis==='window')"),
    "창 기준 전환 후 모든 레코드의 basis가 window다");

  // ── 4. 기존 탭 회귀 ──
  $('.tab-btn[data-tab="atrRank"]').click();
  await wait(60);
  check(doc.querySelectorAll("#atrRankBody tr").length > 0, "이탈 순위 탭이 여전히 렌더된다");
  $('.tab-btn[data-tab="table"]').click();
  await wait(60);
  check(doc.querySelectorAll("#tableBody tr").length > 0, "스크리닝 테이블 탭이 여전히 렌더된다");

  // ── 결과 ──
  check(runtimeErrors.length === 0, `런타임 에러 없음${runtimeErrors.length ? ":\n" + runtimeErrors.join("\n") : ""}`);
  check(jsdomErrors.length === 0, `jsdom 내부 에러 없음${jsdomErrors.length ? ":\n" + jsdomErrors.join("\n") : ""}`);
  if (consoleErrors.length) {
    // 페이지의 console.error는 폴백 경로에서도 날 수 있어 실패로 처리하지 않고 알리기만 한다.
    notes.push(`  note 페이지 console.error ${consoleErrors.length}건: ${consoleErrors.join(" | ").slice(0, 300)}`);
  }

  report();
}

function report() {
  console.log(notes.join("\n"));
  if (failures.length) {
    console.log("\n" + failures.join("\n"));
    console.log(`\n${failures.length}건 실패 / ${notes.length + failures.length}건 중`);
    process.exit(1);
  }
  console.log(`\n전부 통과 (${notes.length}건)`);
  process.exit(0);
}

main().catch(e => {
  // 예외가 나도 여기까지 모은 검사 결과는 살려서 보여준다. 그냥 죽으면
  // "하네스 예외" 한 줄만 남고 이미 통과/실패한 수십 건이 사라진다.
  failures.push("FAIL  테스트 하네스 예외: " + (e && e.stack ? e.stack : e));
  report();
});
