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
fs.writeFileSync('results/best5_frontend_qa.json',JSON.stringify({status:'PASS',checks:['tabs','ticker and strategy filters','CSV content','comparison periods','holding sort','older book persistence','unknown quote handling','empty recommendation book']},null,2));
console.log('PASS: dashboard filters, CSV content, comparison tabs, strategy sort and persisted personal book.');
p.w.close();r.w.close();empty.w.close();
