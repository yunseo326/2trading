import fs from "node:fs/promises";
import path from "node:path";
import { FileBlob, SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const root = "C:/Users/SAMSUNG/2trading";
const resultsDir = path.join(root, "results");
const outputDir = path.join(root, "outputs", "strategy-trade-reconstruction-20260913");
const metricsPath = path.join(resultsDir, "historical_selected_trade_metrics_2026-09-13.csv");
const coveragePath = path.join(resultsDir, "historical_selected_trade_coverage_2026-09-13.csv");
const journalPath = path.join(resultsDir, "historical_selected_trade_journal_2026-09-13.csv");
const outputPath = path.join(outputDir, "historical_selected_trade_reconstruction_2026-09-13.xlsx");
const font = "Arial";

function parseCsv(text) {
  const rows = [];
  let row = [], field = "", quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') { field += '"'; i++; }
      else if (ch === '"') quoted = false;
      else field += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ',') { row.push(field); field = ""; }
    else if (ch === '\n') { row.push(field.replace(/\r$/, "")); rows.push(row); row = []; field = ""; }
    else field += ch;
  }
  if (field.length || row.length) { row.push(field.replace(/\r$/, "")); rows.push(row); }
  if (rows[0]?.[0]?.charCodeAt(0) === 0xfeff) rows[0][0] = rows[0][0].slice(1);
  return rows;
}

function excelCol(n) {
  let s = "";
  while (n > 0) { n--; s = String.fromCharCode(65 + (n % 26)) + s; n = Math.floor(n / 26); }
  return s;
}

function asDate(value) { return value ? new Date(`${value}T00:00:00`) : null; }
function asNumber(value) { return value === "" ? null : Number(value); }

const metricRows = parseCsv(await fs.readFile(metricsPath, "utf8"));
const coverageRows = parseCsv(await fs.readFile(coveragePath, "utf8"));
const journalRows = parseCsv(await fs.readFile(journalPath, "utf8"));

const workbook = Workbook.create();
const summary = workbook.worksheets.add("Summary");
const journal = workbook.worksheets.add("Selected Trades");
const coverage = workbook.worksheets.add("Coverage");
const definitions = workbook.worksheets.add("Definitions");
for (const sheet of [summary, journal, coverage, definitions]) sheet.showGridLines = false;
summary.tabColor = "#17365D";
definitions.tabColor = "#7F8C8D";

const metricHeader = metricRows[0];
const metricData = metricRows.slice(1).map((r) => r.map((v, i) => {
  if ([4, 5].includes(i)) return asDate(v);
  if (i >= 6) return asNumber(v);
  return v;
}));

summary.getRange("A2").values = [["과거 실제 선택 거래 복원"]];
summary.getRange("A3").values = [["과거 원장에 매수·매도가 모두 남고, 전략의 슬롯·우선순위에 따라 실제 선택된 거래만 포함"]];
summary.getRange("A5:H5").values = [["복원 거래", "전략·버전", "원장 범위", "신호일 누락", "동일일 청산", "세부 CSV", "압축 Parquet", "기준일"]];
summary.getRange("A6:H6").values = [[null, null, "2010~2026", null, null,
  "historical_selected_trade_records_2026-09-13.csv",
  "historical_selected_trade_records_2026-09-13.parquet", asDate("2026-09-13")]];
const metricsStart = 9;
const metricsEnd = metricsStart + metricData.length;
summary.getRange(`A${metricsStart}:Q${metricsStart}`).values = [[
  "Source family", "Strategy", "Strategy name", "Version", "First signal", "Last exit",
  "Trades", "Trades / Year", "Mean trade_return", "Median trade_return",
  "Mean Holding Day Return", "Median Holding Day Return", "Top 5% trade count",
  "Top 5% Contribution", "Zero holding days", "Missing signal dates", "Unique tickers"
]];
summary.getRange(`A${metricsStart + 1}:Q${metricsEnd}`).values = metricData;
summary.getRange("A6").formulas = [[`=SUM(G${metricsStart + 1}:G${metricsEnd})`]];
summary.getRange("B6").formulas = [[`=COUNTA(B${metricsStart + 1}:B${metricsEnd})`]];
summary.getRange("D6").formulas = [[`=SUM(P${metricsStart + 1}:P${metricsEnd})`]];
summary.getRange("E6").formulas = [[`=SUM(O${metricsStart + 1}:O${metricsEnd})`]];

