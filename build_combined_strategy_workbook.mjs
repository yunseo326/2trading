import fs from "node:fs/promises";
import path from "node:path";
import { FileBlob, SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const root = "C:/Users/SAMSUNG/2trading";
const stamp = "2026-09-13";
const resultsPath = path.join(root, "results", `combined_strategy_results_deduplicated_${stamp}.csv`);
const missingPath = path.join(root, "results", `combined_unexecuted_strategy_list_${stamp}.csv`);
const auditPath = path.join(root, "results", `combined_strategy_deduplication_audit_${stamp}.csv`);
const outputDir = path.join(root, "outputs", "strategy-merge-20260913");
const outputPath = path.join(outputDir, `combined_strategy_results_${stamp}.xlsx`);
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
  return rows;
}

function numberOrText(value, isDate = false) {
  if (value === "") return null;
  if (isDate) return new Date(`${value}T00:00:00`);
  const n = Number(value);
  return Number.isFinite(n) && value.trim() !== "" ? n : value;
}

const resultRaw = parseCsv(await fs.readFile(resultsPath, "utf8"));
const missingRaw = parseCsv(await fs.readFile(missingPath, "utf8"));
const auditRaw = parseCsv(await fs.readFile(auditPath, "utf8"));
const resultHeaders = resultRaw[0].map(x => x.replace(/^\uFEFF/, ""));
const resultIndex = Object.fromEntries(resultHeaders.map((h, i) => [h, i]));

const resultColumns = [
  ["source_project", "Source project"], ["source_family", "Source family"],
  ["strategy_code", "Strategy code"], ["strategy_name", "Strategy name"],
  ["canonical_version", "Canonical version"], ["equivalent_version_count", "Equivalent versions"],
  ["equivalent_versions", "All equivalent version labels"], ["first_signal_date", "First signal"],
  ["last_exit_date", "Last exit"], ["trades", "Trades"], ["years_span", "Years"],
  ["trades_per_year", "Trades / Year"], ["mean_trade_return", "Mean trade_return"],
  ["median_trade_return", "Median trade_return"], ["mean_holding_day_return", "Mean Holding Day Return"],
  ["median_holding_day_return", "Median Holding Day Return"], ["top_5pct_trade_count", "Top 5% trade count"],
  ["harmonized_top_5pct_contribution", "Top 5% Contribution (harmonized)"],
  ["source_reported_top_5pct_contribution", "Top 5% Contribution (source)"],
  ["source_top_5pct_definition", "Source Top 5% definition"],
  ["zero_holding_day_trades", "Zero holding days"], ["missing_signal_dates", "Missing signal dates"],
  ["unique_tickers", "Unique tickers"], ["result_note", "Note"],
];
const dateFields = new Set(["first_signal_date", "last_exit_date"]);
const textFields = new Set(["source_project", "source_family", "strategy_code", "strategy_name", "canonical_version", "equivalent_versions", "source_top_5pct_definition", "result_note"]);
const resultRows = resultRaw.slice(1).filter(r => r.length > 1).map(row => resultColumns.map(([key]) => numberOrText(row[resultIndex[key]], dateFields.has(key) ? true : false && !textFields.has(key))));

const missingHeaders = missingRaw[0].map(x => x.replace(/^\uFEFF/, ""));
const missingRows = missingRaw.slice(1).filter(r => r.length > 1);
const auditHeaders = auditRaw[0].map(x => x.replace(/^\uFEFF/, ""));
const auditRows = auditRaw.slice(1).filter(r => r.length > 1);

const workbook = Workbook.create();
const results = workbook.worksheets.add("결과표");
const missing = workbook.worksheets.add("미실행 전략리스트");
const audit = workbook.worksheets.add("중복 판정");
const sources = workbook.worksheets.add("기준과 출처");
for (const sheet of [results, missing, audit, sources]) { sheet.showGridLines = false; }
results.tabColor = "#17365D";
missing.tabColor = "#C65911";
audit.tabColor = "#7F6000";
sources.tabColor = "#7F8C8D";

results.getRange("A2:X2").merge();
results.getRange("A2").values = [["프로젝트 간 전략 결과 통합"]];
results.getRange("A3:X3").merge();
results.getRange("A3").values = [["실제 선택 거래 원장이 완전히 같은 버전만 중복으로 접었으며, 모든 원래 버전명은 보존"]];
results.getRange("A5:G5").values = [["통합 전 결과", "중복 제거", "고유 원장", "2trading", "가져온 프로젝트", "프로젝트 간 동일", "미실행·미계산"]];
results.getRange("A6").formulas = [[`=C6+B6`]];
results.getRange("B6").formulas = [[`=COUNTIFS('중복 판정'!$G$7:$G$${auditRows.length + 6},"COLLAPSED_ALIAS")`]];
results.getRange("C6").formulas = [[`=COUNTA(A11:A${resultRows.length + 10})`]];
results.getRange("D6").formulas = [[`=COUNTIFS(A11:A${resultRows.length + 10},"2trading")`]];
results.getRange("E6").formulas = [[`=COUNTIFS(A11:A${resultRows.length + 10},"imported_trading_project")`]];
results.getRange("F6").values = [[0]];
results.getRange("G6").formulas = [[`=COUNTA('미실행 전략리스트'!A7:A${missingRows.length + 6})`]];
results.getRange(`A10:X${resultRows.length + 10}`).values = [resultColumns.map(([, label]) => label), ...resultRows];
results.freezePanes.freezeRows(10);
results.freezePanes.freezeColumns(4);

