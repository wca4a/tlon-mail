const {chromium}=require(process.env.PLAYWRIGHT_PATH || 'playwright')
const {pathToFileURL}=require('node:url')
const path=require('node:path')
const assert=require('node:assert/strict')
;(async()=>{
 const browser=await chromium.launch({headless:true})
 try{
 const page=await browser.newPage()
 const errors=[]
 page.on('pageerror',e=>errors.push(String(e)))
 page.on('request',r=>{if(!r.url().startsWith('file:'))errors.push(r.url())})
 const text=id=>page.locator('#'+id).textContent()
 const fill=(id,v)=>page.locator('#'+id).fill(v)
 const choose=m=>page.locator('[data-mode="'+m+'"]').click()
 const shape=async()=>assert(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth),'page overflow')
 const check=async m=>{
  const cells=await page.locator('#paths td').allTextContents()
  const v4=m==='v6'?'No route':m==='own'?'IPv4':'Shared IPv4'
  assert.deepEqual(cells,['IPv6','IPv6',v4,'IPv6',v4,'IPv6',v4,m==='both'?'Backup MX':m==='own'?'IPv4':'No route'])
  assert.equal(await text('cost'),m==='v6'?'$0':m==='own'?'$2,400':'$4.80')
  assert.equal(await page.locator('#pool').isDisabled(),['v6','own'].includes(m))
  const dns=await text('records')
  assert.equal(dns.includes('20 mx4.bots.example.'),m==='both')
  assert.equal(dns.includes('192.0.2.42'),m==='own')
  assert.equal(dns.includes('192.0.2.10'),['out','both'].includes(m))
  assert.equal(dns.includes('AAAA  2001:db8:21::42'),true)
  assert.equal(await page.locator('[data-mode][aria-pressed=true]').count(),1)
  await shape()
 }
 for(const w of [1380,1024,840,755,520,390,320]){
  await page.setViewportSize({width:w,height:1040})
  await page.goto(pathToFileURL(path.resolve(__dirname,'../docs/IPv6-Mail-Planner.html')).href)
  await check('out')
  assert.equal(await page.locator('#evidence tbody tr').count(),8)
  await page.locator('#sources').click()
  assert(await page.locator('#evidence').isVisible())
  assert.equal(await page.locator('a[href*="2026-IMC.pdf"]').count(),1)
  for(const d of ['dns','pilot'])await page.locator('#'+d+' summary').click()
  for(const m of ['v6','own','both','out']){
   await choose(m);await check(m)
  }
  await fill('ships','0');assert.equal(await text('cost'),'$0')
  await fill('ships','1');assert.equal(await text('cost'),'$4.80');assert.match(await text('delta'),/more/)
  await fill('pool','0');assert.equal(await text('cost'),'—')
  await fill('pool','3');await fill('ships','6');await fill('price','1.99')
  assert.equal(await text('cost'),'$5.97')
  assert.equal(await text('delta'),'$5.97 less per month than $11.94 for dedicated IPv4.')
  await fill('price','0');assert.equal(await text('cost'),'$0')
  await fill('price','-1');assert.equal(await text('cost'),'—')
  await page.locator('#reset').click();await check('out')
  console.log('PASS',w,'px · 4 modes / DNS / costs / input boundaries')
 }
 assert.deepEqual(errors,[])
 console.log('PASS offline, no script errors')
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
