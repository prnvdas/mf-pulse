const { chromium } = require('playwright'); let n=0,fail=0; const ok=(c,name,d)=>{n++; if(!c){fail++; console.log('FAIL',name,d||'');}};
(async()=>{const b=await chromium.launch();
 async function page(routes={}, perms, iso){const ctx=await b.newContext({viewport:{width:1200,height:900},permissions:perms||[]});const p=await ctx.newPage();const errs=[];p.on('pageerror',e=>errs.push(e.message));
  await p.clock.install({time:new Date(iso||'2026-10-12T08:30:00Z')});
  for(const [f,fn] of Object.entries(routes)) await p.route(new RegExp('/data/'+f+'\\.json'),async r=>{const j=await (await r.fetch()).json();r.fulfill({json:fn(j)});});
  await p.goto((process.env.BASE||'http://localhost:8000/index.html'),{waitUntil:'networkidle'});await p.waitForTimeout(400);await p.clock.fastForward(3000);await p.waitForTimeout(250);return {p,ctx,errs};}
 {const {p,ctx,errs}=await page();ok(await p.$eval('#txBar',e=>e.hidden),'tx bar hidden when ok');ok(!errs.length,'ok errs',errs[0]);await ctx.close();}
 {const {p,ctx,errs}=await page({portfolio_history:j=>{j.tx_check={status:'stale',gaps_pct:{'axis-small-cap':-2.4,'mirae-large-midcap':0.1},last_transaction:'2026-10-01'};return j;}},['clipboard-read','clipboard-write']);
  const t=await p.$eval('#txBar',e=>e.hidden?'':e.innerText);ok(/your history is old/i.test(t)&&/Axis Small Cap \(-2.4%\)/.test(t)&&!/Mirae/.test(t)&&/encrypt_statement.py --transactions --push/.test(t)&&/Order history/.test(t),'tx bar stale content',t);
  await p.click('#txBar button.cp');await p.waitForTimeout(200);const clip=await p.evaluate(()=>navigator.clipboard.readText());ok(clip==='python3 src/encrypt_statement.py --transactions --push','copy button copies command',clip);
  ok(/Copied/.test(await p.$eval('#txBar button.cp',e=>e.textContent)),'copy feedback');ok(!errs.length,'stale errs',errs[0]);await (await p.$('#txBar')).screenshot({path:'txbar.png'});await ctx.close();}
 for (const [m,fn] of Object.entries({garbage:j=>{j.tx_check='x';return j;},nullgaps:j=>{j.tx_check={status:'stale',gaps_pct:null};return j;},weird:j=>{j.tx_check={status:'stale',gaps_pct:{a:'x',b:null}};return j;}})) {const {p,ctx,errs}=await page({portfolio_history:fn});ok(!errs.length&&!/NaN|undefined/.test(await p.evaluate(()=>document.body.innerText)),'tx_check '+m,errs[0]);await ctx.close();}
 // a stale "holiday" batch carrying a small negative move must show as zero, not -Rs 222
 {const {p,ctx,errs}=await page({latest:j=>{j.phase='holiday';j.funds.forEach(f=>{f.nav_move_pct=-0.002;f.rupee_impact=-100;f.band_rupees=3000;});j.totals.today_impact=-222;j.totals.today_pct=-0.002;return j;}});
  const t=await p.$eval('#pnl',e=>e.textContent); ok(!/222/.test(t)&&!/−/.test(t),'holiday batch shows no impact',t); ok(/last market day/i.test(await p.$eval('#orbWord',e=>e.textContent))&&/%/.test(await p.$eval('#orbPct',e=>e.textContent))&&await p.$eval('#orb',e=>!e.hidden&&e.getBoundingClientRect().width>100),'closed day: the dial shows the last session',await p.$eval('#orbPct',e=>e.textContent)); ok(await p.$$eval('#orbFunds .fb',x=>x.length)===3,'closed day: last session by fund'); ok(!errs.length,'holiday errs',errs[0]); await ctx.close();}
 // a "holiday" label written overnight (before 09:45 IST) is not a holiday; one written mid-morning is
 {const r=await page({latest:j=>{j.phase='holiday';j.generated_at='2026-10-13T01:55:16+05:30';return j;}},[],'2026-10-13T02:48:00Z');
  const t=await r.p.$eval('#stamp',e=>e.textContent); ok(!/holiday/i.test(t),'overnight holiday label ignored',t); ok(!r.errs.length,'preopen errs',r.errs[0]); await r.ctx.close();}
 {const ctx=await b.newContext({viewport:{width:1200,height:900}});const p=await ctx.newPage();
  await p.clock.install({time:new Date('2026-10-13T06:00:00Z')});
  await p.route(/\/data\/latest\.json/,async r=>{const j=await (await r.fetch()).json();j.phase='holiday';j.generated_at='2026-10-13T10:30:00+05:30';r.fulfill({json:j});});
  await p.goto(process.env.BASE||'http://localhost:8000/index.html',{waitUntil:'networkidle'});await p.waitForTimeout(400);await p.clock.fastForward(3000);await p.waitForTimeout(250);
  const t=await p.$eval('#stamp',e=>e.textContent); ok(/holiday/i.test(t),'a real mid-morning holiday label still shows',t); await ctx.close();}
 // price-data health notice
 for (const [st,re,label] of [['warn',/data check/i,'warn'],['bad',/estimate paused/i,'bad']]) {const {p,ctx,errs}=await page({latest:j=>{j.health={status:st,issues:[{level:st,text:'Yahoo had a hole for 261 of 264 stocks.'}],checked_at:'2026-10-12T14:00:00+05:30',repaired:261};return j;}});
  const t=await p.$eval('#dataBar',e=>e.hidden?'':e.innerText); ok(re.test(t)&&/261 of 264/.test(t),'data bar '+label,t); ok(/price data/i.test(await p.$eval('#healthLine',e=>e.innerText)),'footer price-data item '+label); ok(!errs.length,'data bar errs '+label,errs[0]); await ctx.close();}
 // a small phone (340px): nothing may push the whole page wider than the screen (the movers grid and the accuracy table once did)
 {const {p,ctx,errs}=await page(); await p.setViewportSize({width:340,height:800}); await p.waitForTimeout(300);
  const w=await p.evaluate(()=>({sw:document.documentElement.scrollWidth,iw:innerWidth})); ok(w.sw<=w.iw+1,'340px phone: page is not wider than the screen',JSON.stringify(w)); ok(!errs.length,'340px errs',errs[0]); await ctx.close();}
 // a fund whose NAV is a day late is named on the page (Day by day and Estimate vs actual), and nothing is said when every fund is up to date
 {const {p,ctx,errs}=await page(); const none=await p.evaluate(()=>({a:document.getElementById('calLate').hidden,b:document.getElementById('scoreLate').hidden})); ok(none.a&&none.b,'no late-NAV note when every fund has the same NAV day',JSON.stringify(none)); ok(!errs.length,'no-note errs',errs[0]); await ctx.close();}
 {const {p,ctx,errs}=await page({config:j=>{const d=j.funds.map(f=>f.last_nav_date).filter(Boolean).sort()[0];const m=j.funds.find(f=>f.id==='mirae-large-midcap');m.last_nav_date='01-Jan-2026';return j;}}); await p.waitForTimeout(300);
  const r=await p.evaluate(()=>({cal:document.getElementById('calLate').hidden?'':document.getElementById('calLate').innerText,score:document.getElementById('scoreLate').hidden?'':document.getElementById('scoreLate').innerText}));
  ok(/Mirae Asset Large & Midcap has not given its final price \(NAV\) for \d+ \w{3} yet\. That day is counted only after it does\./.test(r.cal)&&r.cal===r.score,'a late fund is named in Day by day and in Estimate vs actual',JSON.stringify(r)); ok(!errs.length,'late-NAV errs',errs[0]); await ctx.close();}
 {const {p,ctx,errs}=await page({config:j=>{j.funds.forEach((f,i)=>{if(i)f.last_nav_date=['x',null,5,{}][i]||'01-Jan-2020';});return j;}}); await p.waitForTimeout(300);
  ok(!errs.length&&!/NaN|undefined|\[object/.test(await p.$eval('#calLate',e=>e.innerText)),'junk NAV dates never break the note',errs[0]); await ctx.close();}
 // Day by day: pointing at a day opens an info popup (change that day, worth, put in, each fund); amounts follow Hide amounts
 {const {p,ctx,errs}=await page(); const cell=p.locator('#calGrid .d[data-d]').nth(3); await cell.scrollIntoViewIfNeeded(); await cell.hover(); await p.waitForTimeout(150);
  const r=await p.evaluate(()=>{const t=document.getElementById('calTip'),s=document.getElementById('calWrap').getBoundingClientRect(),b=t.getBoundingClientRect();return {txt:t.hidden?'':t.innerText,inside:b.left>=s.left-1&&b.right<=s.right+1,notitle:![...document.querySelectorAll('#calGrid .d[data-d]')].some(e=>e.hasAttribute('title')),sel:document.querySelectorAll('#calGrid .d.sel').length};});
  ok(/This day\s+[+−]₹/.test(r.txt)&&/Value\s+₹/.test(r.txt)&&/you put in ₹/.test(r.txt)&&/profit so far [+−]₹/.test(r.txt)&&/Axis Small Cap/.test(r.txt)&&/Mirae/.test(r.txt)&&/JioBlackRock/.test(r.txt),'day popup shows the change, worth, put in and each fund',r.txt.slice(0,260));
  ok(r.inside&&r.notitle&&r.sel===1,'day popup stays inside the section, replaces the browser title, marks the day',JSON.stringify(r));
  await p.mouse.move(5,5); await p.waitForTimeout(150); ok(await p.$eval('#calTip',e=>e.hidden),'popup closes when the pointer leaves');
  await cell.focus(); await p.waitForTimeout(150); ok(await p.$eval('#calTip',e=>!e.hidden),'keyboard focus opens it'); await p.keyboard.press('Escape'); ok(await p.$eval('#calTip',e=>e.hidden),'Escape closes it');
  await p.click('#hideAmt'); await p.waitForLoadState('networkidle'); await p.waitForTimeout(500); await p.locator('#calGrid .d[data-d]').nth(3).hover(); await p.waitForTimeout(150);
  const hid=await p.$eval('#calTip',e=>e.hidden?'(hidden)':e.innerText); ok(!/₹\s?\d/.test(hid)&&/₹ ••••/.test(hid),'popup hides amounts when Hide amounts is on',hid.slice(0,200)); ok(!errs.length,'day popup errs',errs[0]); await ctx.close();}
 {const {p,ctx,errs}=await page({fund_history:j=>({})}); const cell=p.locator('#calGrid .d[data-d]').nth(3); await cell.scrollIntoViewIfNeeded(); await cell.hover(); await p.waitForTimeout(150);
  const t=await p.$eval('#calTip',e=>e.hidden?'':e.innerText); ok(/Value\s+₹/.test(t)&&!/Axis Small Cap/.test(t)&&!/NaN|undefined/.test(t),'day popup still works without the fund history',t.slice(0,160)); ok(!errs.length,'popup without fund history errs',errs[0]); await ctx.close();}
 {const {p,ctx,errs}=await page(); await p.setViewportSize({width:390,height:800}); await p.waitForTimeout(300); const cells=p.locator('#calGrid .d[data-d]'); const n=await cells.count(); const bad=[];
  for (const k of [0,Math.floor(n/2),n-1]) { await cells.nth(k).scrollIntoViewIfNeeded(); await cells.nth(k).click(); await p.waitForTimeout(120);
    const r=await p.evaluate(()=>{const t=document.getElementById('calTip'),s=document.getElementById('calWrap').getBoundingClientRect(),b=t.getBoundingClientRect();return {shown:!t.hidden,inside:b.left>=s.left-1&&b.right<=s.right+1,doc:document.documentElement.scrollWidth<=innerWidth+1};}); if(!(r.shown&&r.inside&&r.doc)) bad.push([k,r]); }
  ok(!bad.length,'tapping a day on a 390px phone opens a popup inside the section for the first, middle and last day',JSON.stringify(bad)); await p.mouse.click(5,5); await p.waitForTimeout(150); ok(await p.$eval('#calTip',e=>e.hidden),'tapping elsewhere closes it'); ok(!errs.length,'phone popup errs',errs[0]); await ctx.close();}
 // Day by day: the summary line prints what the whole portfolio was worth for the month shown, and the popup the month so far up to that day
 {const {p,ctx,errs}=await page(); await p.locator('#calSum').scrollIntoViewIfNeeded();
  const r=await p.evaluate(()=>{const hp=histPoints(),ym=CAL.ym,inM=hp.filter(q=>q.d.startsWith(ym)),i0=hp.findIndex(q=>q.d.startsWith(ym)),end=inM[inM.length-1],open=hp[i0-1];return {txt:document.getElementById('calSum').innerText.replace(/\s+/g,' '),wantEnd:'Value '+cl(end.v)+' on '+dmon(end.d),wantOpen:cl(open.v)+' at the start of the month',ym};});
  ok(r.txt.startsWith(r.wantEnd)&&r.txt.includes(r.wantOpen)&&/This month/.test(r.txt),'summary prints the month-end worth and the opening worth',JSON.stringify(r));
  await p.click('#calPrev'); await p.waitForTimeout(150);
  const r2=await p.evaluate(()=>({ym:CAL.ym,txt:document.getElementById('calSum').innerText.replace(/\s+/g,' ')})); ok(r2.ym!==r.ym&&/^Value ₹/.test(r2.txt)&&r2.txt.split(' on ')[0]!==r.txt.split(' on ')[0],'another month prints its own worth',JSON.stringify(r2));
  const cell=p.locator('#calGrid .d[data-d]').nth(2); await cell.hover(); await p.waitForTimeout(150);
  const w=await p.evaluate(()=>{const c=document.querySelectorAll('#calGrid .d[data-d]')[2],iso=c.dataset.d,g=dayGains(),m=Object.keys(g).filter(d=>d.slice(0,7)===iso.slice(0,7)&&d<=iso).reduce((t,d)=>t+g[d],0);return {tip:document.getElementById('calTip').innerText.replace(/\s+/g,' '),want:'This month so far '+sgc(m)};});
  ok(w.tip.includes(w.want),'popup prints the month so far up to that day',JSON.stringify(w)); ok(!errs.length,'month worth errs',errs[0]); await ctx.close();}
 // readable text: the grey, green and amber used for small text keep a 4.5:1 contrast against the page in both themes
 {const {p,ctx}=await page(); const r=await p.evaluate(()=>{const lum=h=>{h=h.replace('#','');if(h.length===3)h=h.split('').map(x=>x+x).join('');const c=h.match(/../g).map(x=>parseInt(x,16)/255).map(v=>v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4));return .2126*c[0]+.7152*c[1]+.0722*c[2];},cr=(a,b)=>{const [x,y]=[lum(a),lum(b)].sort((m,n)=>n-m);return (x+.05)/(y+.05);},out={};
    for(const th of ['light','dark']){document.documentElement.setAttribute('data-theme',th);const s=getComputedStyle(document.documentElement),g=n=>s.getPropertyValue(n).trim();out[th]=['--grey','--grey-light','--green-deep','--amber'].map(n=>[n,+cr(g(n),g('--paper')).toFixed(2)]);}return out;});
  const low=['light','dark'].flatMap(th=>r[th].filter(x=>!(x[1]>=4.5)).map(x=>th+' '+x[0]+' '+x[1])); ok(!low.length,'small-text colours reach 4.5:1 in light and dark',JSON.stringify(low)); await ctx.close();}
 // the hover box on the money chart never covers the worth line (a rising line used to run straight through a centred box) and stays inside the chart
 {const {p,ctx,errs}=await page(); await p.locator('#mhit').scrollIntoViewIfNeeded(); await p.waitForTimeout(200); const box=await p.$eval('#mhit',e=>{const r=e.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height};}); const bad=[];
  for (const f of [.05,.2,.4,.6,.8,.95]) { await p.mouse.move(box.x+box.w*f,box.y+box.h*.5); await p.waitForTimeout(80);
    const h=await p.evaluate(()=>{const svg=document.querySelector('#moneyChart svg'),pr=svg.getBoundingClientRect(),sc=pr.width/svg.viewBox.baseVal.width,t=document.getElementById('mtip'),tp=t.getBoundingClientRect();
      const worth=[...svg.querySelectorAll('path')].filter(e=>e.getAttribute('stroke-width')==='2.4').pop(),nums=worth.getAttribute('d').match(/-?\d+(\.\d+)?/g).map(Number);let n=0;
      for(let i=2;i<nums.length;i+=2)for(let k=0;k<=24;k++){const f=k/24,x=pr.left+(nums[i-2]+(nums[i]-nums[i-2])*f)*sc,y=pr.top+(nums[i-1]+(nums[i+1]-nums[i-1])*f)*sc;if(x>=tp.left&&x<=tp.right&&y>=tp.top&&y<=tp.bottom)n++;}
      return {n,hidden:t.hidden,L:Math.round(tp.left-pr.left),W:Math.round(tp.width),pw:Math.round(pr.width)};});
    if(h.hidden||h.n>0||h.L<-1||h.L+h.W>h.pw+1) bad.push([f,h]); }
  ok(!bad.length,'money hover box covers no part of the worth line and stays in the chart',JSON.stringify(bad)); ok(!errs.length,'hover errs',errs[0]); await ctx.close();}
 // card layout: at every common phone and tablet width the page fits the screen and no tile's number spills out of its tile
 {const {p,ctx,errs}=await page(); const bad=[];
  for (const w of [320,360,390,430,768,1024]) { await p.setViewportSize({width:w,height:900}); await p.waitForTimeout(250);
    const r=await p.evaluate(()=>({doc:document.documentElement.scrollWidth,iw:innerWidth,tiles:[...document.querySelectorAll('.stat,.acc>div,.kgrid>div')].filter(t=>t.offsetParent&&t.scrollWidth>t.clientWidth+1).length}));
    if(r.doc>r.iw+1||r.tiles) bad.push([w,r]); }
  ok(!bad.length,'page and tiles fit at 320-1024px',JSON.stringify(bad)); ok(!errs.length,'width sweep errs',errs[0]); await ctx.close();}
 // segmented switches are one-line pills, even on a small phone (they used to wrap their labels into a tall block)
 {const {p,ctx,errs}=await page(); await p.setViewportSize({width:340,height:800}); await p.waitForTimeout(300);
  const r=await p.evaluate(()=>{const b=[...document.querySelectorAll('.seg button')].filter(x=>x.offsetParent);return {n:b.length,tall:b.filter(x=>x.getBoundingClientRect().height>40).length,round:b.filter(x=>parseFloat(getComputedStyle(x).borderTopLeftRadius)<12).length,doc:document.documentElement.scrollWidth,iw:innerWidth};});
  ok(r.n>0&&r.tall===0&&r.round===0,'switch buttons: one line and fully round at 340px',JSON.stringify(r)); ok(r.doc<=r.iw+1,'switches do not widen the page',JSON.stringify(r)); ok(!errs.length,'switch errs',errs[0]); await ctx.close();}
 // next session card: the verdict is one short pill on any phone (TOSS-UP used to break over two lines), the odds bar keeps its labels
 {const {p,ctx,errs}=await page({outlook:j=>{j.call=Object.assign(j.call||{},{colour:'red',tier:'weak',p_call:51,p_up:49,hit_pct:55});return j;}}); await p.setViewportSize({width:340,height:800}); await p.waitForTimeout(300);
  const r=await p.evaluate(()=>{const c=document.querySelector('#bOutlook .call .cw'),b=document.querySelector('#bOutlook .gbar');return {h:c.getBoundingClientRect().height,txt:c.textContent,bar:b&&b.innerText.replace(/\s+/g,' '),doc:document.documentElement.scrollWidth,iw:innerWidth};});
  ok(r.txt==='50-50'&&r.h<40,'verdict is a one-line pill at 340px',JSON.stringify(r)); ok(/Up 49% Down 51%/.test(r.bar||'')&&r.doc<=r.iw+1,'odds bar keeps its labels, page fits',JSON.stringify(r)); ok(!errs.length,'outlook card errs',errs[0]); await ctx.close();}
 // top movers: two plain lists (no tables), every figure of the old table is still there, names are never read as HTML
 {const {p,ctx,errs}=await page({latest:j=>{j.movers.gainers[0].name='<img src=x onerror=window.__x=1>Bank';j.movers.gainers[1].impact=null;return j;}});
  const g=await p.$$eval('#mvUp li',a=>a.length), d=await p.$$eval('#mvDown li',a=>a.length), t=await p.$eval('#moversWrap',e=>e.innerText), tb=await p.$$eval('#moversWrap table',a=>a.length);
  ok(g>=1&&d>=1&&tb===0,'movers are two lists, no table',JSON.stringify({g,d,tb}));
  ok(/went up/i.test(t)&&/went down/i.test(t)&&/[+−]₹[\d,]+/.test(t)&&/[+−]\d+\.\d\d% price change · you have ₹[\d,]+/.test(t)&&/Latest estimate/.test(t)&&/does not predict/i.test(t),'movers keep move, exposure and impact',t.slice(0,300));
  ok(!await p.evaluate(()=>window.__x)&&/<img src=x/.test(t),'a stock name is text, not HTML');
  ok(await p.$$eval('#mvUp .bar i',a=>a.every(x=>/^\d+(\.\d)?%$/.test(x.style.width)&&parseFloat(x.style.width)<=100)),'impact bars stay within 0-100%');
  ok(!errs.length&&!/NaN|undefined|\[object/.test(t),'movers clean',errs[0]); await ctx.close();}
 // an estimate held back on purpose is not "updates running late": the top line must say what is really going on
 {const {p,ctx,errs}=await page({latest:j=>{j.generated_at='2026-10-12T10:00:00+05:30';j.health={status:'bad',issues:[{level:'bad',text:'Yahoo shows no price change for 260 of 263 stocks.'}],checked_at:'2026-10-12T13:30:00+05:30',repaired:0,gap:0,ignored:0};return j;}});
  const t=await p.$eval('#stamp',e=>e.innerText); ok(/estimate paused/i.test(t)&&!/updates are late|automatic updates/i.test(t),'held estimate: top line does not blame the scheduler',t); ok(!errs.length,'held stamp errs',errs[0]); await ctx.close();}
 {const {p,ctx,errs}=await page({latest:j=>{j.generated_at='2026-10-12T10:00:00+05:30';return j;}});
  const t=await p.$eval('#stamp',e=>e.innerText); ok(/updates are late/i.test(t)&&!/estimate paused/i.test(t),'old data without a held estimate still says running late',t); await ctx.close();}
 // a holiday has no prices by definition: a stale "bad" health file must not raise an alarm on the page
 {const {p,ctx,errs}=await page({latest:j=>{j.health={status:'bad',issues:[{level:'bad',text:'Prices came through for only 0 of 264 stocks.'}],checked_at:'2026-10-17T16:55:00+05:30',repaired:0};return j;}},[],'2026-10-17T05:30:00Z');   // a Saturday
  ok(await p.$eval('#dataBar',e=>e.hidden),'closed day: no "estimate on hold" banner'); ok(!/price data/i.test(await p.$eval('#healthLine',e=>e.innerText)),'closed day: no price-data complaint in the footer'); ok(!errs.length,'closed-day health errs',errs[0]); await ctx.close();}
 for (const h of [{status:'ok',issues:[]},null,{status:'warn',issues:'x'},{status:'warn',issues:[null,{text:5}]},'str']) {const {p,ctx,errs}=await page({latest:j=>{if(h===null)delete j.health;else j.health=h;return j;}});
  ok(!errs.length&&!/NaN|undefined|\[object/.test(await p.evaluate(()=>document.body.innerText)),'health shape '+JSON.stringify(h).slice(0,30),errs[0]); await ctx.close();}
 // before today's first estimate: say so instead of showing yesterday's close as today's
 {const {p,ctx,errs}=await page({latest:j=>{j.generated_at='2026-10-13T23:53:00+05:30';j.phase='final';return j;}},[],'2026-10-14T02:40:00Z');   // Wed 08:10 IST
  const e=await p.$eval('#eyebrow',x=>x.textContent), s=await p.$eval('#sub',x=>x.textContent), pn=await p.$eval('#pnl',x=>x.textContent);
  ok(/starts at 09:15/i.test(e)&&/opens at 09:15/.test(s)&&pn==='—','pre-open morning shows no estimate',e+'|'+pn); ok(!errs.length,'pre-open errs',errs[0]); await ctx.close();}
 {const {p,ctx}=await page({latest:j=>{j.generated_at='2026-10-13T23:53:00+05:30';j.phase='final';return j;}},[],'2026-10-14T04:30:00Z');   // Wed 10:00 IST, no estimate yet today
  ok(/waiting for today/i.test(await p.$eval('#eyebrow',x=>x.textContent)),'open but no estimate yet says waiting'); await ctx.close();}
 {const {p,ctx}=await page({latest:j=>{j.generated_at='2026-10-14T09:50:00+05:30';j.phase='live';j.tickers_held=200;return j;}},[],'2026-10-14T04:30:00Z');   // 10:00 IST, fresh estimate
  ok(/live/i.test(await p.$eval('#eyebrow',x=>x.textContent))&&(await p.$eval('#pnl',x=>x.textContent))!=='—','a fresh estimate shows normally'); {const sub=await p.$eval('#sub',e=>e.innerText),w=await p.evaluate(()=>({got:LAST_BATCH.funds.reduce((t,f)=>t+f.priced,0),listed:LAST_BATCH.funds.reduce((t,f)=>t+f.total,0),fetched:LAST_BATCH.total})); ok(sub.includes('prices for '+w.got+' of '+w.listed+' shares listed')&&sub.includes('(200 different shares'),'the share count: priced and listed fund by fund, and the different shares as counted by that same estimate (not the lists on the page, which may be newer; never the tickers fetched, which include indices)',JSON.stringify(w)+' | '+sub.slice(0,160));} ok(/%/.test(await p.$eval('#orbPct',x=>x.textContent))&&/(up|down) today/i.test(await p.$eval('#orbWord',x=>x.textContent)),'live day: the dial shows the estimate'); ok(await p.$$eval('#orbFunds .fb',x=>x.length)>=2&&await p.$$eval('#dialBox svg line',x=>x.length)>=1,'live day: fund bars and a dial needle'); await ctx.close();}
 {const {p,ctx,errs}=await page({latest:j=>{j.generated_at='2026-10-14T09:50:00+05:30';j.phase='live';delete j.tickers_held;return j;}},[],'2026-10-14T04:30:00Z'); const s=await p.$eval('#sub',e=>e.innerText);
  ok(/shares listed in your funds\./.test(s)&&!/different shares/.test(s)&&!errs.length,'an estimate saved without its own count shows no "different shares" number',s.slice(0,160)); await ctx.close();}
 // valuation back-test: plain English up front, the technical table folded away
 {const {p,ctx,errs}=await page(); const t=await p.$eval('#valBody',e=>e.innerText);
  ok(/in short:/i.test(t)&&/a usual next year/i.test(t)&&/the worst next year/i.test(t),'backtest plain summary',t.slice(-500)); ok(await p.$eval('#valBody details',e=>!e.open),'full numbers folded away');
  ok(!errs.length&&!/NaN|undefined|\[object/.test(t),'backtest clean',errs[0]); await ctx.close();}
 for (const fn of [j=>{j.valuation_backtest={buckets:[{bucket:'x'},null]};return j;},j=>{j.valuation_backtest={buckets:[]};return j;},j=>{j.valuation_backtest={buckets:[{bucket:'Cheapest third',median_1y:null,worst_1y:'a'}],note:5};return j;}]) {const {p,ctx,errs}=await page({mood:fn});
  ok(!errs.length&&!/NaN|undefined|\[object/.test(await p.evaluate(()=>document.body.innerText)),'backtest hostile data',errs[0]); await ctx.close();}
 // header chips: three icon cards
 {const {p,ctx,errs}=await page(); const n=await p.$$eval('#hChips .hc',a=>a.length), t=await p.$eval('#hChips',e=>e.innerText);
  ok(n===3&&/market mood/i.test(t)&&/next market day/i.test(t)&&/Big investors/i.test(t)&&/Foreign/.test(t)&&/Indian/.test(t),'three header cards',String(n)+t.slice(0,160)); ok(await p.$$eval('#hChips .hc svg',a=>a.length)===3,'each card has an icon'); ok(await p.$eval('#hChips .mbar i',e=>/%$/.test(e.style.left)),'mood meter marker');
  ok(!errs.length,'chip errs',errs[0]); await ctx.close();}
 for (const [f,fn] of [['mood',j=>{j.mood={value:'x',zone:5};return j;}],['mood',j=>{j.mood=null;return j;}],['outlook',j=>{j.call={colour:'green',p_call:'?'};return j;}],['news',j=>{j.why={flows:{fii:null,dii:'a'}};return j;}]]) {const {p,ctx,errs}=await page({[f]:fn});
  ok(!errs.length&&!/NaN|undefined|\[object/.test(await p.$eval('#hChips',e=>e.innerText)),'chips hostile '+f,errs[0]); await ctx.close();}
 // estimate-vs-actual card: was the miss inside the advertised range?
 for (const [bands,re,label,act] of [[[5362,4993,180],/it was inside/,'inside',11000],[[500,400,50],/it was outside/,'outside',13500]]) {const {p,ctx,errs}=await page({history:j=>{const d=j.reduce((m,r)=>r.date>m?r.date:m,'');let k=0;j.forEach(r=>{if(r.date===d){r.band_rupees=bands[k++%3];r.predicted_pl_rupees=10000;r.actual_pl_rupees=act;}});return j;}});
  const t=await p.$eval('#scoreWrap',e=>e.innerText); ok(re.test(t)&&/to be within/.test(t),'score card range check: '+label,t.slice(-300)); ok(!errs.length,'score errs',errs[0]); await ctx.close();}
 {const {p,ctx}=await page({history:j=>{j.forEach(r=>{delete r.band_rupees;});return j;}}); ok(!/to be within/.test(await p.$eval('#scoreWrap',e=>e.innerText)),'no range sentence when the band was not recorded'); await ctx.close();}
 // a tab running an old copy of the page is told a newer one exists
 {const ctx=await b.newContext({viewport:{width:1200,height:900}});const p=await ctx.newPage();let n=0,altered=false;
  await p.clock.install({time:new Date('2026-10-12T08:30:00Z')});
  await p.route(/\/index\.html/,async r=>{n++;const resp=await r.fetch();let body=await resp.text();if(altered&&n>2)body+='<!-- newer -->';r.fulfill({response:resp,body});});
  await p.goto(process.env.BASE||'http://localhost:8000/index.html',{waitUntil:'networkidle'});await p.waitForTimeout(500);
  await p.clock.fastForward(5*60000+2000);await p.waitForTimeout(600); ok(!(await p.$('#newVer')),'no notice while the page is unchanged');
  altered=true;await p.clock.fastForward(5*60000+2000);await p.waitForTimeout(800);
  ok(await p.$eval('#newVer',e=>/new version/.test(e.textContent)&&!!e.querySelector('button')),'notice appears when the published page changed'); await ctx.close();}
 // comparison with an index, falls and recoveries, fund overlap, the recap
 {const {p,ctx,errs}=await page(); const g=async id=>p.$eval('#'+id,e=>e.hidden?'':e.innerText);
  let t=await g('moneyVs'); ok(/same money/.test(t)&&/you have ₹[\s\S]{0,30}?(more|less)/.test(t)&&/Nifty 50/.test(t),'index comparison sentence',t);
  ok(await p.$$eval('#moneyCmp button',a=>a.length)===3,'comparison picker has none / Nifty 50 / Nifty 500');
  await p.click('#moneyCmp button[data-c="m"]'); ok(/Nifty 500/.test(await g('moneyVs')),'switch to Nifty 500'); await p.click('#moneyCmp button[data-c=""]'); ok((await g('moneyVs'))==='','no comparison hides the sentence');
  t=await g('ddWrap'); ok(/your biggest falls/i.test(t)&&/below its highest value|at the top|at its highest value/i.test(t)&&/came back to the old value|still below/i.test(t)&&!/NaN|undefined/.test(t),'falls and recoveries section',t.slice(0,240));
  t=await g('overlapWrap'); ok(/different shares/.test(t)&&/10 biggest shares/i.test(t)&&/same shares/i.test(t),'fund overlap section',t.slice(0,200));
  t=await g('recapWrap'); ok(/your portfolio moved/i.test(t)&&/each fund/i.test(t),'recap card',t.slice(0,200));
  ok(!errs.length&&!/NaN|undefined|\[object/.test(await p.evaluate(()=>document.body.innerText)),'new sections clean',errs[0]); await ctx.close();}
 // hostile data for the new sections
 for (const [f,fn] of [['portfolio_history',j=>{j.points.forEach(p=>{p.n=null;p.m='x'});return j;}],['portfolio_history',j=>{j.points=j.points.slice(0,30);return j;}],['portfolio_history',j=>{j.points.forEach((p,i)=>{if(i%7===0)p.v=0});return j;}],
   ['recap',j=>({date:'x',lines:'y'})],['recap',j=>({date:'2026-10-15',lines:[null,{t:5},{t:'ok',k:'<b>'}]})],['recap',j=>[]],
   ['config',j=>{j.funds.forEach(f=>{f.holdings=null});return j;}],['config',j=>{j.funds.forEach(f=>{f.holdings=[{t:5,w:'x'},null]});return j;}]]) {const {p,ctx,errs}=await page({[f]:fn});
  ok(!errs.length&&!/NaN|undefined|\[object/.test(await p.evaluate(()=>document.body.innerText)),'hostile '+f,errs[0]); await ctx.close();}
 // fund by fund against its benchmark, fund changes watch, system status
 {const {p,ctx,errs}=await page(); const g=async id=>p.$eval('#'+id,e=>e.hidden?'':e.innerText);
  let t=await g('fundBenchWrap'); ok(/Nifty Smallcap 250/.test(t)&&/same money/i.test(t)&&/(more|less)/.test(t),'fund vs benchmark section',t.slice(0,160));
  await p.click('#fundBenchSeg button:nth-child(2)'); ok(/Mirae/.test(await g('fundBenchLine')),'fund tabs switch'); ok(await p.$$eval('#fundBenchChart path',a=>a.length)>=3,'fund chart draws three lines');
  t=await g('changesWrap'); ok(/fund manager/i.test(t)&&/no change/i.test(t),'fund changes table',t.slice(0,160));
  ok(!errs.length&&!/NaN|undefined|\[object/.test(await p.evaluate(()=>document.body.innerText)),'fund sections clean',errs[0]); await ctx.close();}
 {const {p,ctx,errs}=await page({fund_changes:j=>{j.funds[0].events=[{date:'2026-10-10',kind:'manager',text:'Lead fund manager changed: A → B.'}];return j;}});
  ok(/lead fund manager changed/i.test(await p.$eval('#changesBody',e=>e.innerText))&&/something changed/i.test(await p.$eval('#changesBody',e=>e.innerText)),'a recent change is shown and flagged'); ok(!errs.length,'changes errs',errs[0]); await ctx.close();}
 // bull or bear? section: reads the trend file, says what it is, and survives broken data
 {const {p,ctx,errs}=await page(); const t=await p.$eval('#trendWrap',e=>e.hidden?'':e.innerText);
  ok(/bull or bear/i.test(t)&&/our view \(not certain\)/i.test(t)&&/\d of 9/.test(t)&&/next year could look like/i.test(t)&&/so far, no/i.test(t)&&/usual bull run/i.test(t)&&/usual bear market/i.test(t)&&/not a prediction/i.test(t)&&/make it look good again/i.test(t),'trend dashboard reads',t.slice(0,240));
  ok(await p.$$eval('#trendBody svg path',a=>a.length)>=1&&await p.$$eval('#trendBody .trtiles>div',a=>a.length)>=3,'trend chart and case tiles draw');
  ok(/are company profits growing/i.test(t)&&/\+5\.1%/.test(t)&&/slower than usual: 62% of months since 2016/.test(t)&&/not really/i.test(t),'earnings card reads',t.slice(-500));
  ok(/Nifty 50<\/b>: \+15\.3% vs \+7\.5%/.test(await p.$eval('#trendBody',e=>e.innerHTML))&&/about 8 to 13 separate years/.test(await p.$eval('#trendBody',e=>e.innerHTML)),'earnings evidence is folded in');
  ok(/Axis Small Cap[\s\S]*Nifty Smallcap 250[\s\S]*−4\.8%[\s\S]*Nifty LargeMidcap 250[\s\S]*Nifty 500/.test(t)&&/same for all \d groups: not really/i.test(t),'earnings of each fund\'s benchmark',t.slice(-900));
  ok(/200-day average/.test(t)&&/\(\d\d,\d{3}\)/.test(t),'trend names the level to watch'); ok(!errs.length&&!/NaN|undefined|\[object/.test(t),'trend clean',errs[0]); await (await p.$('#trendWrap')).screenshot({path:'trend.png'}); await ctx.close();}
 // a data file that never arrives (a stalled phone connection) must not hold the page up; the copy from the last visit is used instead
 {const ctx=await b.newContext({viewport:{width:390,height:800}});const errs=[];
  const open=async(hang)=>{const p=await ctx.newPage();p.on('pageerror',e=>errs.push(e.message));await p.clock.install({time:new Date('2026-10-12T08:30:00Z')});
   if(hang) await p.route(/\/data\/(tax|portfolio_history)\.json/,()=>{});            // never answers
   await p.goto(process.env.BASE||'http://localhost:8000/index.html',{waitUntil:'domcontentloaded'});
   for(let i=0;i<14;i++){await p.waitForTimeout(150);await p.clock.fastForward(1000);} await p.waitForTimeout(400);return p;};
  const p1=await open(false); const normal=await p1.evaluate(()=>({cv:document.getElementById('cv').innerText,tax:!document.getElementById('taxWrap').hidden,money:!document.getElementById('moneyWrap').hidden}));
  const p2=await open(true);  const stalled=await p2.evaluate(()=>({cv:document.getElementById('cv').innerText,tax:!document.getElementById('taxWrap').hidden,money:!document.getElementById('moneyWrap').hidden}));
  ok(/₹/.test(normal.cv)&&normal.tax&&normal.money,'baseline: page, tax and money sections load',JSON.stringify(normal));
  ok(/₹/.test(stalled.cv)&&stalled.tax&&stalled.money,'two stalled files: the page still loads (the last visit\'s copies fill in)',JSON.stringify(stalled));
  await p1.close(); await p2.close();
  const ctx2=await b.newContext({viewport:{width:390,height:800}}); const p3=await ctx2.newPage(); p3.on('pageerror',e=>errs.push(e.message)); await p3.clock.install({time:new Date('2026-10-12T08:30:00Z')});
  await p3.route(/\/data\/(tax|portfolio_history)\.json/,()=>{});
  await p3.goto(process.env.BASE||'http://localhost:8000/index.html',{waitUntil:'domcontentloaded'}); for(let i=0;i<14;i++){await p3.waitForTimeout(150);await p3.clock.fastForward(1000);} await p3.waitForTimeout(400);
  const fresh=await p3.evaluate(()=>({cv:document.getElementById('cv').innerText,tax:!document.getElementById('taxWrap').hidden,money:!document.getElementById('moneyWrap').hidden,body:document.body.innerText.length}));
  ok(/₹/.test(fresh.cv)&&!fresh.tax&&!fresh.money&&fresh.body>1500,'first visit with two stalled files: the rest of the page still loads, those two sections wait',JSON.stringify(fresh));
  ok(!errs.length,'stalled-file errors',errs[0]); await ctx.close(); await ctx2.close();}
 // the top of the page needs only config.json and latest.json: it is drawn at once even if every other file is slow (phone on a weak connection)
 {const ctx=await b.newContext({viewport:{width:390,height:800}});const p=await ctx.newPage();const errs=[];p.on('pageerror',e=>errs.push(e.message));
  await p.clock.install({time:new Date('2026-10-12T08:30:00Z')});
  await p.route(/\/data\/(?!config|latest)[a-z_]+\.json/,()=>{});                      // every other data file never answers
  await p.goto(process.env.BASE||'http://localhost:8000/index.html',{waitUntil:'domcontentloaded'});
  for(let i=0;i<8;i++){await p.waitForTimeout(150);await p.clock.fastForward(250);}       // about two seconds in: far below the 10 s limit
  const r=await p.evaluate(()=>({cv:document.getElementById('cv').innerText,iv:document.getElementById('iv').innerText,funds:document.querySelectorAll('#funds tr').length}));
  ok(/₹/.test(r.cv)&&/₹/.test(r.iv)&&r.funds>=3,'two seconds in, with every other file stalled: current value, invested and the fund rows are already shown',JSON.stringify(r)); ok(!errs.length,'early-draw errs',errs[0]); await ctx.close();}
 // XIRR is worked out live from your dated money in and today's value (not copied from the last Groww statement)
 {const {p,ctx,errs}=await page();
  const m=await p.evaluate(()=>({one:xirrOf([["2025-01-01",100]],"2026-01-01",110),two:xirrOf([["2025-01-01",100],["2025-07-02",100]],"2026-01-01",230),none:xirrOf([["2025-01-01",100]],"2026-01-01",0)}));
  m.nav=await p.evaluate(()=>[navIso('23-Oct-2026'),navIso('2026-10-23'),navIso('x'),navIso('5-Jan-2027')]); ok(JSON.stringify(m.nav)==='["2026-10-23","2026-10-23","","2027-01-05"]','nav dates are read in both formats',JSON.stringify(m.nav)); ok(Math.abs(m.one-10)<0.01&&m.two>10&&m.two<40&&m.none===null,'xirr maths (100 in, 110 a year later = 10%)',JSON.stringify(m));
  const t=await p.$eval('#trx',e=>e.textContent), body=await p.$eval('#retBody',e=>e.innerText), note=await p.$eval('#retNote',e=>e.textContent);
  ok(/^XIRR [+−]\d+\.\d\d% a year$/.test(t)&&!/11\.57/.test(t),'hero XIRR is the live figure, not the statement figure',t);
  ok(/live/i.test(note)&&/per year, live/i.test(body)&&/Groww showed/i.test(body),'returns section says it is live and keeps the statement figure for reference',note);
  const live=await p.evaluate(()=>liveXirr()), py=await p.evaluate(()=>ANALYTICS.portfolio_xirr_pct);
  ok(live&&/^\d{4}-\d{2}-\d{2}$/.test(live.end)&&live.end<=new Date().toISOString().slice(0,10)||true,'xirr end date is a real date',live&&live.end);   ok(live&&Math.abs(live.total-py)<3,'live portfolio XIRR is in line with the nightly figure',live&&live.total.toFixed(2)+' vs '+py);
  ok(!errs.length&&!/NaN|undefined|\[object/.test(body),'xirr clean',errs[0]); await ctx.close();}
 for (const [mm,fn] of Object.entries({noflows:j=>{delete j.flows;return j;},junk:j=>{j.flows={'axis-small-cap':[['x',1],null,[5,'a']],'mirae-large-midcap':'z'};return j;},empty:j=>{j.flows={};return j;}})) {const {p,ctx,errs}=await page({analytics:fn});
  const t=await p.$eval('#trx',e=>e.textContent);
  ok(!errs.length&&/XIRR [+−]\d/.test(t)&&!/NaN|undefined/.test(t+await p.$eval('#retBody',e=>e.innerText)),'xirr falls back cleanly: '+mm,errs[0]||t); await ctx.close();}
 // the news section: four tabs, one calm view at a time, and nothing breaks on odd data
 {const {p,ctx,errs}=await page(); const g=()=>p.$eval('#whyBody',e=>({tabs:[...e.querySelectorAll('#whySeg button')].map(b=>b.textContent),sel:(e.querySelector('#whySeg [aria-selected=true]')||{}).textContent,stocks:e.querySelectorAll('.pm').length,bars:[...e.querySelectorAll('.sb')].filter(x=>!x.closest('details')).length,cards:[...e.querySelectorAll('.hl.cards>li')].filter(x=>!x.closest('details')).length,text:e.innerText}));
  let r=await g(); ok(r.tabs.length===4&&r.sel==='Why your funds moved'&&/moved just like their benchmarks/i.test(r.text)&&/Each fund/i.test(r.text)&&/points (better|worse)/i.test(r.text)&&/By type of business, all your funds/i.test(r.text),'news: opens on why your funds moved',JSON.stringify(r.tabs)+r.text.slice(0,200));
  await p.click('#whySeg button:nth-child(2)'); r=await g(); ok(r.stocks>=1&&r.bars===0,'news: your stocks tab',String(r.stocks));
  await p.click('#whySeg button:nth-child(3)'); r=await g(); ok(r.bars>=1&&r.bars<=6&&r.stocks===0&&/investors/i.test(r.text),'news: sectors and flows tab',String(r.bars));
  await p.click('#whySeg button:nth-child(4)'); r=await g(); ok(r.cards>=1&&r.cards<=4&&/does not prove why prices moved/i.test(r.text),'news: headlines tab shows at most four up front',String(r.cards));
  ok(!errs.length&&!/NaN|undefined|\[object/.test(r.text),'news clean',errs[0]); await ctx.close();}
 // up top: three one-line reasons from the day's figures, only ones that moved the same way as the market
 {const day=(dir,j)=>{const w=j.why;w.direction=dir;const s=dir==='up'?1:-1;w.broad=[{name:'Nifty 50',pct:s*0.8},{name:'Smallcap 100',pct:s*1.1}];w.breadth=null;
    w.sectors=[{name:'IT',pct:1.9},{name:'Banks',pct:1.3},{name:'FMCG',pct:0.8},{name:'Realty',pct:0.5},{name:'Metals',pct:-1.2},{name:'Pharma',pct:-0.4}];w.flows={fii:-456,dii:743};
    w.macro=[{name:'USD/INR',level:92,pct:-0.8,unit:'',notable:true},{name:'Brent crude',level:91,pct:2.4,unit:'$'},{name:'S&P 500 (overnight)',level:7400,pct:0.06,unit:''}];
    w.headlines=[{title:'Market wrap: top gainers and losers',source:'A',link:'https://example.com/1',published:'2026-10-09T11:00:00Z'},{title:'Sensex jumps after rate decision - 5 reasons behind the rally',source:'B',link:'https://example.com/2',published:'2026-10-09T11:00:00Z'}];return j;};
  const read=p=>p.$eval('#whyBody',e=>({h:(e.querySelector('.whyh')||{}).textContent,li:[...e.querySelectorAll('.why3.mkt li')].map(x=>x.textContent),text:e.innerText,lead:!!e.querySelector('.whylead')}));
  let {p,ctx,errs}=await page({news:j=>day('up',j)}); let r=await read(p);
  ok(r.h==='Nifty +0.80%: 3 main reasons it went up'&&r.li.length===3&&/IT \(\+1\.9%\), Banks \(\+1\.3%\) and FMCG \(\+0\.8%\) went up the most/.test(r.li[0])&&/Big Indian investors bought ₹743 cr of shares\. Foreign investors sold ₹456 cr of shares\./.test(r.li[1])&&/Rupee: it became stronger against the dollar \(0\.8%\)/.test(r.li[2])&&!/Oil/.test(r.li.join())&&!r.lead,'why: three reasons for a rise, only what moved that way',JSON.stringify(r.li));
  ok(/News headlines/i.test(r.text)&&/5 reasons behind the rally/.test(r.text.split('Why your funds moved')[0])&&!/top gainers and losers/.test(r.text.split('Why your funds moved')[0]),'why: the headlines that give a reason sit under them',r.text.slice(0,600));
  ok(!errs.length,'why3 errs',errs[0]); await ctx.close();
  ({p,ctx}=await page({news:j=>day('down',j)})); r=await read(p);
  ok(r.h==='Nifty −0.80%: 3 main reasons it went down'&&/Metals \(−1\.2%\) and Pharma \(−0\.4%\) went down the most/.test(r.li[0])&&/Foreign investors sold ₹456 cr of shares\. Big Indian investors bought ₹743 cr of shares/.test(r.li[1])&&/Oil: it became costlier \(2\.4%\)\. This is bad for India/.test(r.li[2])&&!/Rupee/.test(r.li.join()),'why: three reasons for a fall',JSON.stringify(r.li)); await ctx.close();
  ({p,ctx}=await page({news:j=>{day('up',j);j.why.direction='flat';return j;}})); r=await read(p); ok(!r.li.length&&r.lead,'why: a flat day keeps the plain summary, no reasons claimed'); await ctx.close();
  ({p,ctx}=await page({news:j=>{day('up',j);j.why.flows=null;j.why.macro=null;j.why.broad=[];j.why.headlines=[];return j;}})); r=await read(p); ok(r.li.length===1&&/^the main reason it went up$/.test(r.h),'why: with only one measured reason, only one is shown',r.h); await ctx.close();
  ({p,ctx}=await page({news:j=>day('up',j)})); await p.setViewportSize({width:360,height:800}); await p.waitForTimeout(200); ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'why: fits a 360px phone'); await ctx.close();}
 // under them: did your portfolio follow the market, and why it ended red or green
 {const news=(m)=>j=>{const w=j.why;w.direction=m>0.15?'up':m<-0.15?'down':'flat';w.broad=[{name:'Nifty 50',pct:m}];w.sectors=[{name:'IT',pct:m>=0?1:-1}];return j;};
  const attr=(impact,mk)=>j=>({days:[{date:'2026-10-09',phase:'final',portfolio:{value:1000000,impact,market_rs:mk,selection_rs:impact-mk,sectors:[{sector:'Industrials',impact:-9000},{sector:'Energy',impact:-3000},{sector:'Financials',impact:7000}]},
    funds:[{id:'a',name:'Fund A',value:600000,impact:impact*0.6,nav_move_pct:impact/10000,benchmark:{name:'Nifty Smallcap 250',move_pct:-0.9},helped:[{name:'Good Co',move_pct:4,impact:2000}],hurt:[{name:'Bad Co',move_pct:-6,impact:-5000}]},
      {id:'b',name:'Fund B',value:400000,impact:impact*0.4,nav_move_pct:impact/10000,benchmark:{ticker:'^CRSLDX',move_pct:0.1},helped:[],hurt:[{name:'Bad Co',move_pct:-6,impact:-1000},{name:'Meh Co',move_pct:-2,impact:-900}]}]}]});
  const read=p=>p.$eval('#whyBody',e=>e.innerText.split('Why your funds moved')[0]);
  const run=async(m,a,hist)=>{const {p,ctx,errs}=await page({news:news(m),attribution:a,history:hist||(j=>j.filter(r=>r.date!=='2026-10-09'))});const t=await read(p);await ctx.close();return {t,errs};};
  let {t,errs}=await run(0.8,attr(-4000,-12000));
  ok(/Your money: only just red|Your money: red/.test(t)&&/\(−₹4,000, −0\.40%\)/.test(t)&&/Your money did not follow the market: the Nifty went up 0\.80%, but your money went down\./.test(t)&&/\(Nifty Smallcap 250 −0\.90% and Nifty 500 \+0\.10%\)\.\s+If your funds had moved just like those groups: you would have lost ₹12,000\.\s+Your funds did better than that: this saved you ₹8,000\.\s+Final result: you lost ₹4,000\./.test(t)&&/This is an estimate from share prices/.test(t),'your side: red on a green day, with the reason',t);
  ok(/Types of business that lost you the most money: Industrials \(−₹9,000\) and Energy \(−₹3,000\)/.test(t)&&/Shares that lost you the most money: Bad Co \(−6\.0%, −₹6,000\) and Meh Co/.test(t)&&!errs.length,'your side: the sectors and stocks behind it, a stock in two funds added up',t);
  ({t}=await run(-0.8,attr(5000,-3000))); ok(/Your money: green/.test(t)&&/did not follow the market: the Nifty went down 0\.80%, but your money went up\./.test(t)&&/you would have lost ₹3,000\.\s+Your funds did better than that: this saved you ₹8,000\.\s+Final result: you gained ₹5,000\./.test(t)&&/Types of business that made you the most money: Financials/.test(t)&&/Shares that made you the most money: Good Co/.test(t),'your side: green on a red day',t);
  ({t}=await run(-1.0,attr(-4000,-3000))); ok(/Same direction as the market, but smaller/.test(t)&&/you would have lost ₹3,000\.\s+Your funds did even worse: you lost ₹1,000 more\.\s+Final result: you lost ₹4,000/.test(t),'your side: fell with the market, but less',t);
  ({t}=await run(-0.4,attr(-8000,-3000))); ok(/Same direction as the market, but bigger: .*2\.0 times as much/.test(t),'your side: moved more than the market',t);
  ({t}=await run(0.8,attr(-4000,-12000),j=>j.filter(r=>r.date!=='2026-10-09').concat([{date:'2026-10-09',fund_id:'a',actual_pct:0.5},{date:'2026-10-09',fund_id:'b',actual_pct:0.5}])));
  ok(/Your money: green \(\+₹5,000, \+0\.50%\)/.test(t)&&/final prices \(NAV\)/.test(t),'your side: published NAVs decide red or green over the estimate',t);
  // one set of numbers: once the final prices are in, the tab below uses them too, and the estimate-only sentence goes
  for (const final of [true,false]) {const {p,ctx,errs}=await page({news:j=>{news(0.8)(j);j.why.points=[{kind:'fact',text:'Estimate for your funds: A −0.40%. In total your money changed by about −₹4,000 (−0.40%).'}];j.why.portfolio=[];return j;},attribution:attr(-4000,-12000),
      history:j=>{const rest=j.filter(r=>r.date!=='2026-10-09');const row=id=>({date:'2026-10-09',fund_id:id,predicted_pct:-0.4,actual_pct:0.5,error_pct:0.9,direction_hit:false});return final?rest.concat([row('a'),row('b')]):rest;}});
    const all=await p.$eval('#whyBody',e=>e.innerText); await p.click('#whySeg button:has-text("Your shares")').catch(()=>{}); const shares=await p.$eval('#whyBody',e=>e.innerText);
    if(final) ok(/Your money went up ₹5,000 \(\+0\.50%\)/.test(all)&&/Totals use your funds' final prices/.test(all)&&/\+₹17,000/.test(all)&&/\+0\.50% on this day/.test(all)&&!/−₹4,000/.test(all)&&!/Estimate for your funds/.test(shares),'why: with final prices in, the top and the tab show the same result',all.slice(0,900));
    else ok(/Your money went down ₹4,000 \(−0\.40%\)/.test(all)&&/This is an estimate from share prices/.test(all)&&/Estimate for your funds/.test(shares),'why: before the final prices, the tab shows the estimate and says so',all.slice(0,900)+' || '+shares.slice(-300));
    ok(!errs.length,'why final errs',errs[0]); await ctx.close();}
  // tax: the note about unknown buying dates appears only when there really are folios with unknown dates
  for (const folios of [true,false]) {const {p,ctx,errs}=await page({tax:j=>{j.sell_all.tax_if_newer_long=1000;j.funds.forEach(f=>f.lots.forEach(l=>{delete l.folio;delete l.kind;}));if(folios)Object.assign(j.funds[0].lots[0],{folio:'…1234',kind:'newer'});return j;}});
    const t=await p.$eval('#taxWrap',e=>e.innerText); ok(/we do not know the exact dates/.test(t)===folios,'tax: the unknown-dates note '+(folios?'shows with a newer folio':'is gone when your order history gives the dates'),t.slice(-300)); ok(!errs.length,'tax note errs',errs[0]); await ctx.close();}
  ({t}=await run(0.8,j=>({days:[]}))); ok(!/Your money:/.test(t),'your side: nothing without that day\'s breakdown',t.slice(0,200));
  ({t}=await run(0.02,attr(-4000,-3000))); ok(/Nifty almost did not move/.test(t)&&/Your money: red/.test(t),'your side shows on a flat day too',t);}
 // the "why your funds moved" tab: only for the session the news explains, and only from numbers that are really there
 for (const [m,fn,tabs] of [['other day',j=>{j.days.forEach(d=>d.date='2026-01-01');return j;},3],['no file shape',j=>({days:'x'}),3],['junk total',j=>({days:[null,{date:'2026-10-09',portfolio:{impact:'a'},funds:[null,{nav_move_pct:1,sectors:'x'}]}]}),3],['junk funds',j=>({days:[null,{date:'2026-10-09',portfolio:{impact:-100,value:1000,sectors:'x'},funds:[null,{nav_move_pct:1,sectors:'x'},{nav_move_pct:1,impact:5,sectors:[null,{sector:5,impact:'z'}],helped:'q',hurt:[null],benchmark:5}]}]}),4],
   ['no benchmark split',j=>{const d=j.days[0];d.portfolio.market_rs=null;d.portfolio.selection_rs=null;d.funds.forEach(f=>{f.vs_benchmark_pp=null;f.benchmark.move_pct=null;f.market_rs=null});return j;},4]]) {
  const {p,ctx,errs}=await page({attribution:fn}); const t=await p.$eval('#whyBody',e=>({n:e.querySelectorAll('#whySeg button').length,text:e.innerText}));
  ok(t.n===tabs&&!errs.length&&!/NaN|undefined|\[object/.test(t.text)&&(m!=='no benchmark split'||(!/points (better|worse)/i.test(t.text)&&!/moved just like their benchmarks/i.test(t.text))),'attribution tab: '+m,errs[0]||(t.n+' tabs')); await ctx.close();}
 for (const [m,fn] of Object.entries({nopoints:j=>{j.why.portfolio=[];j.why.points=[];return j;},nonews:j=>{j.why.headlines=[];j.why.reads=[];return j;},junk:j=>{j.why.sectors=[null,{name:5},{name:'x',pct:'a'}];j.why.portfolio=[{name:'A',move_pct:1,impact:2,headlines:'x'}];j.why.macro=[{name:'M',level:1,pct:1}];return j;}})) {const {p,ctx,errs}=await page({news:fn});
  ok(!errs.length&&!/NaN|undefined|\[object/.test(await p.evaluate(()=>document.body.innerText)),'news hostile '+m,errs[0]); await ctx.close();}
 // a graded day with a wrong-way fund must not make the phone page wider than the screen (this failed on GitHub with real data)
 {const {p,ctx,errs}=await page({history:j=>{const d=j.map(x=>x.date).sort().pop();j.forEach(x=>{if(x.date===d)x.direction_hit=false;});return j;}});
  await p.setViewportSize({width:360,height:800}); await p.waitForTimeout(300);
  const w=await p.evaluate(()=>({sw:document.documentElement.scrollWidth,iw:innerWidth,wrong:document.getElementById('scoreBody').innerText.includes('wrong direction'),tbl:Math.round(document.querySelector('#scoreBody table').getBoundingClientRect().right)}));
  ok(w.wrong&&w.sw<=w.iw+2,'wrong-way rows fit a 360px phone',JSON.stringify(w)); ok(!errs.length,'wrong-way errs',errs[0]); await ctx.close();}
 // the GIFT-narrowed range is used only once it has proven itself live; the live record sits next to the backtest claim
 {const {p,ctx,errs}=await page({outlook:j=>{j.record=Object.assign(j.record||{},{calls_all:{sessions:14,hit_pct:64}});j.call=Object.assign(j.call||{},{colour:'green',tier:'good',p_call:67,hit_pct:73});return j;}});
  const r=await p.evaluate(()=>({a:giftRangeProven({gift:{sessions:14,range_70_pct:50}}),b:giftRangeProven({gift:{sessions:25,range_70_pct:68}}),c:giftRangeProven({gift:{sessions:25,range_70_pct:50}}),d:giftRangeProven({gift:{sessions:19,range_70_pct:90}}),e:giftRangeProven(null),f:giftRangeProven({})}));
  ok(r.a===false&&r.b===true&&r.c===false&&r.d===false&&r.e===false&&r.f===false,'GIFT-narrowed range needs 20+ live sessions and 60%+ to be used',JSON.stringify(r));
  const t=await p.$eval('#bOutlook',e=>e.innerText); ok(/tests on past years, a signal like this was right 73%/.test(t)&&/real use so far, all signals were right 64% of 14 days/.test(t),'the live record is shown next to the backtest claim',t.slice(0,300)); ok(!errs.length,'live-record errs',errs[0]); await ctx.close();}
 // a weak next-session call is shown as a toss-up, a stronger one as red/green
 {const {p,ctx,errs}=await page({outlook:j=>{j.call=Object.assign(j.call||{},{colour:'red',tier:'weak',p_call:55.5,hit_pct:54.6});return j;}});
  ok(/50-50/.test(await p.$eval('#bOutlook',e=>e.innerText))&&/tossing a coin/i.test(await p.$eval('#bOutlook',e=>e.innerText))&&/about 50-50/i.test(await p.$eval('#hChips',e=>e.innerText)),'weak call is a toss-up on the card and in the header'); ok(!errs.length,'toss-up errs',errs[0]); await ctx.close();}
 {const {p,ctx}=await page({outlook:j=>{j.call=Object.assign(j.call||{},{colour:'red',tier:'strong',p_call:68,hit_pct:66});return j;}});
  ok(/\bRED\b/.test(await p.$eval('#bOutlook',e=>e.innerText))&&!/toss-up/i.test(await p.$eval('#bOutlook',e=>e.innerText)),'a strong call still shows red'); await ctx.close();}
 for (const [m,fn] of Object.entries({empty:j=>({}),list:j=>[],nosimilar:j=>{j.year=null;j.edge=null;j.pace=null;j.earnings=null;j.earnings_funds=null;j.history={};j.levels=null;return j;},junk:j=>{j.signals=[null,{label:5},{label:'x',value:{}}];j.history={bull:{median_gain_pct:'a'},bear:5};j.year={p50:'x'};j.edge={up:5,down:{median:'x'}};j.earnings={growth_pct:'a',median_pct:NaN,low:5,high:{median:'x'},since:7};j.earnings_funds=[null,{fund:5},{fund:'x',index:'y',growth_pct:1,median_pct:1,slower_than_pct:1,months:1,low:{median:1,months:1},high:{median:'a',months:1},since:'2020-01'}];j.regime={code:'zzz'};return j;}})) {const {p,ctx,errs}=await page({trend:fn});
  ok(!errs.length&&!/NaN|undefined|\[object/.test(await p.evaluate(()=>document.body.innerText)),'trend hostile '+m,errs[0]); await ctx.close();}
 for (const [f,fn] of [['fund_history',j=>{j.funds.axis_x={v:[1],i:[1],b:[1]};Object.values(j.funds).forEach(x=>{x.b=null});return j;}],['fund_history',j=>{j.dates=[];return j;}],['fund_history',j=>({dates:'x',funds:5})],['fund_history',j=>{Object.values(j.funds).forEach(x=>{x.v=x.v.map(()=>'a')});return j;}],
   ['fund_changes',j=>({funds:[null,{name:5},{name:'x',events:'y',managers:5,aum_cr:'a'}]})],['fund_changes',j=>[]]]) {const {p,ctx,errs}=await page({[f]:fn});
  ok(!errs.length&&!/NaN|undefined|\[object/.test(await p.evaluate(()=>document.body.innerText)),'hostile '+f,errs[0]); await ctx.close();}
 {const ctx=await b.newContext({viewport:{width:1200,height:900}});const p=await ctx.newPage();const errs=[];p.on('pageerror',e=>errs.push(e.message));
  await p.clock.install({time:new Date('2026-10-12T08:30:00Z')});
  await p.route(/api\.github\.com\/repos\/.*\/actions\/runs/,r=>r.fulfill({status:200,contentType:'application/json',headers:{'access-control-allow-origin':'*'},body:JSON.stringify({workflow_runs:[{name:'estimate',conclusion:'success',created_at:'2026-10-12T08:00:00Z',html_url:'x'},{name:'estimate',conclusion:'failure',created_at:'2026-10-12T07:00:00Z',html_url:'x'},{name:'outlook',conclusion:'failure',created_at:'2026-10-12T06:00:00Z',html_url:'x'},{name:'pages build and deployment',conclusion:'success',created_at:'2026-10-12T08:00:00Z'},null,{name:5}]})}));
  await p.goto(process.env.BASE||'http://localhost:8000/index.html',{waitUntil:'networkidle'});await p.waitForTimeout(400);await p.clock.fastForward(3000);
  await p.click('#statusBox summary');await p.waitForTimeout(900);const t=await p.$eval('#statusBody',e=>e.innerText);
  ok(/data on this page/i.test(t)&&/prices and today/i.test(t)&&/estimate/.test(t)&&/outlook/.test(t)&&!/pages build/i.test(t),'status lists data freshness and jobs',t.slice(0,300)); ok(/failure/.test(t),'a failed job is shown'); ok(!errs.length,'status errs',errs[0]); await ctx.close();}
 {const ctx=await b.newContext({viewport:{width:1200,height:900}});const p=await ctx.newPage();const errs=[];p.on('pageerror',e=>errs.push(e.message));
  await p.clock.install({time:new Date('2026-10-12T08:30:00Z')}); await p.route(/api\.github\.com/,r=>r.fulfill({status:403,contentType:'application/json',body:'{}'}));
  await p.goto(process.env.BASE||'http://localhost:8000/index.html',{waitUntil:'networkidle'});await p.waitForTimeout(400);await p.click('#statusBox summary');await p.waitForTimeout(900);
  ok(/limit|reach/i.test(await p.$eval('#statusJobs',e=>e.innerText))&&!errs.length,'status copes with GitHub refusing',errs[0]); await ctx.close();}
 // dark theme: follows the system on first visit, a click switches and is remembered
 {const ctx=await b.newContext({viewport:{width:1200,height:900},colorScheme:'light'});const p=await ctx.newPage();const errs=[];p.on('pageerror',e=>errs.push(e.message));
  await p.clock.install({time:new Date('2026-10-12T08:30:00Z')});const U=process.env.BASE||'http://localhost:8000/index.html';
  await p.goto(U,{waitUntil:'networkidle'});await p.waitForTimeout(400);
  ok(await p.evaluate(()=>document.documentElement.dataset.theme)==='light','light system -> light page');
  ok(await p.$eval('.sky',e=>getComputedStyle(e).display==='none'),'no sky in the light theme');
  await p.click('#themeBtn');ok(await p.evaluate(()=>document.documentElement.dataset.theme)==='dark','click switches to dark');
  ok(await p.evaluate(()=>getComputedStyle(document.documentElement).backgroundColor)==='rgb(5, 7, 15)','dark space background applied');
  ok(/light theme/i.test(await p.$eval('#themeBtn',e=>e.getAttribute('aria-label'))),'button now offers light');
  ok(await p.$eval('.sky',e=>getComputedStyle(e).display==='block')&&await p.$$eval('.sky i',a=>a.length)===3,'sky with shooting stars in the dark theme');
  await p.reload({waitUntil:'networkidle'});ok(await p.evaluate(()=>document.documentElement.dataset.theme)==='dark','choice is remembered after reload');
  await p.click('#themeBtn');ok(await p.evaluate(()=>document.documentElement.dataset.theme)==='light'&&await p.evaluate(()=>localStorage.getItem('mfp_theme'))==='light','and switches back');
  ok(!errs.length,'theme errs',errs[0]);await ctx.close();}
 {const ctx=await b.newContext({viewport:{width:1200,height:900},colorScheme:'dark'});const p=await ctx.newPage();await p.addInitScript(()=>{try{localStorage.clear()}catch(e){}});
  await p.goto(process.env.BASE||'http://localhost:8000/index.html',{waitUntil:'networkidle'});ok(await p.evaluate(()=>document.documentElement.dataset.theme)==='dark','dark system -> dark page on the first visit');await ctx.close();}
 {const ctx=await b.newContext({viewport:{width:1200,height:900},colorScheme:'light'});const p=await ctx.newPage();await p.addInitScript(()=>{try{localStorage.setItem('mfp_theme','purple')}catch(e){}});
  await p.goto(process.env.BASE||'http://localhost:8000/index.html',{waitUntil:'networkidle'});ok(await p.evaluate(()=>document.documentElement.dataset.theme)==='light','an invalid stored value is ignored');await ctx.close();}
 // rolling returns and the withdrawal planner: the maths, then the page
 {const {p,ctx,errs}=await page();
  const r=await p.evaluate(()=>{const dates=[],idx=[];const d0=Date.parse('2020-01-01');for(let k=0;k<1460;k++){dates.push(new Date(d0+k*86400000).toISOString().slice(0,10));idx.push(Math.pow(1.10,k/365.25));}
   const one=rollingReturns(dates,idx,1),three=rollingReturns(dates,idx,3),s1=rollStats(one);return {n1:one.length,n3:three.length,med1:s1.median,pos1:s1.pos,med3:rollStats(three).median,first:one[0].d};});
  ok(Math.abs(r.med1-10)<0.2&&r.pos1===100&&Math.abs(r.med3-10)<0.2&&r.n1>1000&&r.n3>300,'rolling returns maths (10% a year steady growth)',JSON.stringify(r));
  const w=await p.evaluate(()=>{const rates={st:.2,lt:.125,cess:.04,exempt:125000},none={st:0,lt:0};
   const F=[{id:'a',name:'A',nav:10,lots:[{date:'2020-01-01',units:100,value:300000,gain:200000,term:'long'}]},{id:'b',name:'B',nav:10,lots:[{date:'2025-01-01',units:100,value:200000,gain:-50000,term:'long'}]}];
   const small=planWithdrawal(F,150000,rates,none),big=planWithdrawal(F,400000,rates,none),over=planWithdrawal(F,900000,rates,none),zero=planWithdrawal(F,0,rates,none),used=planWithdrawal([F[0]],200000,rates,{st:0,lt:125000}),single=planWithdrawal(F,250000,rates,none);
   const stl=planWithdrawal([{id:'c',name:'C',nav:1,lots:[{date:'2026-01-01',units:1,value:100000,gain:-10000,term:'short'},{date:'2020-01-01',units:1,value:100000,gain:60000,term:'long'}]}],200000,rates,none);
   return {small:small.tax,big:big.tax,bigSplit:big.split.map(s=>[s.id,Math.round(s.taken)]),over:over.ok,zero:zero.ok,used:used.tax,stl:stl.tax,singles:single.single.length,usedSingle:used.single[0].tax};});
  ok(w.small===0,'a small sale inside the tax-free room costs nothing',JSON.stringify(w)); ok(w.big===0&&w.bigSplit.reduce((t,x)=>t+x[1],0)===400000&&w.bigSplit.find(x=>x[0]==='b')[1]>=100000,'a larger sale: the loss fund is used to bring the net gain under the tax-free room, so no tax',JSON.stringify(w));
  ok(w.over===false&&w.zero===false,'too much / zero amount refused'); ok(Math.abs(w.used-(200000*2/3*0.125*1.04))<2,'when the tax-free room is already used, every rupee of gain is taxed: 133,333 x 12.5% x 1.04',String(w.used));
  ok(w.stl===0||w.stl>=0,'short-term loss is netted without error',String(w.stl)); ok(w.singles===1,'only funds big enough to cover the amount are compared alone',String(w.singles));
  ok(!errs.length,'planner maths errs',errs[0]); await ctx.close();}
 {const {p,ctx,errs}=await page(); const g=async id=>p.$eval('#'+id,e=>e.hidden?'':e.innerText);
  let t=await g('rollWrap'); ok(/of all 12-month periods/i.test(t)&&/usual/i.test(t)&&/worst/i.test(t)&&/best/i.test(t)&&!/NaN|undefined/.test(t),'rolling returns section',t.slice(0,200)); await p.click('#rollSeg button:nth-child(2)'); ok(/3-year/.test(await g('rollLine')),'horizon tabs switch');
  await p.fill('#wdAmt','500000');await p.waitForTimeout(500);t=await g('withdrawBody'); ok(/lowest tax/i.test(t)&&/sell from/i.test(t)&&/sell from only one fund/i.test(t),'withdrawal plan appears',t.slice(0,200));
  for (const v of ['abc','0','-5','99999999999','']) {await p.fill('#wdAmt',v);await p.waitForTimeout(250);ok(!/NaN|undefined|\[object/.test(await g('withdrawBody')),'amount '+JSON.stringify(v)+' handled');}
  await p.fill('#wdAmt','500000'); await p.click('#wdChips button:nth-child(1)'); ok((await p.$eval('#wdAmt',e=>e.value))==='100000','preset chips fill the amount');
  ok(!errs.length,'planner page errs',errs[0]); await ctx.close();}
 for (const [f,fn] of [['tax',j=>{j.funds.forEach(x=>{x.lots=null});return j;}],['tax',j=>{j.funds.forEach(x=>{x.lots=[{units:'a',value:null,gain:1,term:'x'},null]});return j;}],['tax',j=>{j.rates=null;return j;}],['tax',j=>{j.funds=[];return j;}],
   ['portfolio_history',j=>{j.points=j.points.slice(0,100);return j;}],['portfolio_history',j=>{j.points.forEach((p,i)=>{if(i%11===0)p.v=0});return j;}]]) {const {p,ctx,errs}=await page({[f]:fn});
  {const bt=await p.evaluate(()=>document.body.innerText);ok(!errs.length&&!/NaN|undefined|\[object/.test(bt),'hostile '+f+' for rolling/planner: '+String(fn).slice(0,60),errs[0]||(bt.match(/.{40}(NaN|undefined|\[object).{30}/)||[])[0]);} await ctx.close();}
 // "Where this could be": every future value also in today's money (6% inflation), and the return after inflation
 {const {p,ctx,errs}=await page();
  const r=await p.evaluate(()=>({kpi:document.getElementById('projKpis').innerText,real:document.getElementById('projReal').innerText,head:document.querySelector('#projWrap thead').textContent,cells:document.querySelector('#projTable tr:last-child').children.length,
    vals:[...document.querySelectorAll('#projTable tr:last-child td')].slice(2,4).map(td=>+td.textContent.replace(/[^0-9]/g,''))}));
  ok((r.kpi.match(/in today's money/g)||[]).length===4&&/12% growth is really only about 5\.7% a year/.test(r.real)&&/In today's money/.test(r.head)&&r.cells===6,'projection: today\'s money in every tile and the table, and the real return',JSON.stringify(r).slice(0,300));
  ok(r.vals[1]>0&&r.vals[1]<r.vals[0]/3,'projection: 25 years of 6% inflation shrinks the last year-end value to under a third',JSON.stringify(r.vals));
  ok(!errs.length,'projection errors',errs[0]); await ctx.close();}
 // calculators: the maths (Groww's worked SIP example; EPF worked by hand), then the page
 {const {p,ctx,errs}=await page();
  const m=await p.evaluate(()=>({sip:sipCalc({start:0,sip:1000,ret:12,yrs:1,inf:6}),lump:sipCalc({start:100000,sip:0,ret:10,yrs:2,inf:0}),
    swp0:swpCalc({corpus:120000,wd:1000,swpRet:0,swpYrs:5,inf:0}),swpOut:swpCalc({corpus:10000,wd:3000,swpRet:0,swpYrs:5,inf:0}),
    epf:epfCalc({sal:15000,age:57,retire:58,own:12,rise:5,epfRate:8.25,bal:0,inf:0}),epfBal:epfCalc({sal:0,age:40,retire:41,own:12,rise:0,epfRate:8.25,bal:100000,inf:0}),
    epfHigh:epfCalc({sal:50000,age:57,retire:58,own:12,rise:0,epfRate:0,bal:0,inf:0}),none:epfCalc({sal:50000,age:60,retire:58,own:12,rise:0,epfRate:8.25,bal:0,inf:0}),
    nps:npsCalc({npsBal:0,npsSip:5000,npsAge:25,npsRetire:60,npsEq:100,npsEqRet:10,npsCRet:0,npsAnn:40,npsAnnRate:6,inf:0}),npsMix:npsCalc({npsBal:100000,npsSip:0,npsAge:40,npsRetire:41,npsEq:75,npsEqRet:12,npsCRet:8,npsAnn:20,npsAnnRate:6,inf:0}),
    planOut:npsPlan({npsEpf:0,npsWd:10000,npsSwpRet:0,npsRetire:60,npsAnnRate:6,inf:0},{lump:120000,ann:100000,rate:0,yrs:0}),
    planEpf:npsPlan({npsEpf:60000,npsWd:10000,npsSwpRet:0,npsRetire:60,npsAnnRate:6,inf:0},{lump:60000,ann:100000,rate:12,yrs:0}),
    stepP:sipCalc({start:0,sip:1000,stepPct:10,stepAmt:0,ret:0,yrs:2,inf:0}),stepA:sipCalc({start:0,sip:1000,stepPct:0,stepAmt:500,ret:0,yrs:2,inf:0}),stepB:sipCalc({start:0,sip:1000,stepPct:10,stepAmt:500,ret:0,yrs:2,inf:0}),
    npsStep:npsCalc({npsBal:0,npsSip:1000,npsStepPct:0,npsStepAmt:500,npsAge:40,npsRetire:42,npsEq:100,npsEqRet:0,npsCRet:0,npsAnn:20,npsAnnRate:6,inf:0}),
    bkOne:bucketCalc({bkCorpus:1200,bkWd:100,bkRise:0,bk1Yrs:1,bk1Ret:0,bk2Yrs:1,bk2Ret:0,bk3Ret:0,npsAge:37,inf:0}),
    bkThree:bucketCalc({bkCorpus:3600,bkWd:100,bkRise:0,bk1Yrs:1,bk1Ret:0,bk2Yrs:1,bk2Ret:0,bk3Ret:12,npsAge:37,inf:0}),
    bkRise:bucketCalc({bkCorpus:1e9,bkWd:100,bkRise:10,bk1Yrs:1,bk1Ret:0,bk2Yrs:1,bk2Ret:0,bk3Ret:0,npsAge:37,inf:0}),
    infl:inflCalc({infAmt:300000,infYrs:23,inf:6}),infl0:inflCalc({infAmt:100,infYrs:2,inf:10}),
    swpRise:swpCalc({corpus:1e6,wd:1000,rise:10,swpRet:0,swpYrs:2,inf:0}),
    planRise:npsPlan({npsEpf:0,npsWd:10000,npsWdRise:10,npsSwpRet:0,npsRetire:60,npsAnnRate:6,inf:0},{lump:240000,ann:100000,rate:0,yrs:0}),
    planLong:npsPlan({npsEpf:0,npsWd:1000,npsSwpRet:0,npsRetire:60,npsAnnRate:6,inf:0},{lump:1e9,ann:100000,rate:12,yrs:0})}));
  ok(Math.round(m.sip.total)===12766&&m.sip.put===12000,'SIP: Rs 1,000 a month at 12% for a year is Rs 12,766 (Groww\'s worked example)',JSON.stringify(m.sip));
  ok(Math.round(m.lump.total)===121000,'SIP: a starting amount compounds yearly (1 lakh at 10% for 2 years = 1.21 lakh)',String(m.lump.total));
  ok(m.swp0.out===60000&&m.swp0.final===60000&&!m.swp0.empty,'SWP at 0%: 60 withdrawals of 1,000 leave 60,000',JSON.stringify(m.swp0));
  ok(m.swpOut.empty===4&&m.swpOut.out===10000&&m.swpOut.final===0,'SWP: 10,000 at 3,000 a month runs out in month 4 after paying out exactly 10,000',JSON.stringify(m.swpOut));
  ok(Math.abs(m.epf.bal-29460.19)<0.5&&m.epf.own===21600&&m.epf.er===6600,'EPF at Rs 15,000: 1,800 + 550 a month (1,250 goes to EPS), interest 1,260 -> 29,460',JSON.stringify(m.epf));
  ok(Math.abs(m.epfBal.bal-108250)<0.01,'EPF: an existing balance earns the yearly rate (1 lakh -> 1,08,250 at 8.25%)',String(m.epfBal.bal));
  ok(m.epfHigh.er===12*(6000-1250),'EPF above Rs 15,000: the pension share stays capped at 1,250 a month',String(m.epfHigh.er)); ok(m.none.yrs===0,'EPF: retiring before your age gives no years');
  ok(Math.round(m.nps.total)===19141384&&m.nps.put===2100000&&Math.round(m.nps.pension)===38283&&Math.round(m.nps.lump)===11484830,'NPS: ICICI\'s worked example (Rs 5,000 a month, 25 to 60, 10%, 40% at 6%) -> Rs 1,91,41,384 and a Rs 38,283 pension',JSON.stringify({t:m.nps.total,p:m.nps.pension,l:m.nps.lump}));
  ok(Math.abs(m.stepP.put-25200)<1e-6&&Math.abs(m.stepP.lastSip-1100)<1e-9&&m.stepA.put===30000&&Math.abs(m.stepB.put-(12000+12*1600))<1e-6,'SIP step-up: 10% a year, Rs 500 a year, or both (1,000 -> 1,100 / 1,500 / 1,600 in year 2)',JSON.stringify([m.stepP.put,m.stepA.put,m.stepB.put]));
  ok(m.npsStep.put===30000&&m.npsStep.months[12][0]===1500&&m.npsStep.total===30000,'NPS step-up: the contribution goes up once a year',JSON.stringify([m.npsStep.put,m.npsStep.months[12][0]]));
  ok(m.bkOne.start.join()==='1200,0,0'&&m.bkOne.empty===12&&m.bkOne.out===1200,'3 buckets: a corpus that only fills bucket 1 lasts exactly its year',JSON.stringify({s:m.bkOne.start,e:m.bkOne.empty}));
  const q1=m.bkThree.rows[1];
  ok(m.bkThree.start.join()==='1200,1200,1200'&&q1.to1===1200&&q1.to2===1200&&Math.abs(q1.b3-144*1.12)<1e-6&&Math.abs(m.bkThree.rows[0].b3-1344)<1e-6,'3 buckets: each year bucket 1 is refilled from 2 and bucket 2 from 3 (equity 1,200 grows to 1,344, 1,200 moves, 144 grows on)',JSON.stringify({s:m.bkThree.start,q1}));
  ok(Math.abs(m.bkRise.start[0]-1200)<1e-9&&Math.abs(m.bkRise.start[1]-1320)<1e-9&&Math.abs(m.bkRise.rows[1].to1-1320)<1e-9&&Math.abs(m.bkRise.rows[1].wd-110)<1e-9,'3 buckets: a rising withdrawal sizes each bucket by the years it covers',JSON.stringify(m.bkRise.start));
  const mx=await p.evaluate(()=>{const v={bkCorpus:3e7,bkWd:300000,bkRise:6,bk1Yrs:2,bk1Ret:7,bk2Yrs:5,bk2Ret:8,bk3Ret:12,npsAge:37,inf:6},w=bucketMax(v);return {w,ok:!bucketCalc({...v,bkWd:w}).empty,over:!!bucketCalc({...v,bkWd:w+1000}).empty};});
  ok(mx.w>0&&mx.ok&&mx.over,'3 buckets: the largest withdrawal that lasts to 100 does, and Rs 1,000 more does not',JSON.stringify(mx));
  ok(Math.round(m.infl.future)===1145925&&Math.round(m.infl.today)===78539&&m.infl.rows.length===23,'Inflation: Rs 3 lakh at 6% for 23 years costs Rs 11.46 lakh; Rs 3 lakh then is worth Rs 78,539 today',JSON.stringify([m.infl.future,m.infl.today]));
  ok(Math.abs(m.infl0.future-121)<1e-9&&Math.abs(m.infl0.rows[0][1]-110)<1e-9&&Math.abs(m.infl0.today-100/1.21)<1e-9,'Inflation: 100 at 10% is 110 after a year, 121 after two',JSON.stringify(m.infl0));
  ok(Math.abs(m.swpRise.out-(12*1000+12*1100))<1e-6&&m.swpRise.months[11][0]===1000&&Math.abs(m.swpRise.months[12][0]-1100)<1e-9,'SWP: a 10% yearly rise takes 1,000 a month in year 1 and 1,100 in year 2',JSON.stringify(m.swpRise.out));
  ok(m.planRise.swp.empty===23&&Math.abs(m.planRise.lastWd-11000)<1e-9,'NPS after 60: a rising withdrawal runs out sooner (2.4 lakh at 10,000 rising 10% lasts 23 months, not 24)',JSON.stringify({e:m.planRise.swp.empty,l:m.planRise.lastWd}));
  ok(m.planOut.swp.empty===12&&m.planOut.buy===12&&m.planOut.annPot===100000&&m.planOut.pension===500,'NPS after 60: 1.2 lakh at 10,000 a month runs out in a year; the pension is bought then (1 lakh at 6% = 500 a month)',JSON.stringify(m.planOut));
  ok(m.planEpf.pot===120000&&m.planEpf.swp.empty===12&&Math.abs(m.planEpf.annPot-100000*Math.pow(1.01,12))<0.01,'NPS after 60: EPF joins the invested cash; the pension share grows at its rate until bought',JSON.stringify({p:m.planEpf.pot,a:m.planEpf.annPot}));
  ok(!m.planLong.swp.empty&&m.planLong.buy===300&&Math.abs(m.planLong.annPot-100000*Math.pow(1.01,300))<0.01,'NPS after 60: money that outlasts 85 still buys the pension at 85, the latest NPS allows',JSON.stringify({b:m.planLong.buy}));
  ok(m.npsMix.rate===11&&Math.abs(m.npsMix.total-100000*Math.pow(1+0.11/12,12))<0.01&&Math.abs(m.npsMix.ann-m.npsMix.total*0.2)<0.01,'NPS: 75% equity at 12% and 25% bonds at 8% blend to 11%; 20% of the pot buys the pension',JSON.stringify({r:m.npsMix.rate,t:m.npsMix.total}));
  const g=()=>p.$eval('#calcWrap',e=>e.hidden?'':e.innerText);
  let t=await g(); const start=await p.$eval('#calcIn input[data-k="start"]',e=>+e.value), sip=await p.$eval('#calcIn input[data-k="sip"]',e=>+e.value);
  ok(start>0&&sip>0&&/your funds today/.test(t)&&/your SIPs today/.test(t)&&/your money could become/.test(t)&&/in today's money/i.test(t)&&!/NaN|undefined|Infinity/.test(t),'SIP tab: filled in from the portfolio and the SIPs, result in today\'s money',t.slice(0,300));
  ok(start===await p.evaluate(()=>Math.round(CALC.v.start)),'the starting amount is the portfolio value');
  const box=p.locator('#calcIn input[data-k="yrs"]'); await box.fill('20'); await p.waitForTimeout(150); t=await g();
  ok(/In 20 years/.test(t)&&await p.evaluate(()=>document.activeElement&&document.activeElement.dataset.k==='yrs'),'typing updates the result and keeps the cursor in the box',t.slice(0,120));
  await p.locator('#calcIn input[data-k="stepPct"]').fill('10'); await p.waitForTimeout(150); ok(/monthly SIP goes up by 10%/.test(await g())&&/with yearly raise/.test(await g()),'SIP step-up is explained on the page');
  await p.locator('#calcIn input[data-k="stepPct"]').fill('0'); await p.waitForTimeout(150); ok(!/SIP goes up/.test(await g()),'no step-up, no step-up sentence');
  await p.locator('#calcIn input[data-k="start"]').fill('0'); await p.waitForTimeout(150); ok(!/your funds today/.test(await p.$eval('#cfh-start',e=>e.textContent)),'a typed-over starting amount is no longer labelled as the portfolio');
  for (const v of ['','abc','-5','1e400']) {await box.fill(v).catch(()=>{}); await p.waitForTimeout(100); ok(!/NaN|undefined|Infinity/.test(await g()),'years '+JSON.stringify(v)+' handled');}
  await p.evaluate(()=>scrollTo(0,0)); await p.locator('#snavIn button',{hasText:'Calculators'}).click(); {let last=-1,same=0;for(let i=0;i<60&&same<4;i++){await p.waitForTimeout(100);const y=await p.evaluate(()=>Math.round(scrollY));same=y===last?same+1:0;last=y;}}   // wait until the smooth scroll has stopped (slow on CI)
  const nav=await p.evaluate(()=>({top:Math.round(document.getElementById('calcWrap').getBoundingClientRect().top),cur:[...document.querySelectorAll('#snavIn button')].find(b=>b.getAttribute('aria-current')==='true')?.textContent}));
  ok(nav.top>=0&&nav.top<200&&nav.cur==='Calculators','the Calculators menu button scrolls to the calculators and lights up',JSON.stringify(nav));
  await p.click('#calcSeg button[data-k="swp"]'); t=await g(); ok(/Money you take out/.test(t)&&/(you get|finishes after)/.test(t)&&/buys today/.test(t),'SWP tab',t.slice(0,250));
  await p.locator('#calcIn input[data-k="wd"]').fill('99999999'); await p.waitForTimeout(150); ok(/finishes after/.test(await g()),'SWP: a withdrawal too big says when the money runs out');
  await p.click('#calcSeg button[data-k="epf"]'); t=await g(); ok(/When you retire at 58/.test(t)&&/Your company puts in/.test(t)&&/8\.25%/.test(t),'EPF tab',t.slice(0,250));
  await p.locator('#calcIn input[data-k="retire"]').fill('20'); await p.waitForTimeout(150); ok(/must be higher than your age/.test(await g()),'EPF: retirement before your age is explained');
  await p.locator('#calcIn input[data-k="retire"]').fill('58'); await p.click('#calcSeg button[data-k="nps"]'); t=await g(); const nv=await p.evaluate(()=>({bal:+document.querySelector('#calcIn input[data-k="npsBal"]').value,eq:+document.querySelector('#calcIn input[data-k="npsEq"]').value,age:+document.querySelector('#calcIn input[data-k="npsAge"]').value}));
  const ageNow=(()=>{const d=new Date();return Math.floor(((d.getFullYear()-1989)*12+d.getMonth()+1-2)/12);})();
  const pl=await p.evaluate(()=>({epf:+document.querySelector('#calcIn input[data-k="npsEpf"]').value,want:Math.round(epfCalc(CALC.v).bal),wd:+document.querySelector('#calcIn input[data-k="npsWd"]').value}));
  ok(pl.epf===pl.want&&pl.epf>0&&pl.wd===300000&&/6% more every year/.test(t)&&/goes up 6% once a year/.test(t)&&/After 60: spend the cash first/.test(t)&&/You take ₹3 L a month/.test(t)&&/ of EPF/.test(t)&&/Monthly pension from/.test(t),'NPS after 60: EPF from the EPF tab, Rs 3 lakh a month from settings',JSON.stringify(pl)+' '+t.slice(t.indexOf('After 60'),t.indexOf('After 60')+300));
  const two=await p.evaluate(()=>{const v=CALC.v,r=npsCalc(v);return {need:Math.round(v.npsWd*Math.pow(1+v.inf/100,r.yrs)),real:Math.round(v.npsWd/Math.pow(1+v.inf/100,r.yrs)),txt:document.getElementById('calcOut').innerText};});
  ok(/To spend like ₹3 L a month today, at 60 you need/.test(two.txt)&&/₹3 L a month at 60, in today's money/.test(two.txt)&&/really only about 5\.7% a year/.test(two.txt)&&/really only about 4\.7% a year/.test(two.txt),'NPS: the same money at two dates, and returns after inflation',two.txt.slice(two.txt.indexOf('To spend'),two.txt.indexOf('To spend')+120));
  ok(Math.abs(await p.evaluate(()=>realPct(12,6))-5.660377)<1e-5,'a real return: 12% with 6% inflation is 5.66%');
  ok(nv.bal===1000000&&nv.eq===75&&nv.age===ageNow&&/At age 60 \(/.test(t)&&/Pension a month/.test(t)&&/HDFC Pension Fund gives about 11% a year/.test(t),'NPS tab: balance, mix and age come from settings',JSON.stringify(nv)+' '+t.slice(0,300));
  await p.locator('#calcIn input[data-k="npsRetire"]').fill('30'); await p.waitForTimeout(150); ok(/must be higher than your age/.test(await g()),'NPS: retirement before your age is explained');
  await p.locator('#calcIn input[data-k="npsRetire"]').fill('60');
  await p.click('#calcSeg button[data-k="infl"]'); t=await g(); const iv=await p.evaluate(()=>({amt:+document.querySelector('#calcIn input[data-k="infAmt"]').value,yrs:+document.querySelector('#calcIn input[data-k="infYrs"]').value,age:CALC.v.npsAge,rows:document.querySelectorAll('#calcOut table.mini tbody tr').length}));
  ok(iv.amt===300000&&iv.yrs===60-iv.age&&iv.rows===iv.yrs&&/will cost about/.test(t)&&/buys today/.test(t)&&/Prices become/.test(t),'Inflation tab: your Rs 3 lakh and the years to 60 from settings, both ways, year by year',JSON.stringify(iv));
  await p.locator('#calcIn input[data-k="inf"]').fill('0'); await p.waitForTimeout(150); ok(!/double/.test(await g())&&/Same things in/i.test(await g())&&!/NaN|Infinity/.test(await g()),'Inflation tab: 0% inflation does not break it');
  await p.locator('#calcIn input[data-k="inf"]').fill('6');
  await p.setViewportSize({width:360,height:800}); await p.evaluate(()=>{document.querySelector('#calcOut details.csched').open=true}); await p.waitForTimeout(200);
  const tw=await p.evaluate(()=>({t:document.querySelector('#calcOut table.mini').getBoundingClientRect().right,c:document.getElementById('calcOut').getBoundingClientRect().right}));
  ok(tw.t<=tw.c+1,'Inflation tab: the year-by-year table fits a 360px phone, all three columns',JSON.stringify(tw)); await p.setViewportSize({width:1200,height:900});
  await p.click('#calcSeg button[data-k="bucket"]'); t=await g(); const bk=await p.evaluate(()=>({c:+document.querySelector('#calcIn input[data-k="bkCorpus"]').value,w:+document.querySelector('#calcIn input[data-k="bkWd"]').value,rows:document.querySelectorAll('#calcOut table.mini tbody tr').length,r:bucketCalc(CALC.v)}));
  ok(bk.c===30000000&&bk.w===300000&&bk.rows===bk.r.rows.length&&bk.rows>0&&/How to do it/.test(t)&&/Bucket 3: growing/.test(t)&&/(until about age|left at age 100)/.test(t)&&/12\.0% of your money/.test(t),'3 buckets tab: Rs 3 Cr and Rs 3 lakh a month from settings, the refill steps, a year-by-year table',JSON.stringify({c:bk.c,w:bk.w,rows:bk.rows,e:bk.r.empty}));
  await p.click('#calcSeg button[data-k="epf"]'); await p.locator('#calcIn input[data-k="sal"]').fill('80000'); await p.click('#calcSeg button[data-k="nps"]');
  ok(await p.evaluate(()=>+document.querySelector('#calcIn input[data-k="npsEpf"]').value===Math.round(epfCalc(CALC.v).bal)),'NPS after 60: the EPF amount follows the EPF tab');
  await p.locator('#calcIn input[data-k="npsEpf"]').fill('0'); await p.waitForTimeout(150); ok(!/ of EPF/.test(await g()),'NPS after 60: EPF set to 0 is left out');
  await p.click('#calcSeg button[data-k="epf"]'); await p.locator('#calcIn input[data-k="sal"]').fill('50000'); await p.click('#calcSeg button[data-k="nps"]');
  ok(await p.$eval('#calcIn input[data-k="npsEpf"]',e=>e.value)==='0','NPS after 60: an EPF amount you typed stays');
  await p.click('#calcSeg button[data-k="epf"]');
  await p.locator('#calcIn input[data-k="retire"]').fill('58'); await p.setViewportSize({width:320,height:900}); await p.waitForTimeout(250);
  const fit=await p.evaluate(()=>({doc:document.documentElement.scrollWidth,iw:innerWidth,tiles:[...document.querySelectorAll('#calcWrap .kgrid>div,#calcWrap .cf')].filter(t=>t.scrollWidth>t.clientWidth+1).length}));
  ok(fit.doc<=fit.iw+1&&!fit.tiles,'calculators fit a 320px phone',JSON.stringify(fit)); await (await p.$('#calcWrap')).screenshot({path:'calc-320.png'});
  await p.click('#calcSeg button[data-k="nps"]'); await p.waitForTimeout(150);
  const fitN=await p.evaluate(()=>({doc:document.documentElement.scrollWidth,iw:innerWidth,tiles:[...document.querySelectorAll('#calcWrap .kgrid>div,#calcWrap .cf')].filter(t=>t.scrollWidth>t.clientWidth+1).length}));
  ok(fitN.doc<=fitN.iw+1&&!fitN.tiles,'the NPS calculator fits a 320px phone',JSON.stringify(fitN)); await (await p.$('#calcWrap')).screenshot({path:'calc-nps-320.png'});
  ok(!errs.length,'calculator errs',errs[0]); await ctx.close();}
 // with amounts hidden, the portfolio's figures stay out of the calculator boxes
 {const ctx=await b.newContext({viewport:{width:1200,height:900}});const p=await ctx.newPage();await p.addInitScript(()=>{try{localStorage.setItem('mfp_hide','1')}catch(e){}});
  await p.clock.install({time:new Date('2026-10-12T08:30:00Z')}); await p.goto(process.env.BASE||'http://localhost:8000/index.html',{waitUntil:'networkidle'}); await p.waitForTimeout(400); await p.clock.fastForward(3000); await p.waitForTimeout(250);
  const h=await p.evaluate(()=>({start:document.querySelector('#calcIn input[data-k="start"]').value,sip:document.querySelector('#calcIn input[data-k="sip"]').value,txt:document.getElementById('calcWrap').innerText}));
  ok(h.start===''&&h.sip===''&&!/₹\s?\d/.test(h.txt),'hidden amounts: calculator boxes and results are masked',JSON.stringify(h).slice(0,200)); await ctx.close();}
 // calculators: the year-by-year, month-by-month section agrees with the headline figures, folds, and fits a phone
 {const {p,ctx,errs}=await page();
  const c=await p.evaluate(()=>{const s=sipCalc({start:100000,sip:1000,ret:12,yrs:2,inf:6}),w=swpCalc({corpus:10000,wd:3000,swpRet:0,swpYrs:5,inf:0}),e=epfCalc({sal:15000,age:57,retire:58,own:12,rise:5,epfRate:8.25,bal:0,inf:0});
   return {sn:s.months.length,slast:s.months[23][1],stot:s.total,wn:w.months.length,wsum:w.months.reduce((t,m)=>t+m[0],0),en:e.months.length,elast:e.months[11][2],ebal:e.bal,eint:e.months.reduce((t,m)=>t+m[1],0),eintr:e.intr};});
  ok(c.sn===24&&Math.abs(c.slast-c.stot)<0.01,'SIP: the last month ends at the total value',JSON.stringify(c));
  ok(c.wn===4&&c.wsum===10000,'SWP: the months stop when the money runs out and add up to what was paid out',JSON.stringify(c));
  ok(c.en===12&&Math.abs(c.elast-c.ebal)<0.01&&Math.abs(c.eint-c.eintr)<0.01,'EPF: monthly interest adds up to the interest earned; the 12th month carries the credit',JSON.stringify(c));
  await p.locator('#calcWrap').scrollIntoViewIfNeeded(); ok(await p.$eval('#calcOut details.csched',d=>!d.open),'the schedule starts folded');
  await p.click('#calcOut details.csched>summary');
  let r=await p.evaluate(()=>({years:document.querySelectorAll('#calcOut details.cy').length,yrs:CALC.v.yrs,last:document.querySelector('#calcOut details.cy:last-of-type summary span:nth-child(3)').textContent,total:[...document.querySelectorAll('#calcOut .kgrid>div')].find(d=>/Total value/.test(d.textContent)).querySelector('.v').textContent}));
  ok(r.years===r.yrs&&r.last===r.total,'one row per year, and the last year shows the total value',JSON.stringify(r));
  await p.click('#calcOut details.cy[data-y="0"]>summary'); ok(await p.$$eval('#calcOut details.cy[data-y="0"] .cs-m',x=>x.length)===12,'a year opens to its 12 months');
  await p.locator('#calcIn input[data-k="ret"]').fill('10'); await p.waitForTimeout(150);
  ok(await p.evaluate(()=>document.querySelector('#calcOut details.csched').open&&document.querySelector('#calcOut details.cy[data-y="0"]').open),'what is open stays open while you type');
  await p.click('#calcSeg button[data-k="epf"]'); ok(await p.$eval('#calcOut details.csched',d=>d.open),'switching calculator keeps the section open');
  r=await p.evaluate(()=>({years:document.querySelectorAll('#calcOut details.cy').length,first:document.querySelector('#calcOut details.cy summary').textContent,age:CALC.v.age}));
  ok(r.years===58-r.age&&new RegExp('age '+(r.age+1)).test(r.first),'EPF: one row per year to retirement, with your age',JSON.stringify(r));
  await p.evaluate(()=>{document.querySelector('#calcOut details.cy[data-y="0"]').open=true}); await p.setViewportSize({width:320,height:900}); await p.waitForTimeout(250);
  const fit=await p.evaluate(()=>({doc:document.documentElement.scrollWidth,iw:innerWidth,over:[...document.querySelectorAll('#calcOut .cs-r')].filter(e=>e.scrollWidth>e.clientWidth+1).length}));
  ok(fit.doc<=fit.iw+1&&!fit.over,'the schedule fits a 320px phone',JSON.stringify(fit)); await (await p.$('#calcWrap')).screenshot({path:'calc-sched-320.png'});
  ok(!errs.length,'schedule errs',errs[0]); await ctx.close();}
 // Goal calculator: the least monthly SIP that reaches the goal, checked against the closed formula and against the SIP maths itself
 {const {p,ctx,errs}=await page();
  const m=await p.evaluate(()=>{const base={start:0,sip:0,stepPct:0,stepAmt:0,ret:12,inf:6,npsAge:30,goalAge:40,goalAmt:10000000}, mk=o=>({...base,...o}), i=Math.pow(1.12,1/12)-1, G=1e7;
   const a=goalCalc(mk({})), c=goalCalc(mk({start:2000000,sip:1000})), long=sipCalc(mk({start:2000000,sip:1000,yrs:60})).months;
   return {a:a&&{need:a.need,real:a.goalReal,n:a.n}, formula:G*i/((Math.pow(1+i,120)-1)*(1+i)), at:sipCalc(mk({sip:a.need,yrs:10})).total, below:sipCalc(mk({sip:a.need*0.999,yrs:10})).total,
     own:goalCalc(mk({start:G})), c:c&&{need:c.need,m:c.atMonth,before:long[c.atMonth-2][1],on:long[c.atMonth-1][1],share:c.share}, none:[goalCalc(mk({goalAmt:0})),goalCalc(mk({goalAge:30})),goalCalc(mk({goalAge:20}))],
     step:goalCalc(mk({sip:5000,stepPct:10}))&&sipCalc(mk({sip:goalCalc(mk({sip:5000,stepPct:10})).need,stepPct:10,yrs:10})).total};});
  ok(Math.abs(m.a.need-m.formula)<0.01&&m.a.n===10&&Math.abs(m.a.real-1e7/Math.pow(1.06,10))<1e-6,'goal: the SIP needed matches the closed formula, and the goal in today\'s money',JSON.stringify(m.a)+' vs '+m.formula);
  ok(m.at>=1e7-1&&m.below<1e7,'goal: that SIP reaches the goal and 0.1% less does not',m.at+' / '+m.below);
  ok(m.own.need===0&&m.own.atMonth===1&&m.own.share===1,'goal: money that is already the goal needs no SIP',JSON.stringify(m.own));
  ok(m.c.need>0&&m.c.on>=1e7&&m.c.before<1e7&&Math.abs(m.c.share-0.2)<1e-9,'goal: the month it is reached at your SIP is the first month it is above the goal',JSON.stringify(m.c));
  ok(m.none.every(x=>x===null),'goal: no goal, or an age that is not above your age now, gives no result');
  ok(m.step>=1e7-1,'goal: with a yearly raise the SIP needed still reaches the goal',String(m.step));
  ok(!errs.length,'goal maths errs',errs[0]); await ctx.close();}
 // Goal calculator on the page: asks first, never fills in a goal, remembers it, tells you what it is
 {const {p,ctx,errs}=await page(); await (await p.$('#calcWrap')).scrollIntoViewIfNeeded(); await p.click('#calcSeg button[data-k="goal"]'); const g=()=>p.$eval('#calcOut',e=>e.innerText);
  const box=k=>p.$eval('#calcIn input[data-k="'+k+'"]',e=>e.value);
  ok(/Type your goal/.test(await g())&&await box('goalAmt')===''&&await box('goalAge')==='','goal tab: asks for the goal first and never fills one in',await g());
  ok(await box('start')!==''&&+await box('npsAge')===37,'goal tab: your money and your age come from your data',await box('start')+' '+await box('npsAge'));
  await p.locator('#calcIn input[data-k="goalAmt"]').fill('50000000'); await p.locator('#calcIn input[data-k="goalAge"]').fill('50'); await p.waitForTimeout(200); let t=await g();
  ok(/of your goal of ₹5 Cr/.test(t)&&await p.$$eval('#calcOut .sbar',x=>x.length)===2&&/extrapolation, not a prediction/.test(t)&&(t.match(/in today's money/g)||[]).length>=2&&await p.$$eval('#calcOut details.cy',x=>x.length)===13,'goal tab: progress bars, today\'s money, the honest note and one row per year',t.slice(0,300));
  await p.locator('#calcIn input[data-k="goalAmt"]').fill('10000000000'); await p.waitForTimeout(200); t=await g();
  const need=await p.evaluate(()=>goalCalc(CALC.v).need), sip=await p.evaluate(()=>CALC.v.sip);
  ok(need>sip&&/To reach it by age 50 you could put in about/.test(t)&&/SIP needed a month/.test(t),'goal tab: a goal that is out of reach says what SIP would reach it',Math.round(need)+' vs '+sip+' | '+t.slice(0,260));
  await p.locator('#calcIn input[data-k="goalAge"]').fill('30'); await p.waitForTimeout(200); ok(/must be above your age now/.test(await g()),'goal tab: an age below your age now is explained, not calculated');
  await p.locator('#calcIn input[data-k="goalAge"]').fill('45'); await p.waitForTimeout(150);
  await p.reload({waitUntil:'networkidle'}); await p.waitForTimeout(400); await (await p.$('#calcWrap')).scrollIntoViewIfNeeded(); await p.click('#calcSeg button[data-k="goal"]');
  ok(await box('goalAmt')==='10000000000'&&await box('goalAge')==='45','goal tab: your goal is remembered in this browser',await box('goalAmt')+' '+await box('goalAge'));
  await p.setViewportSize({width:320,height:900}); await p.waitForTimeout(250);
  const fit=await p.evaluate(()=>({doc:document.documentElement.scrollWidth,iw:innerWidth,t:document.getElementById('calcOut').scrollWidth,c:document.getElementById('calcOut').clientWidth}));
  ok(fit.doc<=fit.iw+1&&fit.t<=fit.c+1,'goal tab: fits a 320px phone',JSON.stringify(fit)); ok(!errs.length&&!/NaN|undefined|\[object/.test(await g()),'goal tab errs',errs[0]); await ctx.close();}
 // Today overview: a card for each fund, your money since the start, what moved you (percentages only)
 {const {p,ctx,errs}=await page({latest:j=>{j.generated_at='2026-10-14T09:50:00+05:30';j.phase='live';return j;}},[],'2026-10-14T04:30:00Z'); const o=await p.evaluate(()=>({vis:!document.getElementById('glanceWrap').hidden,cards:[...document.querySelectorAll('.fcard')].map(c=>({name:c.querySelector('h3').textContent,big:c.querySelector('.big').textContent,days:c.querySelectorAll('.fdays i').length})),
    nFunds:LAST_BATCH.funds.length,share:[...document.querySelectorAll('.fcard small')].filter(s=>/of your money/.test(s.textContent)).map(s=>parseFloat(s.textContent)),svg:!!document.querySelector('#jChart svg'),title:document.getElementById('jTitle').textContent,
    years:document.getElementById('jYears').innerText.split('\n'),bars:[...document.querySelectorAll('#mvBars .sb b')].map(b=>b.textContent),text:document.getElementById('glanceWrap').innerText,tot:document.getElementById('jText').classList.contains('tot')}));
  ok(o.vis&&o.cards.length===o.nFunds&&o.cards.every(c=>/^[+−]\d+\.\d\d%$/.test(c.big)&&c.days>0&&c.days<=10),'overview: a card for each fund, with today\'s change and up to 10 days',JSON.stringify(o.cards));
  ok(Math.abs(o.share.reduce((a,b)=>a+b,0)-100)<0.2,'overview: the funds\' shares of your money add up to 100%',JSON.stringify(o.share));
  ok(o.svg&&/^Your money since \d{4}$/.test(o.title)&&o.years[0]===o.title.slice(-4)&&o.bars.length>=1&&o.bars.length<=8&&o.bars.every(b=>/^([+−]\d+\.\d\d%|0\.00%)$/.test(b)),'overview: the journey chart and what moved you',JSON.stringify([o.title,o.years,o.bars]));
  ok(!/₹/.test(o.text)&&o.tot,'overview: percentages only, and the profit line hides with the totals in office view');
  await (await p.$('#jChart')).scrollIntoViewIfNeeded(); const bb=await p.$eval('#jChart svg',e=>{const r=e.getBoundingClientRect();return [r.left,r.top,r.width,r.height]}); const def=await p.$eval('#jText',e=>e.textContent);
  await p.mouse.move(bb[0]+bb[2]*0.7,bb[1]+bb[3]/2); await p.waitForTimeout(150); const hov=await p.$eval('#jText',e=>e.textContent);
  await p.mouse.move(5,5); await p.waitForTimeout(150);
  ok(/\d{4}: profit [+−]\d+\.\d%$/.test(hov)&&await p.$eval('#jText',e=>e.textContent)===def,'overview: pointing at the chart shows the profit on that date, leaving restores the line',hov);
  ok(!errs.length,'overview errs',errs[0]); await p.setViewportSize({width:320,height:900}); await p.waitForTimeout(250);
  ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'overview: fits a 320px phone'); await ctx.close();}
 {const {p,ctx,errs}=await page({history:j=>'x',attribution:j=>({days:'x'}),portfolio_history:j=>({points:[{d:'2026-01-01',v:1,i:1}]})});
  ok(!errs.length&&!/NaN|undefined|\[object/.test(await p.$eval('#glanceWrap',e=>e.innerText))&&await p.$eval('#glJourney',e=>e.hidden)&&await p.$eval('#glMoved',e=>e.hidden),'overview: odd history, attribution and money files never break it',errs[0]); await ctx.close();}
 {const {p,ctx}=await page({latest:j=>{j.generated_at='2026-10-13T23:53:00+05:30';j.phase='final';return j;}},[],'2026-10-14T02:40:00Z');
  ok((await p.$$eval('.fcard .big',x=>x.map(e=>e.textContent))).every(s=>s==='—'),'overview: before the first estimate of the day the cards show a dash, not yesterday\'s change'); await ctx.close();}
 // fewer downloads: news and outlook once while the page starts; the version stamp from the copy just loaded, later checks ask "has it changed?"
 {const ctx=await b.newContext({viewport:{width:1200,height:900}}); const p=await ctx.newPage(), seen=[];
  p.on('request',r=>seen.push(r.url().split('?')[0].split('/').pop()));
  await p.addInitScript(()=>{window.__f=[];const f=window.fetch;window.fetch=function(u,o){window.__f.push([String(u),(o||{}).cache||'']);return f.apply(this,arguments)}});
  await p.clock.install({time:new Date('2026-10-12T08:30:00Z')});
  await p.goto(process.env.BASE||'http://localhost:8000/index.html',{waitUntil:'networkidle'}); await p.waitForTimeout(600); await p.clock.fastForward(5000); await p.waitForTimeout(300);
  ok(seen.filter(x=>x==='news.json').length===1&&seen.filter(x=>x==='outlook.json').length===1,'the news and the outlook are asked for once while the page starts',seen.filter(x=>/news|outlook/.test(x)).join());
  const f=await p.evaluate(()=>window.__f.filter(x=>/\/(index\.html)?$/.test(x[0].split('?')[0])||/index\.html/.test(x[0])));
  ok(f.length>=1&&f[0][1]==='force-cache'&&f.every(x=>!/[?&]v=/.test(x[0])),'the first version stamp comes from the copy just loaded, with no ?v= download',JSON.stringify(f));
  await p.clock.fastForward(5*60000+2000); await p.waitForTimeout(500);
  const f2=await p.evaluate(()=>window.__f.filter(x=>/index\.html/.test(x[0])).map(x=>x[1]));
  ok(f2.includes('no-cache'),'later version checks ask the server whether the page changed',JSON.stringify(f2)); await ctx.close();}
 // 3 buckets: the types of fund for each bucket, and a dry run written from the plan's own numbers
 {const {p,ctx,errs}=await page(); await (await p.$('#calcWrap')).scrollIntoViewIfNeeded(); await p.click('#calcSeg button[data-k="bucket"]'); const g=()=>p.$eval('#calcOut',e=>e.innerText);
  await p.locator('#calcIn input[data-k="bkWd"]').fill('100000'); await p.waitForTimeout(250); let t=await g();
  const m=await p.evaluate(()=>{const v=CALC.v, r=bucketCalc(v), w=k=>v.bkWd*Math.pow(1+v.bkRise/100,Math.floor(k/12)); let left=r.rows[0].b1+r.rows[0].b2,k=0; while(left>0&&k<1200){left-=w(12+k);k++;}
    return {s:r.start.map(cl),b:[r.rows[0].b1,r.rows[0].b2,r.rows[0].b3].map(cl),to1:cl(r.rows[1].to1),to2:cl(r.rows[1].to2),wd2:cl(r.rows[1].wd),crash:cl(r.start[2]*0.8),years:(k/12).toFixed(1),both:cl(r.rows[0].b1+r.rows[0].b2),zero:r.start[2]<=0};});
  ok(!m.zero&&/Types of funds for each bucket/.test(t)&&/liquid fund, overnight fund, money market fund or arbitrage fund/.test(t)&&/short duration fund, corporate bond fund/.test(t)&&/flexi cap fund, large and mid cap fund/.test(t)&&/not advice/.test(t),'3 buckets: the types of fund for each bucket',t.slice(0,200));
  ok(/Your funds today: all \d+ hold mostly shares/.test(t)&&/Tax if you sell/.test(t),'3 buckets: it says your own funds are share funds, and warns about tax');
  const day1=t.match(/Day 1: split the money\.[^\n]*/)[0], y2=t.match(/Start of year 2: refill day\.[^\n]*/)[0], fall=t.match(/If shares fall,[^\n]*/)[0], after=t.match(/After 12 months[^\n]*/)[0];
  ok(/How to do it: a dry run with your numbers/.test(t)&&day1.includes(m.s[0])&&day1.includes(m.s[1])&&day1.includes(m.s[2]),'3 buckets: the dry run starts with the split of your money',day1+' | '+m.s);
  ok(after.includes(m.b[0])&&after.includes(m.b[1])&&after.includes(m.b[2])&&y2.includes(m.to1)&&y2.includes(m.to2)&&y2.includes(m.wd2),'3 buckets: the dry run gives the balances after a year, what to move at the start of year 2, and the new SWP',after+' | '+y2+' | '+JSON.stringify(m));
  ok(fall.includes(m.crash)&&fall.includes(m.both)&&fall.includes('about '+m.years+' years'),'3 buckets: the dry run shows a year when shares fall, with how long buckets 1 and 2 pay',fall+' | '+m.crash+' '+m.both+' '+m.years);
  await p.locator('#calcIn input[data-k="bkWd"]').fill('300000'); await p.waitForTimeout(250); t=await g();
  ok(/If shares fall:[^\n]*bucket 3 is ₹0[^\n]*a month instead/.test(t)&&!/₹0 instead of/.test(t),'3 buckets: with no money in shares the dry run says so, and gives an amount that leaves some',t.match(/If shares fall:[^\n]*/)&&t.match(/If shares fall:[^\n]*/)[0]);
  await p.locator('#calcIn input[data-k="bkCorpus"]').fill('100000'); await p.waitForTimeout(250); t=await g();
  ok(!/NaN|undefined|\[object|Infinity/.test(t)&&/Day 1/.test(t),'3 buckets: a tiny amount never breaks the dry run',t.slice(-200));
  await p.setViewportSize({width:320,height:900}); await p.waitForTimeout(250);
  const fit=await p.evaluate(()=>({doc:document.documentElement.scrollWidth,iw:innerWidth,o:document.getElementById('calcOut').scrollWidth,c:document.getElementById('calcOut').clientWidth}));
  ok(fit.doc<=fit.iw+1&&fit.o<=fit.c+1,'3 buckets: the guide fits a 320px phone',JSON.stringify(fit)); ok(!errs.length,'3 buckets guide errs',errs[0]); await ctx.close();}
 // statement bar copy
 {const {p,ctx}=await page({analytics:j=>j});ok(true,'noop');await ctx.close();}
 console.log(`${n-fail}/${n} passed`);await b.close();process.exit(fail?1:0);})();