missing.getRange("A2:H2").merge();
missing.getRange("A2").values = [["미실행 전략리스트"]];
missing.getRange("A3:H3").merge();
missing.getRange("A3").values = [["정식 미실행뿐 아니라 실제 선택 왕복 체결 필드가 부족해 결과표에 넣지 못한 테스트도 포함"]];
missing.getRange(`A6:H${missingRows.length + 6}`).values = [missingHeaders, ...missingRows];
missing.freezePanes.freezeRows(6);
missing.freezePanes.freezeColumns(1);

audit.getRange("A2:H2").merge();
audit.getRange("A2").values = [["중복 판정 내역"]];
audit.getRange("A3:H3").merge();
audit.getRange("A3").values = [["버전명을 제외한 ticker·날짜·가격·청산사유·수익률 원장이 모두 같을 때만 별칭으로 접음"]];
audit.getRange(`A6:H${auditRows.length + 6}`).values = [auditHeaders, ...auditRows];
audit.freezePanes.freezeRows(6);

sources.getRange("A2:D2").merge();
sources.getRange("A2").values = [["통합 기준과 출처"]];
sources.getRange("A5:B12").values = [
  ["Source", "Use"],
  ["2trading historical_selected_trade_metrics_2026-09-13.csv", "기존 프로젝트 전략·버전 결과"],
  ["2trading historical_selected_trade_records_2026-09-13.csv", "실제 거래 원장 중복 해시"],
  ["2trading historical_selected_trade_coverage_2026-09-13.csv", "미계산 및 제외 근거"],
  ["historical_actual_trades_metrics.csv", "가져온 프로젝트의 2개 계산 결과"],
  ["historical_actual_trades_exact.csv", "가져온 프로젝트의 5,987개 실제 거래"],
  ["HISTORICAL_ACTUAL_TRADES_AUDIT.md", "가져온 프로젝트 미계산 분류"],
  ["HISTORICAL_STRATEGY_RECONSTRUCTION.md", "가져온 프로젝트 전략명·버전·시험 상태"],
];
sources.getRange("A15:B20").values = [
  ["Rule", "Definition"],
  ["결과 중복", "버전명을 제외한 ticker, signal/entry/exit date와 price, exit reason, holding/return이 모두 동일"],
  ["Top 5% 통합값", "상위 ceil(N×5%) trade_return 합 / 전체 trade_return 합"],
  ["가져온 원래 Top 5%", "상위 ceil(N×5%) trade_return 합 / 양(+) trade_return 합"],
  ["미실행 목록", "적격 실제 선택 ticker별 왕복 체결이 없어 통합 결과표에 넣지 못한 전략"],
  ["ID 충돌", "ID가 같아도 전략 규칙이 다르면 다른 전략으로 유지"],
];

for (const sheet of [results, missing, audit, sources]) {
  sheet.getRange("A2:X2").format.font = { name: font, size: 15, bold: true, color: "#17365D" };
  sheet.getRange("A3:X3").format.font = { name: font, size: 10, italic: true, color: "#595959" };
}
results.getRange("A5:G5").format = { fill: "#D9EAF7", font: { name: font, size: 10, bold: true, color: "#17365D" }, horizontalAlignment: "center" };
results.getRange("A6:G6").format = { font: { name: font, size: 12, bold: true, color: "#17365D" }, horizontalAlignment: "center", numberFormat: "#,##0" };
results.getRange("A10:X10").format = { fill: "#17365D", font: { name: font, size: 10, bold: true, color: "#FFFFFF" }, horizontalAlignment: "center", verticalAlignment: "center", wrapText: true };
results.getRange(`A11:X${resultRows.length + 10}`).format = { font: { name: font, size: 9, color: "#222222" }, verticalAlignment: "center" };
results.getRange(`H11:I${resultRows.length + 10}`).format.numberFormat = "yyyy-mm-dd";
results.getRange(`J11:Q${resultRows.length + 10}`).format.numberFormat = "0.0000";
results.getRange(`M11:P${resultRows.length + 10}`).format.numberFormat = "0.000%";
results.getRange(`R11:S${resultRows.length + 10}`).format.numberFormat = "0.00%";
results.getRange(`J11:J${resultRows.length + 10}`).format.numberFormat = "#,##0";
results.getRange(`Q11:Q${resultRows.length + 10}`).format.numberFormat = "#,##0";
results.getRange(`U11:W${resultRows.length + 10}`).format.numberFormat = "#,##0";
results.getRange(`R11:R${resultRows.length + 10}`).conditionalFormats.add("cellIs", { operator: "greaterThan", formula: 1, format: { fill: "#FFF2CC", font: { color: "#9C6500", bold: true } } });

