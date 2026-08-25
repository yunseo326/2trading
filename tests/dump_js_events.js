/**
 * dump_js_events.js
 * =================
 * 아티팩트 HTML 안의 JS 이벤트 스캐너를 jsdom에서 돌려 `window.__breachEvents`를
 * JSON으로 덤프한다. Python 포팅본(events/channel.py)과 이벤트 단위로 대조하기 위한
 * "정답지" 생성기.
 *
 * 실행:
 *   node tests/dump_js_events.js <basis: window|full> <출력경로.json>
 *
 * basis="window"가 Python의 fit_mode="static"에 대응한다 (둘 다 7년 창 전체를
 * 한 번에 적합한 slope/intercept/rmse를 쓴다).
 */
const fs = require("fs");
const path = require("path");
const { JSDOM, VirtualConsole } = require("jsdom");

const basis = process.argv[2] || "window";
const outPath = process.argv[3] || path.join(__dirname, "..", "results", `js_events_${basis}.json`);
const artifactPath = path.join(__dirname, "..", "artifact", "sp500_screener.html");

function wait(ms) { return new Promise(r => setTimeout(r, ms)); }

async function waitUntil(fn, timeoutMs, label) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs) {
    if (fn()) return true;
    await wait(250);
  }
  throw new Error(`타임아웃: ${label}`);
}

(async () => {
  const html = fs.readFileSync(artifactPath, "utf8");
  const vc = new VirtualConsole();
  vc.on("jsdomError", e => { throw e; });

  const dom = new JSDOM(html, {
    runScripts: "dangerously",
    pretendToBeVisual: true,
    virtualConsole: vc,
  });
  const { window } = dom;
  const doc = window.document;
  const $ = sel => doc.querySelector(sel);

  await waitUntil(() => !!$('.tab-btn[data-tab="event"]'), 20000, "아티팩트 초기화");

  $('.tab-btn[data-tab="event"]').click();
  await waitUntil(() => $("#eventProgress").hidden === true, 300000, "전체기간 이벤트 계산");
  await wait(300);

  if (basis !== "full") {
    $(`#eventBasisToggle .mode-btn[data-basis="${basis}"]`).click();
    await waitUntil(() => $("#eventProgress").hidden === true, 300000, `${basis} 이벤트 계산`);
    await wait(300);
  }

  const events = window.eval("JSON.stringify(window.__breachEvents)");
  const horizon = window.eval("document.getElementById('eventHorizonSlider').value");
  const ext = window.eval("document.getElementById('eventExtSlider').value");

  const parsed = JSON.parse(events);
  fs.writeFileSync(outPath, events);
  console.log(`basis=${basis} horizon=${horizon} ext=${ext}%`);
  console.log(`이벤트 ${parsed.length.toLocaleString()}건 → ${outPath}`);

  window.close();
  process.exit(0);
})().catch(e => { console.error(e); process.exit(1); });