summary.getRange("A2:Q2").format.font = { name: font, size: 15, bold: true, color: "#17365D" };
summary.getRange("A3:Q3").format.font = { name: font, size: 10, italic: true, color: "#595959" };
summary.getRange("A5:H5").format = { fill: "#D9EAF7", font: { name: font, size: 10, bold: true, color: "#17365D" }, verticalAlignment: "center" };
summary.getRange(`A${metricsStart}:Q${metricsStart}`).format = { fill: "#17365D", font: { name: font, size: 10, bold: true, color: "#FFFFFF" }, horizontalAlignment: "center", verticalAlignment: "center", wrapText: true };
summary.getRange(`A${metricsStart + 1}:Q${metricsEnd}`).format.font = { name: font, size: 9, color: "#222222" };
summary.getRange(`E${metricsStart + 1}:F${metricsEnd}`).format.numberFormat = "yyyy-mm-dd";
summary.getRange(`I${metricsStart + 1}:N${metricsEnd}`).format.numberFormat = "0.00%";
summary.getRange(`H${metricsStart + 1}:H${metricsEnd}`).format.numberFormat = "0.00";
summary.getRange(`G${metricsStart + 1}:G${metricsEnd}`).format.numberFormat = "#,##0";
summary.getRange(`O${metricsStart + 1}:Q${metricsEnd}`).format.numberFormat = "#,##0";
summary.getRange("A6:B6").format.numberFormat = "#,##0";
summary.getRange("D6:E6").format.numberFormat = "#,##0";
summary.getRange(`N${metricsStart + 1}:N${metricsEnd}`).conditionalFormats.add("cellIs", {
  operator: "greaterThan", formula: 1, format: { fill: "#FCE8E6", font: { bold: true, color: "#B91C1C" } }
});
summary.freezePanes.freezeRows(metricsStart);

const journalHeader = journalRows[0];
const idx = Object.fromEntries(journalHeader.map((v, i) => [v, i]));
const journalData = journalRows.slice(1).map((r) => [
  r[idx.source_family], r[idx.strategy_code], r[idx.strategy_name], r[idx.version], r[idx.ticker],
  asDate(r[idx.signal_date]), asDate(r[idx.entry_date]), asNumber(r[idx.entry_price]),
  asDate(r[idx.exit_date]), asNumber(r[idx.exit_price]), r[idx.exit_reason], asNumber(r[idx.holding_days])
]);
const journalStart = 6;
const journalEnd = journalStart + journalData.length;
journal.getRange("A2").values = [["실제 선택 거래 일지"]];
journal.getRange("A3").values = [["Best5 수락 거래와 Trendlines 독립 체결. 전체 연구 원장 650,371건은 Summary에 표시된 CSV·Parquet에 보존"]];
journal.getRange(`A${journalStart}:N${journalStart}`).values = [[
  "Source family", "Strategy", "Strategy name", "Version", "Ticker", "Signal date", "Entry date",
  "Entry price", "Exit date", "Exit price", "Exit reason", "Holding days", "trade_return", "holding_day_return"
]];
journal.getRange(`A${journalStart + 1}:L${journalEnd}`).values = journalData;
journal.getRange(`M${journalStart + 1}`).formulas = [[`=J${journalStart + 1}/H${journalStart + 1}-1`]];
journal.getRange(`M${journalStart + 1}:M${journalEnd}`).fillDown();
journal.getRange(`N${journalStart + 1}`).formulas = [[`=IF(L${journalStart + 1}=0,"",POWER(1+M${journalStart + 1},1/L${journalStart + 1})-1)`]];
journal.getRange(`N${journalStart + 1}:N${journalEnd}`).fillDown();
journal.getRange("A2:N2").format.font = { name: font, size: 15, bold: true, color: "#17365D" };
journal.getRange("A3:N3").format.font = { name: font, size: 10, italic: true, color: "#595959" };
journal.getRange(`A${journalStart}:N${journalStart}`).format = { fill: "#17365D", font: { name: font, size: 10, bold: true, color: "#FFFFFF" }, horizontalAlignment: "center", verticalAlignment: "center", wrapText: true };
journal.getRange(`A${journalStart + 1}:N${journalEnd}`).format.font = { name: font, size: 9, color: "#222222" };
journal.getRange(`F${journalStart + 1}:G${journalEnd}`).format.numberFormat = "yyyy-mm-dd";
journal.getRange(`I${journalStart + 1}:I${journalEnd}`).format.numberFormat = "yyyy-mm-dd";
journal.getRange(`H${journalStart + 1}:J${journalEnd}`).format.numberFormat = "$#,##0.00";
journal.getRange(`L${journalStart + 1}:L${journalEnd}`).format.numberFormat = "#,##0";
journal.getRange(`M${journalStart + 1}:N${journalEnd}`).format.numberFormat = "0.00%";
journal.freezePanes.freezeRows(journalStart);
journal.freezePanes.freezeColumns(5);

