import fs from "node:fs/promises";
import path from "node:path";
import { FileBlob, SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const root = "C:/Users/SAMSUNG/2trading", stamp = "2026-09-13";
const outDir = path.join(root, "outputs", "strategy-expansion-20260913");
const outPath = path.join(outDir, `expanded_strategy_results_${stamp}.xlsx`);

function csv(s) {
  const rows=[]; let row=[], f="", q=false;
  for(let i=0;i<s.length;i++){const c=s[i]; if(q){if(c==='"'&&s[i+1]==='"'){f+='"';i++;}else if(c==='"')q=false;else f+=c;}else if(c==='"')q=true;else if(c===','){row.push(f);f="";}else if(c==='\n'){row.push(f.replace(/\r$/,""));rows.push(row);row=[];f="";}else f+=c;}
  if(f.length||row.length){row.push(f.replace(/\r$/,""));rows.push(row);} return rows;
}
function typed(v,h){if(v==="")return null;if(["first_signal_date","last_exit_date","signal_date","entry_date","exit_date"].includes(h)){const d=new Date(`${v}T00:00:00`);return Number.isNaN(d.getTime())?v:d;}if(!/strategy|version|source|family|note|definition|state|status|categor|variant|evidence|why|project|ticker/i.test(h)){const n=Number(v);if(Number.isFinite(n))return n;}return v;}
async function load(name){const rows=csv(await fs.readFile(path.join(root,"results",name),"utf8"));const h=rows[0].map(x=>x.replace(/^\uFEFF/,""));return {h,rows:rows.slice(1).filter(r=>r.length>1).map(r=>h.map((x,i)=>typed(r[i]??"",x)))};}

const res=await load(`expanded_strategy_results_${stamp}.csv`);
const miss=await load(`remaining_unexecuted_strategies_${stamp}.csv`);
const ov=await load(`pre_expansion_portfolio_signal_overlap_${stamp}.csv`);
const pairs=await load(`pre_expansion_portfolio_pairwise_overlap_${stamp}.csv`);
const rerun=await load(`rerun_missing_external_trade_records_${stamp}.csv`);
const rebuilt=await load(`reconstructed_imported_selected_trade_records_${stamp}.csv`);
const current=await load(`restored_current_selected_trade_records_${stamp}.csv`);
const staticReplay=await load(`restored_replayable_static_trade_records_${stamp}.csv`);
const s8Continuous=await load(`restored_s8_continuous_trade_records_${stamp}.csv`);
const excluded=await load(`excluded_no_sell_dca_neversell_${stamp}.csv`);
const expandedTrades=await load(`expanded_actual_trade_records_${stamp}.csv`);
const analysisSummary=await load(`strategy_analysis_summary_${stamp}.csv`);
const priorityReview=await load(`strategy_priority_review_${stamp}.csv`);
const includedInventory=await load(`included_strategy_inventory_${stamp}.csv`);
const notIncludedInventory=await load(`not_included_strategy_inventory_${stamp}.csv`);
const wb=Workbook.create();
const summary=wb.worksheets.add("요약"); const analysis=wb.worksheets.add("결과 분석");
const inventory=wb.worksheets.add("전략 포함 현황"); const results=wb.worksheets.add("결과표");
const missing=wb.worksheets.add("미실행 전략리스트"); const overlap=wb.worksheets.add("반영 전 중복진단");
const sources=wb.worksheets.add("기준과 출처");
for(const s of [summary,analysis,inventory,results,missing,overlap,sources])s.showGridLines=false;
summary.tabColor="#17365D"; analysis.tabColor="#2F75B5"; inventory.tabColor="#4472C4"; results.tabColor="#2F75B5"; missing.tabColor="#C65911"; overlap.tabColor="#7F6000"; sources.tabColor="#7F8C8D";

summary.getRange("A2:H2").merge(); summary.getRange("A2").values=[["미실행 전략 복원 및 결과 통합"]];
summary.getRange("A4:B12").values=[
  ["항목","결과"],["기존 결과표",344],["새로 반영한 전략·버전",res.rows.length-344],["확대 결과표",res.rows.length],
  ["과거 코드 재실행 거래",rerun.rows.length],["선택 장부 필드 복원 거래",rebuilt.rows.length],
  ["개별 전략 후보·원장 재실행",current.rows.length+staticReplay.rows.length+s8Continuous.rows.length],["DCA·never-sell 제외 항목",excluded.rows.length],
  ["통합 실제 매매",expandedTrades.rows.length]
];
summary.getRange("D4:H10").values=[
  ["해석","내용",null,null,null],
  ["진단 범위","복원 전 실제 선택 거래의 동일 ticker·signal date 중복",null,null,null],
  ["높은 독립성","TRENDBREAK_TREND 100%, S26 dip 99.4% 고유 신호",null,null,null],
  ["동시신호가 강했던 쌍","S3/S8, RMSE2/TKFIB는 중복 거래 평균이 각 고유 거래보다 높음",null,null,null],
  ["동시신호가 약했던 전략","S13은 중복 거래 평균이 고유 거래보다 낮음",null,null,null],
  ["남은 미해결",miss.rows.filter(r=>r[miss.h.indexOf("recovery_state")]==="REMAINS_UNRESOLVED").length,null,null,null],
  ["후속 평가","모든 전략을 섞는 통합 포트폴리오 분석은 미실행",null,null,null]
];
summary.getRange("A13:H19").values=[
  ["추가 평가에 필요한 공통 가정",null,null,null,null,null,null,null],
  ["1","공통 초기자본과 전략별 배분",null,null,null,null,null,null],
  ["2","복수 전략의 동일 종목·동일일 신호 처리",null,null,null,null,null,null],
  ["3","최대 동시보유와 종목별 상한",null,null,null,null,null,null],
  ["4","공통 비용·슬리피지·기간·유니버스",null,null,null,null,null,null],
  ["5","다중 버전의 대표 버전 선정 기준",null,null,null,null,null,null],
  ["주의","현재 중복 진단은 포트폴리오 NAV·CAGR·MDD 평가가 아님",null,null,null,null,null,null]
];

function tableSheet(s,title,data,start=5){const cols=data.h.length;const end=start+data.rows.length;s.getRangeByIndexes(1,0,1,cols).merge();s.getCell(1,0).values=[[title]];s.getRangeByIndexes(start-1,0,data.rows.length+1,cols).values=[data.h,...data.rows];s.freezePanes.freezeRows(start);s.freezePanes.freezeColumns(1);const hr=s.getRangeByIndexes(start-1,0,1,cols);hr.format={fill:"#17365D",font:{name:"Arial",size:10,bold:true,color:"#FFFFFF"},horizontalAlignment:"center",verticalAlignment:"center",wrapText:true};s.getRangeByIndexes(start,0,data.rows.length,cols).format={font:{name:"Arial",size:9,color:"#222222"},verticalAlignment:"center"};s.getRangeByIndexes(0,0,start+data.rows.length,cols).format.columnWidth=16;for(let i=0;i<cols;i++){if(/strategy|version|note|reason|evidence|definition|variant/i.test(data.h[i]))s.getRangeByIndexes(0,i,start+data.rows.length,1).format.columnWidth=34;if(/date/i.test(data.h[i]))s.getRangeByIndexes(start,i,data.rows.length,1).format.numberFormat="yyyy-mm-dd";if(/return|contribution|share|jaccard/i.test(data.h[i]))s.getRangeByIndexes(start,i,data.rows.length,1).format.numberFormat="0.00%";} }
tableSheet(results,"확대 전략 결과표",res);
tableSheet(missing,"미실행 전략 상태",miss);
tableSheet(overlap,"미실행 전략 반영 전 신호 중복 진단",ov);
tableSheet(analysis,"개별 전략 결과 분석",priorityReview,16);
analysis.getRangeByIndexes(4,0,analysisSummary.rows.length+1,analysisSummary.h.length).values=[analysisSummary.h,...analysisSummary.rows];
analysis.getRangeByIndexes(4,0,1,analysisSummary.h.length).format={fill:"#17365D",font:{name:"Arial",size:10,bold:true,color:"#FFFFFF"}};
analysis.getRange("A5:A14").format.columnWidth=38; analysis.getRange("B5:B14").format.columnWidth=16; analysis.getRange("C5:C14").format.columnWidth=52;
tableSheet(inventory,"전략 포함 및 미포함 현황",includedInventory);
const notIncludedStart=includedInventory.rows.length+9;
inventory.getRangeByIndexes(notIncludedStart-1,0,notIncludedInventory.rows.length+1,notIncludedInventory.h.length).values=[notIncludedInventory.h,...notIncludedInventory.rows];
inventory.getRangeByIndexes(notIncludedStart-1,0,1,notIncludedInventory.h.length).format={fill:"#C65911",font:{name:"Arial",size:10,bold:true,color:"#FFFFFF"},wrapText:true};
inventory.getRangeByIndexes(notIncludedStart,0,notIncludedInventory.rows.length,notIncludedInventory.h.length).format={font:{name:"Arial",size:9,color:"#222222"},verticalAlignment:"center"};
const pairStart=ov.rows.length+9;overlap.getRangeByIndexes(pairStart-1,0,pairs.rows.length+1,pairs.h.length).values=[pairs.h,...pairs.rows];
overlap.getRangeByIndexes(pairStart-1,0,1,pairs.h.length).format={fill:"#7F6000",font:{name:"Arial",size:10,bold:true,color:"#FFFFFF"},horizontalAlignment:"center"};

sources.getRange("A2:D2").merge();sources.getRange("A2").values=[["기준과 출처"]];
sources.getRange("A5:B17").values=[
  ["출처","용도"],["기존 통합 결과표","344개 중복 제거 결과"],["과거 전략 코드","canonical 설정 재실행"],
  ["honest_walkforward_trades.csv","포인트인타임 선택 장부"],["capacity_journal_best.json","S21-S24 최종 선택 장부"],
  ["저장 후보 거래와 전략별 정책 요약","Channel/Bollinger·RMSE 조합·Top5 조합 선택 장부 재생"],
  ["s8_exit_continuous_trade_ledger.csv","S8 continuous exit 완료 매수·매도 연결"],
  ["과거 US parquet 캐시","signal date와 체결가 복원"],["계산식","trade_return = exit_price / entry_price - 1"],
  ["보유일","ticker 거래 세션 기준 entry_date에서 exit_date까지 거리"],
  ["Top 5% Contribution","상위 ceil(N×5%) trade_return 합 / 전체 trade_return 합"],
  ["제외 원칙","DCA·never-sell은 사용자 요청으로 미실행 목록에서도 삭제"],
  ["후속 평가","사용자 승인 후에만 실행"]
];

for(const s of [summary,analysis,inventory,results,missing,overlap,sources]){s.getRange("A2:Z2").format.font={name:"Arial",size:15,bold:true,color:"#17365D"};}
summary.getRange("A4:B4").format={fill:"#17365D",font:{name:"Arial",bold:true,color:"#FFFFFF"}};
summary.getRange("D4:H4").format={fill:"#17365D",font:{name:"Arial",bold:true,color:"#FFFFFF"}};
summary.getRange("A13:H13").format={fill:"#D9EAF7",font:{name:"Arial",bold:true,color:"#17365D"}};
summary.getRange("A1:H20").format.font.name="Arial";summary.getRange("A1:A20").format.columnWidth=24;summary.getRange("B1:B20").format.columnWidth=35;summary.getRange("D1:D20").format.columnWidth=25;summary.getRange("E1:E20").format.columnWidth=70;
sources.getRange("A5:B5").format={fill:"#17365D",font:{name:"Arial",bold:true,color:"#FFFFFF"}};sources.getRange("A1:A17").format.columnWidth=34;sources.getRange("B1:B17").format.columnWidth=70;

wb.recalculate(); await fs.mkdir(outDir,{recursive:true}); const x=await SpreadsheetFile.exportXlsx(wb);await x.save(outPath);
console.log((await wb.inspect({kind:"table",range:"요약!A2:H19",include:"values,formulas",tableMaxRows:20,tableMaxCols:8,maxChars:8000})).ndjson);
console.log((await wb.inspect({kind:"match",searchTerm:"#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!",options:{useRegex:true,maxResults:300},summary:"formula error scan",maxChars:3000})).ndjson);
const reopened=await SpreadsheetFile.importXlsx(await FileBlob.load(outPath));console.log((await reopened.inspect({kind:"table",range:"요약!A4:B12",include:"values,formulas",tableMaxRows:10,tableMaxCols:2,maxChars:3000})).ndjson);console.log(`OUTPUT=${outPath}`);