for (const [sheet, headerRange, bodyRange] of [
  [missing, "A6:H6", `A7:H${missingRows.length + 6}`],
  [audit, "A6:H6", `A7:H${auditRows.length + 6}`],
]) {
  sheet.getRange(headerRange).format = { fill: "#17365D", font: { name: font, size: 10, bold: true, color: "#FFFFFF" }, horizontalAlignment: "center", verticalAlignment: "center", wrapText: true };
  sheet.getRange(bodyRange).format = { font: { name: font, size: 9, color: "#222222" }, verticalAlignment: "top", wrapText: true };
}
sources.getRange("A5:B5").format = { fill: "#17365D", font: { name: font, size: 10, bold: true, color: "#FFFFFF" } };
sources.getRange("A15:B15").format = { fill: "#17365D", font: { name: font, size: 10, bold: true, color: "#FFFFFF" } };
sources.getRange("A6:B20").format = { font: { name: font, size: 10, color: "#222222" }, verticalAlignment: "top", wrapText: true };

const resultEnd = resultRows.length + 10;
results.getRange(`A1:A${resultEnd}`).format.columnWidth = 21;
results.getRange(`B1:B${resultEnd}`).format.columnWidth = 28;
results.getRange(`C1:C${resultEnd}`).format.columnWidth = 13;
results.getRange(`D1:D${resultEnd}`).format.columnWidth = 29;
results.getRange(`E1:E${resultEnd}`).format.columnWidth = 52;
results.getRange(`F1:F${resultEnd}`).format.columnWidth = 13;
results.getRange(`G1:G${resultEnd}`).format.columnWidth = 65;
results.getRange(`H1:I${resultEnd}`).format.columnWidth = 13;
results.getRange(`J1:W${resultEnd}`).format.columnWidth = 15;
results.getRange(`T1:T${resultEnd}`).format.columnWidth = 52;
results.getRange(`X1:X${resultEnd}`).format.columnWidth = 42;
results.getRange("A10:X10").format.rowHeight = 42;

const missingEnd = missingRows.length + 6;
missing.getRange(`A1:A${missingEnd}`).format.columnWidth = 34;
missing.getRange(`B1:B${missingEnd}`).format.columnWidth = 28;
missing.getRange(`C1:C${missingEnd}`).format.columnWidth = 38;
missing.getRange(`D1:D${missingEnd}`).format.columnWidth = 45;
missing.getRange(`E1:E${missingEnd}`).format.columnWidth = 21;
missing.getRange(`F1:F${missingEnd}`).format.columnWidth = 42;
missing.getRange(`G1:G${missingEnd}`).format.columnWidth = 54;
missing.getRange(`H1:H${missingEnd}`).format.columnWidth = 12;

const auditEnd = auditRows.length + 6;
audit.getRange(`A1:A${auditEnd}`).format.columnWidth = 18;
audit.getRange(`B1:B${auditEnd}`).format.columnWidth = 14;
audit.getRange(`C1:C${auditEnd}`).format.columnWidth = 28;
audit.getRange(`D1:D${auditEnd}`).format.columnWidth = 24;
audit.getRange(`E1:F${auditEnd}`).format.columnWidth = 55;
audit.getRange(`G1:G${auditEnd}`).format.columnWidth = 20;
audit.getRange(`H1:H${auditEnd}`).format.columnWidth = 62;
sources.getRange("A1:A20").format.columnWidth = 58;
sources.getRange("B1:B20").format.columnWidth = 92;

workbook.recalculate();
await fs.mkdir(outputDir, { recursive: true });
const checkpoint = await SpreadsheetFile.exportXlsx(workbook);
await checkpoint.save(outputPath);

const resultInspect = await workbook.inspect({ kind: "table", range: "결과표!A2:X16", include: "values,formulas", tableMaxRows: 15, tableMaxCols: 24, maxChars: 12000 });
const missingInspect = await workbook.inspect({ kind: "table", range: "미실행 전략리스트!A2:H14", include: "values,formulas", tableMaxRows: 13, tableMaxCols: 8, maxChars: 8000 });
const errors = await workbook.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!", options: { useRegex: true, maxResults: 300 }, summary: "formula error scan", maxChars: 4000 });
console.log(resultInspect.ndjson);
console.log(missingInspect.ndjson);
console.log(errors.ndjson);

const styleInspect = await workbook.inspect({ kind: "computedStyle", sheetId: "결과표", range: "A2:X12", maxChars: 5000 });
console.log(styleInspect.ndjson);

const finalOutput = await SpreadsheetFile.exportXlsx(workbook);
await finalOutput.save(outputPath);
const reopened = await SpreadsheetFile.importXlsx(await FileBlob.load(outputPath));
const savedInspect = await reopened.inspect({ kind: "table", range: "결과표!A5:G11", include: "values,formulas", tableMaxRows: 7, tableMaxCols: 7, maxChars: 5000 });
const savedErrors = await reopened.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!", options: { useRegex: true, maxResults: 300 }, summary: "saved workbook formula error scan", maxChars: 3000 });
console.log(savedInspect.ndjson);
console.log(savedErrors.ndjson);
console.log(`OUTPUT=${outputPath}`);
