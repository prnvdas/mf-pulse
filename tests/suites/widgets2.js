const { chromium } = require('playwright');
const URL=process.env.BASE||(process.env.BASE||'http://localhost:8000/index.html'); let n=0,fail=0; const ok=(c,name,d)=>{n++; if(!c){fail++; console.log('FAIL',name,d||'');}};
(async()=>{const b=await chromium.launch();
 async function page(iso,routes={},w=1200){const ctx=await b.newContext({viewport:{width:w,height:900}});const p=await ctx.newPage();const errs=[];p.on('pageerror',e=>errs.push(e.message));
  await p.clock.install({time:new Date(iso)});
  for(const [f,fn] of Object.entries(routes)) await p.route(new RegExp('/data/'+f+'\\.json'),async r=>{const resp=await r.fetch();const j=await resp.json();r.fulfill({json:fn(j)});});
  await p.goto(URL,{waitUntil:'networkidle'});await p.waitForTimeout(400);await p.clock.fastForward(4000);await p.waitForTimeout(250);return {p,ctx,errs};}
 const longHist=j=>{const pts=[];let v=40000,i=40000;const d0=Date.parse('2022-12-12');for(let k=0;k<1000;k++){const d=new Date(d0+k*86400000*1.4);if(d.getDay()%6===0)continue;if(k%21===0)i+=50000;v=(v+(k%21===0?50000:0))*(1+Math.sin(k/9)*0.006+0.0006);pts.push({d:d.toISOString().slice(0,10),v:Math.round(v),i});}j.points=pts;j.basis='your transaction report';return j;};
 const settle=async p=>{let last=-1,same=0;for(let i=0;i<60&&same<4;i++){await p.waitForTimeout(100);const y=await p.evaluate(()=>Math.round(scrollY));same=y===last?same+1:0;last=y;}};
 // office view: Mon-Fri 09:00-18:00 IST, on devices where it is turned on, the totals fold away behind "Show totals"; the rest stays
 {const mk=async(iso,flag,w=1200)=>{const ctx=await b.newContext({viewport:{width:w,height:900}});if(flag)await ctx.addInitScript(()=>{try{localStorage.setItem('mfp_office','1')}catch(e){}});
    const p=await ctx.newPage();const errs=[];p.on('pageerror',e=>errs.push(e.message));await p.clock.install({time:new Date(iso)});await p.goto(URL,{waitUntil:'networkidle'});await p.waitForTimeout(400);await p.clock.fastForward(4000);await p.waitForTimeout(250);return {p,ctx,errs};};
  const vis=p=>p.evaluate(()=>{const sh=e=>!!e&&e.offsetParent!==null,where=[...document.querySelectorAll('#bPoints li')].find(l=>/Where you stand/.test(l.textContent));
    return {strip:sh(document.querySelector('.strip')),where:sh(where),hero:sh(document.getElementById('hero')),nav:sh(document.getElementById('snav')),money:sh(document.getElementById('fundsSec')),btn:sh(document.getElementById('totBtn')),btnTxt:document.getElementById('totBtn').textContent,
      txt:document.body.innerText,cv:document.getElementById('cv').textContent,iv:document.getElementById('iv').textContent,sub:document.getElementById('sub').innerText,pnl:document.getElementById('pnl').textContent};});
  let {p,ctx,errs}=await mk('2026-10-12T08:30:00Z',false); let s=await vis(p);
  ok(s.strip&&s.where&&!s.btn,'office view is off until turned on for this device: totals and "Where you stand" show',JSON.stringify({strip:s.strip,where:s.where}));
  await p.click('#officeBtn'); await p.waitForTimeout(150); s=await vis(p);
  ok(!s.strip&&!s.where&&s.hero&&s.nav&&s.money&&s.btn&&!s.txt.includes(s.cv)&&!s.txt.includes(s.iv)&&!/You've put in|you're worth|portfolio is worth/.test(s.sub),'office view: the totals strip, the greeting\'s "Where you stand" and the totals in the main card are folded; the rest stays',JSON.stringify({strip:s.strip,where:s.where,hero:s.hero,nav:s.nav,money:s.money,btn:s.btn,sub:s.sub}));
  await p.click('#totBtn'); await p.waitForTimeout(100); s=await vis(p); ok(s.strip&&/Hide totals/.test(s.btnTxt),'Show totals unfolds them',s.btnTxt);
  await p.click('#totBtn'); await p.waitForTimeout(100); s=await vis(p); ok(!s.strip&&/Show totals/.test(s.btnTxt),'Hide totals folds them again');
  await p.click('#officeBtn'); await p.waitForTimeout(150); s=await vis(p);
  ok(s.strip&&!s.btn&&await p.$eval('#officeBtn',x=>x.getAttribute('aria-pressed'))==='false'&&await p.evaluate(()=>localStorage.getItem('mfp_office'))==='0','pressing the briefcase again turns office view off on this device');
  ok(!errs.length,'office view errors',errs[0]); await ctx.close();
  for(const [iso,on,name] of [['2026-10-12T03:29:00Z',false,'Monday 08:59'],['2026-10-12T03:30:00Z',true,'Monday 09:00'],['2026-10-16T12:29:00Z',true,'Friday 17:59'],['2026-10-12T12:30:00Z',false,'Monday 18:00'],['2026-10-10T08:30:00Z',false,'Saturday 14:00']]){
    ({p,ctx}=await mk(iso,true)); s=await vis(p); ok(s.strip===!on&&s.btn===on&&s.hero,'office hours: '+name+(on?' folds the totals':' shows them'),JSON.stringify({strip:s.strip,btn:s.btn})); await ctx.close();}
  ({p,ctx}=await mk('2026-10-12T08:30:00Z',true,360)); s=await vis(p); ok(!s.strip&&s.btn&&await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'office view on a phone: folded and fits');
  await p.screenshot({path:'office-360.png'}); await ctx.close();}
 // nav
 {const {p,ctx,errs}=await page('2026-10-12T08:30:00Z');
  ok(await p.$eval('#snav',e=>!e.hidden),'nav visible'); const labels=await p.$$eval('#snavIn button',b=>b.map(x=>x.textContent)); ok(labels.length===11&&labels.includes('Calculators')&&labels.includes('Estimate accuracy')&&labels.includes('Day by day')&&labels.includes('Bull or bear'),'nav buttons',labels.join());
  for (const [i,id] of [[3,'trendWrap'],[4,'scoreWrap'],[5,'calWrap']]) {await p.click('#snavIn button:nth-child('+i+')'); await settle(p); const yy=await p.$eval('#'+id,e=>Math.round(e.getBoundingClientRect().top)); ok(yy<120&&yy>=0,'nav jumps to '+id,String(yy)); ok((await p.$eval('#snavIn button:nth-child('+i+')',e=>e.getAttribute('aria-current')))==='true','scroll-spy marks '+id);}
  await p.click('#snavIn button:has-text("Returns")'); await settle(p); const y=await p.$eval('#retWrap',e=>Math.round(e.getBoundingClientRect().top)); ok(y<120&&y>=0,'nav jumps to returns',String(y));
  ok((await p.$eval('#snavIn button:has-text("Returns")',e=>e.getAttribute('aria-current')))==='true','scroll-spy marks Returns');
  await p.click('#snavIn button:nth-child(1)'); await settle(p); ok(await p.evaluate(()=>scrollY<50),'nav back to top');
  // every button fits a laptop-wide page; on a phone the hidden ones are hinted at and the current one is scrolled into sight
  const vis=()=>p.evaluate(()=>{const ir=document.getElementById('snavIn').getBoundingClientRect();return {cut:[...document.querySelectorAll('#snavIn button')].filter(b=>{const r=b.getBoundingClientRect();return r.left<ir.left-1||r.right>ir.right+1}).map(b=>b.textContent),more:document.getElementById('snavIn').classList.contains('more')};});
  let v=await vis(); ok(!v.cut.length&&!v.more,'1200px: all menu buttons fully visible, no fade',JSON.stringify(v));
  await p.setViewportSize({width:1024,height:800}); await p.waitForTimeout(300); v=await vis(); ok(!v.cut.length&&!v.more,'1024px laptop: all menu buttons fully visible',JSON.stringify(v));
  await p.setViewportSize({width:390,height:800}); await p.waitForTimeout(300); v=await vis(); ok(v.cut.length&&v.more,'phone: buttons off screen are hinted by a fade',JSON.stringify(v));
  await p.evaluate(()=>document.getElementById('ideasWrap').scrollIntoView()); await settle(p); await p.waitForTimeout(600);
  v=await p.evaluate(()=>{const ir=document.getElementById('snavIn').getBoundingClientRect(),b=document.querySelector('#snavIn button[aria-current=true]'),r=b.getBoundingClientRect();return {cur:b.textContent,inside:r.left>=ir.left-1&&r.right<=ir.right+1};});
  ok(v.cur==='Ideas'&&v.inside,'phone: scrolling to a section brings its menu button into sight',JSON.stringify(v));
  await p.setViewportSize({width:1200,height:900}); await p.waitForTimeout(200);
  ok(!errs.length,'nav errors',errs[0]); await ctx.close();}
 // back to top
 {const {p,ctx,errs}=await page('2026-10-12T08:30:00Z');
  ok(!(await p.$eval('#toTop',e=>e.classList.contains('show'))),'back-to-top hidden at the top');
  await p.evaluate(()=>window.scrollTo(0,document.body.scrollHeight)); await p.waitForTimeout(400);
  ok(await p.$eval('#toTop',e=>e.classList.contains('show')),'back-to-top shown at the bottom');
  await p.click('#toTop'); await settle(p); ok(await p.evaluate(()=>scrollY<5),'back-to-top returns to the top');
  await p.waitForTimeout(300); ok(!(await p.$eval('#toTop',e=>e.classList.contains('show'))),'hidden again at the top');
  // down to the bottom: the mirror image (shown while a long way is left, gone at the very bottom)
  ok(await p.$eval('#toBottom',e=>e.classList.contains('show')),'down arrow shown at the top');
  await p.click('#toBottom'); await settle(p); await p.waitForTimeout(500);
  ok(await p.evaluate(()=>document.documentElement.scrollHeight-scrollY-innerHeight<6),'down arrow goes to the bottom');
  ok(!(await p.$eval('#toBottom',e=>e.classList.contains('show')))&&await p.$eval('#toTop',e=>e.classList.contains('show')),'at the bottom only the up arrow shows');
  await p.evaluate(()=>window.scrollTo(0,document.documentElement.scrollHeight/2)); await p.waitForTimeout(400);
  ok(await p.$eval('#toBottom',e=>e.classList.contains('show'))&&await p.$eval('#toTop',e=>e.classList.contains('show')),'in the middle both arrows show');
  ok(!errs.length,'to-top errors',errs[0]); await ctx.close();}
 // header: Refresh, theme, office and eye buttons stay together however long the status text is
 for (const w of [1280,1080,900,760,600,390]) {const {p,ctx}=await page('2026-10-13T03:47:00Z',{},w);
  await p.evaluate(()=>{document.getElementById('stamp').textContent="Market open · Tue, 13 Oct, 2026, 09:17 IST · data 7 h old · waiting for today's first update (due about 09:30) · ● auto-updating";});
  const r=await p.evaluate(()=>{const g=id=>document.getElementById(id).getBoundingClientRect();const a=g('refresh'),t=g('themeBtn'),o=g('officeBtn'),e=g('hideAmt');return {same:Math.abs(a.top-e.top)<4&&Math.abs(a.top-t.top)<4&&Math.abs(a.top-o.top)<4,gap:Math.max(Math.round(t.left-a.right),Math.round(o.left-t.right),Math.round(e.left-o.right)),over:document.documentElement.scrollWidth>innerWidth+1}});
  ok(r.same&&r.gap>=0&&r.gap<24,'header buttons together at '+w,JSON.stringify(r)); await ctx.close();}
 // gift in ticker
 {const {p,ctx}=await page('2026-10-10T11:00:00Z',{gift:j=>{j.quote_time='10-Oct-2026 16:00:00';j.last=22575.5;j.change=-27;j.change_pct=-0.119;return j;}});
  const t=await p.$eval('#tkRun',e=>e.innerText); ok(/GIFT Nifty/.test(t)&&/22,575.5/.test(t),'gift in ticker',t.slice(0,200)); ok(t.indexOf('Brent')<t.indexOf('GIFT')||t.indexOf('Brent')<0,'brent before gift'); await ctx.close();}
 {const {p,ctx,errs}=await page('2026-10-20T11:00:00Z');const t=await p.$eval('#tkRun',e=>e.innerText);ok(!/GIFT/.test(t),'old gift quote not shown'); ok(!errs.length,'stale gift errors',errs[0]); await ctx.close();}
 for (const [m,fn] of Object.entries({nulls:j=>({last:null}),garbage:j=>({last:'x',change:'y'}),zero:j=>({last:0,change:0,change_pct:0})})) {const {p,ctx,errs}=await page('2026-10-10T11:00:00Z',{gift:fn});ok(!errs.length&&!/NaN|undefined/.test(await p.$eval('#tkRun',e=>e.innerText)),'gift '+m,errs[0]);await ctx.close();}
 // health line
 {const {p,ctx,errs}=await page('2026-10-12T08:30:00Z',{config:j=>{j.profile.github_token_expires='2026-10-30';return j;}});
  const t=await p.$eval('#healthLine',e=>e.hidden?'':e.innerText); ok(/Prices/.test(t)&&/NAVs graded/.test(t)&&/Statement of/.test(t)&&/token valid to 30 Oct/.test(t),'health line items',t); ok(!errs.length,'health errors',errs[0]); await ctx.close();}
 {const {p,ctx}=await page('2026-12-10T08:30:00Z',{config:j=>{j.profile.github_token_expires='2026-11-30';return j;}});const t=await p.$eval('#healthLine',e=>e.innerText);ok(/token expired/.test(t),'token expired shown',t);ok(/NAV grading behind/.test(t)||/Prices from/.test(t),'stale warnings',t);await ctx.close();}
 // long history + ranges
 for (const w of [1200,390]) {const {p,ctx,errs}=await page('2026-10-12T08:30:00Z',{portfolio_history:longHist},w);
  ok(await p.$$eval('#moneyRange button',b=>b.length===4),'range tabs '+w); await p.click('#moneyRange button[data-r="1Y"]'); ok(/1 trading days|trading days/.test(await p.$eval('#moneyNote',e=>e.textContent)),'1Y range');
  const n1=parseInt((await p.$eval('#moneyNote',e=>e.textContent)).match(/(\d+) trading/)[1]); await p.click('#moneyRange button[data-r="All"]'); const n2=parseInt((await p.$eval('#moneyNote',e=>e.textContent)).match(/(\d+) trading/)[1]); ok(n1<n2,'range filters',n1+' vs '+n2);
  await p.hover('#mhit',{position:{x:200,y:60}}); ok(await p.$eval('#mtip',e=>!e.hidden),'tooltip long'); await p.click('#calPrev'); ok(!errs.length,'long history errors '+w,errs[0]);
  await (await p.$('#moneyWrap')).screenshot({path:`w_long_${w}.png`}); await ctx.close();}
 console.log(`${n-fail}/${n} passed`); await b.close(); process.exit(fail?1:0);})();