coverage.getRange("A2").values = [["복원 범위와 제외 근거"]];
coverage.getRange("A3").values = [["후보 경로를 실제 체결로 소급하지 않았으며, 원장이 없는 실험은 요약만 남았다고 표시"]];
coverage.getRange("A6:D6").values = [["Strategy index", "Strategy / version", "Status", "Reason"]];
coverage.getRange(`A7:D${6 + coverageRows.length - 1}`).values = coverageRows.slice(1);
coverage.getRange("A2:D2").format.font = { name: font, size: 15, bold: true, color: "#17365D" };
coverage.getRange("A3:D3").format.font = { name: font, size: 10, italic: true, color: "#595959" };
coverage.getRange("A6:D6").format = { fill: "#17365D", font: { name: font, size: 10, bold: true, color: "#FFFFFF" }, horizontalAlignment: "center" };
coverage.getRange(`A7:D${6 + coverageRows.length - 1}`).format = { font: { name: font, size: 10, color: "#222222" }, verticalAlignment: "center", wrapText: true };
coverage.freezePanes.freezeRows(6);

definitions.getRange("A2").values = [["계산 정의와 원천"]];
definitions.getRange("A5:B12").values = [
  ["Metric", "Definition"],
  ["trade_return", "exit_price / entry_price - 1"],
  ["holding_days", "미국 주식 거래 세션 중 entry_date 다음 세션부터 exit_date까지의 거리"],
  ["holding_day_return", "(1 + trade_return)^(1 / holding_days) - 1"],
  ["Trades / Year", "거래 수 / ((마지막 청산일 - 최초 신호일) / 365.25)"],
  ["Top 5% Contribution", "상위 ceil(거래 수 × 5%) 거래의 trade_return 합 / 전체 trade_return 합"],
  ["holding_days = 0", "동일일 진입·청산은 공식의 0 나눗셈 때문에 holding_day_return을 비워 둠"],
  ["Costs", "trade_return은 요청 공식대로 체결가격만 사용. 비용 모드는 Version에 보존하지만 이 수치에서 차감하지 않음"],
];
definitions.getRange("D5:E11").values = [
  ["Source", "Use"],
  ["best5_accepted_trade_journal.csv", "Best5에서 실제 수락된 거래"],
  ["atr_rotation_trades.csv", "ATR 교체 정책별 entry/exit 원장"],
  ["rotation_stop_trades.csv", "rotation/stop 설정별 entry/exit 원장"],
  ["backtest_trendlines_*_2026-08-23.csv", "Trendlines v1 실제 독립 거래"],
  ["best5_candidates_enriched.parquet", "원장 진입일을 기록된 signal date와 연결"],
  ["price_context_long.parquet", "거래 세션 거리 계산용 기존 장기 세션 집합"],
];
definitions.getRange("A2:E2").format.font = { name: font, size: 15, bold: true, color: "#17365D" };
definitions.getRange("A5:B5").format = { fill: "#17365D", font: { name: font, size: 10, bold: true, color: "#FFFFFF" } };
definitions.getRange("D5:E5").format = { fill: "#17365D", font: { name: font, size: 10, bold: true, color: "#FFFFFF" } };
definitions.getRange("A6:E12").format = { font: { name: font, size: 10, color: "#222222" }, verticalAlignment: "center", wrapText: true };

