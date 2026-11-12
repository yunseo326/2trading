const fs=require('node:fs'),assert=require('node:assert/strict');
const {JSDOM,VirtualConsole}=require('./results/qa_node/node_modules/jsdom');
function page(html,book){
 const errors=[],downloads=[];const vc=new VirtualConsole();vc.on('jsdomError',e=>errors.push(e.message));
 const dom=new JSDOM(html,{url:'https://example.test/reports/dashboard.html',runScripts:'dangerously',virtualConsole:vc,
  beforeParse(w){if(book)w.localStorage.setItem('best5_portfolio_v1',JSON.stringify(book));
   w.Blob=class {constructor(parts){this.text=parts.join('');downloads.push(this.text)}};
   w.URL.createObjectURL=()=> 'blob:test';w.URL.revokeObjectURL=()=>{};
   w.HTMLAnchorElement.prototype.click=function(){downloads.push(this.download)};
  }});
 return {w:dom.window,d:dom.window.document,errors,downloads};
}
const p=page(fs.readFileSync('reports/best5-daily-dashboard.html','utf8'));
const payload=JSON.parse(p.d.querySelector('#payload').textContent);
const sample=payload.journal.find(x=>x.ticker==='MRNA'&&x.strategy==='S8')||payload.journal[0];
const matching=payload.journal.filter(x=>x.ticker===sample.ticker);
const selected=matching.filter(x=>x.strategy===sample.strategy);
assert.deepEqual(p.errors,[]);
assert.ok(p.d.querySelector('#asof').textContent.includes(payload.as_of));
p.d.querySelector('[data-panel="history"]').click();
assert.equal(p.d.querySelector('#history').hidden,false);
p.d.querySelector('#q').value=sample.ticker;p.d.querySelector('#q').dispatchEvent(new p.w.Event('input'));
assert.equal(p.d.querySelectorAll('#journal tbody tr').length,matching.length);
p.d.querySelector('#strategy').value=sample.strategy;p.d.querySelector('#strategy').dispatchEvent(new p.w.Event('change'));
assert.equal(p.d.querySelectorAll('#journal tbody tr').length,selected.length);
p.d.querySelector('#download').click();
assert.ok(p.downloads[0].startsWith('\ufeffstrategy,ticker,'));
assert.ok(p.downloads[0].includes(`"${sample.strategy}","${sample.ticker}"`));
assert.equal(p.downloads[0].split('\r\n').length,selected.length+1);
assert.equal(p.downloads[1],`best5-trades-${payload.as_of}.csv`);
p.d.querySelector('[data-panel="compare"]').click();
assert.equal(p.d.querySelectorAll('#comparison tbody tr').length,3);
p.d.querySelector('#window').selectedIndex=7;p.d.querySelector('#window').dispatchEvent(new p.w.Event('change'));
assert.equal(p.d.querySelectorAll('#comparison tbody tr').length,3);
p.d.querySelector('[data-panel="daily"]').click();
p.d.querySelectorAll('#holds thead button')[2].click();
assert.equal([...p.d.querySelectorAll('#holds tbody tr')].filter(r=>r.cells.length===10).length,payload.holds.length);
const fixture={
 'S8|ZZTEST|2020-01-01':{decision:'bought',qty:2,buyPrice:10,buyDate:'2020-01-02',status:'holding'},
 'S3|ZZSOLD|2020-01-01':{decision:'bought',qty:2,buyPrice:15,buyDate:'2020-01-02',status:'sold',sellPrice:20}
};
const rec=fs.readFileSync('reports/best5_recommendation_manager.html','utf8');
const r=page(rec,fixture);
assert.deepEqual(r.errors,[]);
assert.equal(r.d.querySelectorAll('#hb tr').length,2,'Saved older records must survive outside the recommendation array');
assert.match(r.d.querySelector('#hb').textContent,/ZZTEST/);
assert.equal(r.d.querySelector('#pnl').textContent,'+10.00 (33.33%)','Unknown current price must not create a fake loss');
const empty=page(rec.replace(/const R=\[.*?\],K=/s,'const R=[],K='),fixture);
assert.deepEqual(empty.errors,[]);
assert.equal(empty.d.querySelectorAll('#hb tr').length,2,'All recommendations may disappear without hiding the book');
assert.equal(empty.d.querySelector('#nRec').textContent,'0');
const t=page(fs.readFileSync('reports/best5-daily-trades.html','utf8'));
const journalPayload=JSON.parse(t.d.querySelector('#payload').textContent);
assert.deepEqual(t.errors,[]);
assert.deepEqual(journalPayload.journal,payload.journal,'Standalone page must use the identical validated trading snapshot');
assert.ok(t.d.querySelector('#asof').textContent.includes(payload.as_of));
t.d.querySelector('#q').value=sample.ticker;t.d.querySelector('#q').dispatchEvent(new t.w.Event('input'));
assert.equal(t.d.querySelectorAll('#journal tr[data-trade-id]').length,matching.length);
t.d.querySelector('#strategy').value=sample.strategy;t.d.querySelector('#strategy').dispatchEvent(new t.w.Event('change'));
assert.equal(t.d.querySelectorAll('#journal tr[data-trade-id]').length,selected.length);
t.d.querySelector('#download').click();
assert.equal(t.downloads[0].split('\r\n').length,selected.length+1);
assert.equal(t.downloads[1],`best5-daily-trades-${payload.as_of}.csv`);
t.d.querySelector('#reset').click();
t.d.querySelector('#status').value='보유';t.d.querySelector('#status').dispatchEvent(new t.w.Event('change'));
const openRows=[...t.d.querySelectorAll('#journal tr[data-trade-id]')];
assert.equal(openRows.length,journalPayload.journal.filter(x=>x.open_at_end).length);
assert.ok(openRows.every(r=>r.cells[4].textContent==='–'&&r.cells[8].textContent==='–'),'Open trades must never fabricate an exit');
t.d.querySelector('#q').value='NO_SUCH_TICKER_123';t.d.querySelector('#q').dispatchEvent(new t.w.Event('input'));
assert.equal(t.d.querySelectorAll('#journal tr[data-trade-id]').length,0);
t.d.querySelector('#reset').click();
assert.equal(t.d.querySelectorAll('#journal tr[data-trade-id]').length,journalPayload.journal.length);
for(const result of ['익절','손절','본전']){
 t.d.querySelector('#result').value=result;t.d.querySelector('#result').dispatchEvent(new t.w.Event('change'));
 const expected=journalPayload.journal.filter(x=>!x.open_at_end&&x.exit_result===result);
 assert.equal(t.d.querySelectorAll('#journal tr[data-trade-id]').length,expected.length);
 assert.ok([...t.d.querySelectorAll('#journal tr[data-trade-id]')].every(r=>r.cells[12].textContent.startsWith(result+' · ')));
}
for(const x of journalPayload.journal){
 assert.equal(x.exit_result,x.open_at_end?'보유':x.pnl>1e-8?'익절':x.pnl < -1e-8?'손절':'본전');
}
t.d.querySelector('#reset').click();

