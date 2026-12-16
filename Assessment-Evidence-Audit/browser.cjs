const assert=require('node:assert/strict'), {chromium}=require('playwright-core');
const origin=process.env.TEST_ORIGIN||'http://localhost:5173';
function data(id,count=4){
 const records=[], requirements={},sources=[{id:'s',document_id:'d',page_number:2},{id:'old',document_id:'missing'}];
 const titles=['Institutional planning','Staff development','Monitoring outcomes','Evidence of deployment'];
 for(let i=0;i<count;i++){
 let condition_id='AIQIF-C1.'+(i+1)+'.A1';
 requirements[condition_id]={text:titles[i]||'Additional criterion '+i,indicator_code:'C1',indicator_name:'Governance'};
 records.push({condition_id,state:['met','unknown','not_met','conflicting'][i%4],
 reason:i?'The evidence does not resolve this requirement.':'The approved plan identifies who reviews the programme and how often.',
 citations:i===1?[]:[{source_id:i===2?'old':'s',quote:id==='final'?'The academic council reviews the programme each semester.':'Earlier review record.'}]});
 }
 return {run_id:id,records,requirements,sources,documents:{d:{filename:'Academic plan.pdf',category:'Strategic plan',mime_type:'application/pdf',available:true,changed:id==='prior'}}};
}
(async()=>{const browser=await chromium.launch({channel:'chrome'});try{
const page=await browser.newPage();page.setDefaultTimeout(5500);
let errors=[],docs=0,status=200,fail=true;
page.on('pageerror',err=>{console.error(err.message);errors.push(err.message)});
const pdfPage=await browser.newPage();await pdfPage.setContent('Page one<div style="break-before:page">The academic council reviews the programme each semester.</div>');const pdf=await pdfPage.pdf();await pdfPage.close();
await page.route('**/api/**',async r=>{
 const path=new URL(r.request().url()).pathname;
 assert.equal(r.request().method(),'GET');
 if(path.endsWith('/documents/d/download')){docs++;return r.fulfill({status,body:pdf,contentType:'application/pdf'})}
 assert(path.endsWith('/evidence'),path);
 if(fail){fail=false;return r.fulfill({status:503,json:{}})}
 let id=path.split('/').at(-2);
 if(id==='denied')return r.fulfill({status:403,json:{detail:'private diagnostic'}});
 let result=data(id,id==='big'?300:id==='empty'?0:4);
 if(id==='big')result.documents.d.filename='Long'.repeat(60)+'.pdf';
 if(id==='slow')await new Promise(resolve=>setTimeout(resolve,700));
 return r.fulfill({json:result})
});
await page.route(origin+'/fixture',r=>r.fulfill({contentType:'text/html',body:`<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><body class="ws"><main style="max-width:1140px;margin:auto"><div id="root"></div></main><script type="module">
import RefreshRuntime from '/@react-refresh'; RefreshRuntime.injectIntoGlobalHook(window);window.$RefreshReg$=()=>{};window.$RefreshSig$=()=>type=>type;window.__vite_plugin_react_preamble_installed__=true;
import '/src/styles.css';import '/src/workspace.css';import '/src/workspace/ws-extra.css';
const main=await (await fetch('/src/main.tsx')).text();
const dep=async file=>(await import(main.split('"').find(x=>x.includes('/deps/'+file+'.js')))).default;
const React=await dep('react'),{createRoot}=await dep('react-dom_client');
const {AssessmentEvidence}=await import('/src/components/AssessmentEvidence.tsx');
const root=createRoot(document.querySelector('#root'));window.show=(runId,sprintId='a')=>root.render(React.createElement(AssessmentEvidence,{sprintId,runId}));show('final')
</script>`}));
await page.goto(origin+'/fixture');
const btn=name=>page.getByRole('button',{name}).first(), heads=page.locator('.ae-head'),q=page.locator('input'), selects=page.locator('select'), see=async s=>page.getByText(s,{exact:false}).first().waitFor(), show=id=>page.evaluate(id=>window.show(id),id);
await btn('Try again').click();await heads.first().waitFor();assert.equal(await heads.count(),4);assert.equal(await page.locator('.ae-detail').count(),0);
await heads.first().press('Enter');await see('Academic plan.pdf');assert.equal(docs,0);
for(const width of [1440,768,375]){
 await page.setViewportSize({width,height:1000});await page.evaluate(()=>document.fonts.ready);
 assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),String(width));
 await page.screenshot({path:'evidence-'+width+'.png',fullPage:true});
}
console.log('PASS retry, collapsed initial, keyboard, lazy files, screenshots');
await btn('Expand all').click();assert.equal(await page.locator('.ae-detail').count(),4);await see('Page not recorded');await see('Document unavailable');await see('cites no document');
await btn('Collapse all').click();await heads.first().click();
for(const term of ['C1.1.A1','planning','academic plan.pdf','each semester','no results fixture']){
 await q.fill(term);assert.equal(await heads.count(),[1,1,2,3,0][['C1.1.A1','planning','academic plan.pdf','each semester','no results fixture'].indexOf(term)]);
}
await btn('Clear filters').click();await selects.nth(0).selectOption({index:2});assert.equal(await heads.count(),1);
await selects.nth(1).selectOption('unknown');await selects.nth(2).selectOption('without');assert.equal(await heads.count(),1);await btn('Expand all').click();await btn('Clear filters').click();assert.equal(await page.locator('.ae-detail').count(),2);
console.log('PASS search, filters, expansion state, missing evidence');
let [pop]=await Promise.all([page.waitForEvent('popup'),btn('View original').click()]);await pop.waitForURL(/#page=2/,{waitUntil:'commit'});await pop.close();
let [dl]=await Promise.all([page.waitForEvent('download'),btn('Download document').click()]);assert.equal(dl.suggestedFilename(),'Academic plan.pdf');assert.deepEqual(require('fs').readFileSync(await dl.path()),pdf);
for(const code of [403,404,500]){status=code;await btn('Download document').click();await see(code===403?'do not have access':code===404?'no longer available':'could not be downloaded')}
await page.evaluate(()=>window.open=()=>null);await btn('View original').click();await see('Allow pop-ups');
console.log('PASS PDF URL, bytes, filename, 403/404/500, blocked preview');
await show('prior');await heads.first().waitFor();await heads.first().click();await see('Earlier review');await see('file has changed');
await show('slow');await see('Loading the assessment');await page.evaluate(()=>window.show('final','b'));await heads.first().waitFor();await heads.first().click();await page.waitForTimeout(800);await see('each semester');assert(!(await page.locator('body').innerText()).includes('Earlier review'));
await show('denied');await see('You do not have access to this evidence');assert(!(await page.locator('body').innerText()).includes('private diagnostic'));
await show('empty');await see('No assessment evidence');await show('big');await heads.first().waitFor();assert.equal(await heads.count(),50);await btn('Show 50').click();assert.equal(await heads.count(),100);await heads.first().click();assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await q.fill('criterion 299');assert.equal(await heads.count(),1);assert.deepEqual(errors,[]);
console.log('PASS run change, slow response, empty, 300 requirements, long filename, no page errors');
const app=await browser.newPage();app.setDefaultTimeout(5000);
app.on('pageerror',err=>{console.error(err.stack.slice(0,450));errors.push(err.message)});
await app.addInitScript(()=>localStorage.setItem('aircampus_access_token','fixture'));
const jobs=['final','prior'].map(id=>({id,stage:id==='final'?'final':'provisional',status:'completed',created_at:'2026-11-20T12:00:00Z',provisional_run_id:id==='final'?'prior':null}));
await app.route('**/api/**',r=>{
 const u=new URL(r.request().url()).pathname.replace('/api/v1','').replace(/\/$/,'');
 const job=jobs.find(j=>u.endsWith('/capability-runs/'+j.id));
 const json=u.endsWith('/recommendations')?{results:[]}:u==='/auth/me'?{id:'1',role:'super_admin',name:'Sample Staff',email:'staff@example.com'}:u==='/sprints'?[{id:'1',institution_id:'2',institution_name:'Sample College',name:'Sample assessment',sprint_code:'SPR-01',status:'draft'}]:u.endsWith('/capability-runs')?{enabled:true,results:jobs,count:2}:job?{...job,source_manifest:[],assessment:{records:[],result:{exact_score:50,pillars:[],indicators:[],tiers:[]}}}:u.endsWith('/evidence')?data(u.split('/').at(-2)):[];
 return r.fulfill({json})
});
await app.goto(origin+'/assessment');const head=app.locator('.ae-head').first();await head.click();
await app.locator('.ae-quote').first().waitFor();assert.match(await app.locator('.ae').innerText(),/each semester/);
for(const width of [1440,768,375]){
 await app.setViewportSize({width,height:950});await app.evaluate(()=>document.fonts.ready);
 await app.waitForTimeout(450);
 if(width<=375)assert(await app.locator('#sidebar').evaluate(e=>e.getBoundingClientRect().right<=1));
 const box=await app.locator('section.panel').filter({has:head}).boundingBox();
 assert(box.x>=0&&box.x+box.width<=width+1,'panel outside viewport '+width);
 await app.locator('section.panel').filter({has:head}).screenshot({path:'assessment-'+width+'.png'});
}
await app.getByRole('button',{name:'Show',exact:true}).first().click();
await app.getByText('Loading the assessment evidence…').waitFor({state:'hidden'});
await app.waitForFunction(()=>!document.querySelector('.ae-detail')&&document.querySelector('.ae-head'));
await head.click();await app.getByText('Earlier review record.',{exact:true}).first().waitFor();assert.deepEqual(errors,[]);
console.log('PASS full assessment page, final and Stage 1 via Show');
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exitCode=1});