summary.getRange(`A1:A${metricsEnd}`).format.columnWidth = 25;
summary.getRange(`B1:B${metricsEnd}`).format.columnWidth = 14;
summary.getRange(`C1:C${metricsEnd}`).format.columnWidth = 28;
summary.getRange(`D1:D${metricsEnd}`).format.columnWidth = 64;
summary.getRange(`E1:F${metricsEnd}`).format.columnWidth = 13;
summary.getRange(`G1:Q${metricsEnd}`).format.columnWidth = 15;
summary.getRange("D5:H6").format.wrapText = true;
summary.getRange(`A${metricsStart}:Q${metricsEnd}`).format.rowHeight = 18;
summary.getRange(`A${metricsStart}:Q${metricsStart}`).format.rowHeight = 34;

journal.getRange(`A1:A${journalEnd}`).format.columnWidth = 27;
journal.getRange(`B1:B${journalEnd}`).format.columnWidth = 18;
journal.getRange(`C1:C${journalEnd}`).format.columnWidth = 30;
journal.getRange(`D1:D${journalEnd}`).format.columnWidth = 60;
journal.getRange(`E1:E${journalEnd}`).format.columnWidth = 11;
journal.getRange(`F1:G${journalEnd}`).format.columnWidth = 13;
journal.getRange(`H1:H${journalEnd}`).format.columnWidth = 13;
journal.getRange(`I1:I${journalEnd}`).format.columnWidth = 13;
journal.getRange(`J1:J${journalEnd}`).format.columnWidth = 13;
journal.getRange(`K1:K${journalEnd}`).format.columnWidth = 18;
journal.getRange(`L1:N${journalEnd}`).format.columnWidth = 16;
journal.getRange(`A${journalStart}:N${journalStart}`).format.rowHeight = 34;

coverage.getRange("A1:A18").format.columnWidth = 14;
coverage.getRange("B1:B18").format.columnWidth = 38;
coverage.getRange("C1:C18").format.columnWidth = 24;
coverage.getRange("D1:D18").format.columnWidth = 85;
coverage.getRange("A6:D18").format.rowHeight = 38;
definitions.getRange("A1:A13").format.columnWidth = 28;
definitions.getRange("B1:B13").format.columnWidth = 78;
definitions.getRange("C1:C13").format.columnWidth = 4;
definitions.getRange("D1:D13").format.columnWidth = 44;
definitions.getRange("E1:E13").format.columnWidth = 48;

workbook.recalculate();
await fs.mkdir(outputDir, { recursive: true });
const summaryInspect = await workbook.inspect({ kind: "table", range: "Summary!A2:Q18", include: "values,formulas", tableMaxRows: 18, tableMaxCols: 17, maxChars: 10000 });
const journalInspect = await workbook.inspect({ kind: "table", range: "Selected Trades!A2:N12", include: "values,formulas", tableMaxRows: 12, tableMaxCols: 14, maxChars: 8000 });
const errorInspect = await workbook.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!", options: { useRegex: true, maxResults: 300 }, summary: "final formula error scan", maxChars: 5000 });
console.log(summaryInspect.ndjson);
console.log(journalInspect.ndjson);
console.log(errorInspect.ndjson);
console.log("EXPORT_START");
const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(outputPath);
console.log(`OUTPUT=${outputPath}`);
const reopened = await SpreadsheetFile.importXlsx(await FileBlob.load(outputPath));
const savedInspect = await reopened.inspect({ kind: "table", range: "Summary!A5:Q12", include: "values,formulas", tableMaxRows: 8, tableMaxCols: 17, maxChars: 6000 });
const savedErrors = await reopened.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!", options: { useRegex: true, maxResults: 300 }, summary: "saved workbook formula error scan", maxChars: 3000 });
console.log(savedInspect.ndjson);
console.log(savedErrors.ndjson);
for (const [sheetName, fileName, range] of [
  ["Summary", "summary_preview.png", "A1:Q28"],
  ["Selected Trades", "trades_preview.png", "A1:N24"],
  ["Coverage", "coverage_preview.png", "A1:D18"],
  ["Definitions", "definitions_preview.png", "A1:E13"],
]) {
  console.log(`RENDER_START=${sheetName}`);
  const preview = await workbook.render({ sheetName, range, scale: 1.2, format: "png" });
  await fs.writeFile(path.join(outputDir, fileName), new Uint8Array(await preview.arrayBuffer()));
  console.log(`RENDER_DONE=${sheetName}`);
}