const activeRec=r.w.eval('R')[0];
const activeKey=[activeRec.strategy,activeRec.ticker,activeRec.signal_date].join('|');
const outcomeBook={
 'S8|ZZPROFIT|2020-01-01':{decision:'bought',qty:2,buyPrice:10,status:'sold',sellPrice:20},
 'S8|ZZLOSS|2020-01-01':{decision:'bought',qty:2,buyPrice:20,status:'sold',sellPrice:10},
 'S8|ZZFLAT|2020-01-01':{decision:'bought',qty:2,buyPrice:10,status:'sold',sellPrice:10},
 [activeKey]:{decision:'bought',qty:2,buyPrice:10,status:'sold',sellPrice:null}
};
const outcomes=page(rec,outcomeBook);
assert.deepEqual(outcomes.errors,[]);
assert.equal(outcomes.d.querySelectorAll('#hb .exit-profit').length,1);
assert.equal(outcomes.d.querySelectorAll('#hb .exit-loss').length,1);
assert.equal(outcomes.d.querySelectorAll('#hb .exit-flat').length,1);
const unknown=[...outcomes.d.querySelectorAll('#hb tr')].find(row=>row.cells[0].textContent===activeRec.ticker);
assert.match(unknown.cells[8].textContent,/매도 · 가격 미확정/);
assert.equal(unknown.cells[10].textContent,'–','Missing exit price must not use the current quote as a realised exit');
assert.equal(outcomes.d.querySelector('#pnl').textContent,'+0.00 (0.00%)');
outcomes.w.close();

fs.writeFileSync('results/best5_frontend_qa.json',JSON.stringify({status:'PASS',checks:['tabs','ticker and strategy filters','CSV content','comparison periods','holding sort','older book persistence','unknown quote handling','empty recommendation book']},null,2));
console.log('PASS: dashboard filters, CSV content, comparison tabs, strategy sort and persisted personal book.');
p.w.close();r.w.close();empty.w.close();t.w.close();
