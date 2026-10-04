const fs = require("fs");
const path = require("path");

const html = fs.readFileSync(
  path.join(__dirname, "..", "reports", "best5-daily-dashboard.html"),
  "utf8",
);
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
if (scripts.length !== 1) throw new Error(`스크립트 개수 오류: ${scripts.length}`);
scripts.forEach(script => new Function(script));
const tables = (html.match(/<table>/g) || []).length;
const buttons = (html.match(/class="sort-col"/g) || []).length;
const datedRows = (html.match(/data-entry-date=/g) || []).length;
if (buttons !== tables * 3 || datedRows < 1 || !html.includes("중복 종목 모아보기") || !html.includes("price-pct") || !html.includes("data-strategy=")) {
  throw new Error(`정렬 마크업 오류: 버튼 ${buttons}, 날짜 행 ${datedRows}`);
}
const confirmedAt = html.indexOf("기준일 체결 (백테스트 기록)");
const nearAt = html.indexOf("목표가에 가까운 종목 TOP 20");
const holdingsAt = html.indexOf("6개월 롤링 현재 보유 포지션");
const pendingAt = html.indexOf("다음 거래일 시가 대기 후보");
const guideAt = html.indexOf("실전 운용 흐름과 대시보드 사용 안내");
if (html.includes('class="note"') || html.includes("#fff8df") ||
    !html.includes('<details class="guide"') ||
    !(confirmedAt < nearAt && nearAt < holdingsAt && holdingsAt < pendingAt && pendingAt < guideAt)) {
  throw new Error("보유·대기·사용 안내 영역이 대시보드 하단 순서에 있지 않음");
}
const holdings = html.split("전체 보유 종목")[1] || "";
if (holdings.indexOf("S8 변동성 돌파") > holdings.indexOf("RMSE×2 하단 기준선") ||
    holdings.indexOf("RMSE×2 하단 기준선") > holdings.indexOf("S3 Darvas Box")) {
  throw new Error("전체 보유 종목의 전략 우선순서 오류");
}
console.log(`ok: 표 ${tables}개, 정렬 버튼 ${buttons}개, 날짜 행 ${datedRows}개`);
