// Usage: node tests/client.cjs /path/to/Tlon-Mail.html or run verify_client.py.
const {chromium}=require(process.env.PLAYWRIGHT_PATH||'playwright');
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
const fs=require('node:fs');
const native=!!process.env.TEST_OWNER;
const url=process.env.TEST_OWNER||pathToFileURL(process.argv[2]).href;
const snap=process.env.MAIL_SHOTS;
(async()=>{
 const browser=await chromium.launch({headless:true});
 const errors=[];
 try{
 const ctx=await browser.newContext({viewport:{width:1400,height:900},acceptDownloads:true});
 const page=await ctx.newPage();
 page.setDefaultTimeout(25000);
 page.on('pageerror',e=>errors.push(String(e)));
 page.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,120))});
 await page.route('**/*',route=>{
    const target=new URL(route.request().url());
    if((native&&target.origin===new URL(url).origin)||(!native&&target.protocol==='file:'))return route.continue();
    errors.push('Unexpected external request'); return route.abort()
 });
 const L=s=>page.locator(s);
 const button=(act,key)=>L('[data-act="'+act+'"]'+(key?'[data-key="'+key+'"]':'')+':visible').first();
 const hit=async(act,key)=>{
    await button(act,key).click();
    await page.waitForFunction(()=>!document.querySelector('[aria-busy=true]'));
 };
 const see=async selector=>L(selector).first().waitFor({state:'visible'});
 const text=async selector=>(await L(selector).first().innerText()).trim();
 const fill=async(k,v)=>L('#'+k).fill(v);
 const sample=Buffer.from(Array.from({length:12288},(_,i)=>i%256));
 const checksum=require('node:crypto').createHash('sha256').update(sample).digest('hex');
 const attach=async()=>{
   await L('#fileInput').setInputFiles({name:'receipt 01.bin',mimeType:'application/octet-stream',buffer:sample});
   await see('#draftFiles .fileRow');
   await page.waitForFunction(()=>document.querySelector('#draftFiles code')?.textContent?.length===64);
 };
 const checkFile=async()=>{
   const file=page.waitForEvent('download');
   await hit('download');
   const d=await file;assert.equal(d.suggestedFilename(),'receipt 01.bin');
   assert.deepEqual(fs.readFileSync(await d.path()),sample);
 };
 const shot=async name=>{if(snap)await page.screenshot({path:snap+'/'+name+'.png'})};
 const fits=async()=>{
  const over=await page.evaluate(()=>[document.documentElement,...document.querySelectorAll('.dialogcontent,.dialogfoot,.listing,.reader,.sidebar,.sheetBody,.items')].filter(el=>el.clientWidth&&el.scrollWidth>el.clientWidth+1).map(el=>[innerWidth,el.className,el.scrollWidth,el.clientWidth,document.querySelector('#sheetTitle')?.textContent]));
  if(over.length)await shot('overflow');
  assert.equal(over.length,0,'Horizontal overflow '+JSON.stringify(over));
 };
 const view=async(width,height=852)=>{await page.setViewportSize({width,height});await page.waitForTimeout(65);await fits()};
 const goMenu=async()=>{if(!await L('aside').isVisible())await hit('drawer')};
 const switchTo=async(key)=>{await goMenu();await hit('switch');await hit('scope',key)};
 await page.goto(url);
 await see('.draftCard');
 assert.equal(await L('.mailitem').count(),8);
 assert.match(await text('.wallet'),/10 stamps/);
 await view(1400,900);await shot('inbox');
 if(native){
   const openScout=async()=>{await hit('settings');await L('#sheet [data-act=mailbox][data-key=scout]').click()};
   await openScout();await hit('grant');await see('#botkey');
   assert.equal(await L('#botkey').getAttribute('type'),'password');
   assert.equal((await L('#botkey').inputValue()).length,43);
   assert.ok((await text('#sheet')).includes(new URL(url).port));
   await hit('close');await openScout();await hit('revoke');
   console.log('PASS owner can issue and revoke a scoped bot token in the browser');
 }
 await hit('review');await see('#sheet[open]');assert.match(await text('#sheet'),/One stamp/);await shot('review');
 await hit('close');
 await hit('review');await L('#sheet [data-act=edit]').click();
 await fill('body','Hi Maya,\n\n250 copies confirmed. ✓\n\nWill');
 await attach();await hit('removeFile');assert.equal(await L('#draftFiles .fileRow').count(),0);
 await attach();await fits();await hit('saveReview');
 assert.equal(await L('#sheet .fileRow code').textContent(),checksum);
 await shot('attachments');await fits();
 assert.match(await text('.reviewtext'),/250 copies confirmed/);
 await hit('confirmSend');await see('.receipt');
 assert.match(await text('.wallet'),/9 stamps/);
 assert.match(await text('.receipt'),/1 stamp/);
 await switchTo('garden');await see('.replyline');
 await checkFile();console.log('PASS attachment upload, remove, review hash, receipt and byte-exact download');
 assert.match(await text('.messageBody'),/250 copies confirmed/);
 assert.equal(await L('.wallet').count(),0);
 await hit('reply');await fill('body','Thank you. We will start printing.');await hit('saveReview');
 assert.match(await text('#sheet'),/No postage/);await hit('confirmSend');await see('.receipt');
 assert.doesNotMatch(await text('.receipt'),/stamp/);
 await hit('compose');await fill('to','missing@sampel-palnet.bots.test');await fill('subject','Retry this file');
 await fill('body','Correct the recipient.');await attach();await hit('saveReview');await hit('confirmSend');
 await see('[data-act=retry]');await hit('retry');
 assert.equal(await L('#to').isEditable(),true);assert.equal(await L('#subject').inputValue(),'Retry this file');
 assert.equal(await L('#body').inputValue(),'Correct the recipient.');
 assert.equal(await L('#draftFiles code').textContent(),checksum);
 await fill('to','quill@sampel-palnet.bots.test');
 await hit('saveReview');await hit('confirmSend');await see('.receipt');
 console.log('PASS retry with original subject, editable recipient, body and attachment, then new approval');
 await switchTo('hosted');assert.match(await text('.wallet'),/9 stamps/);
 await fill('search','will start printing');
 await see('.messageBody');
 assert.match(await text('article'),/start printing/);
 await fill('search','');await hit('select');
 console.log('PASS receipt, edited bot draft, one hosted send and one free reply across both inboxes');
 await hit('flag','archive');await hit('folder','archive');await see('.mailitem');await hit('flag','restore');await hit('folder','inbox');
 await fill('search','Reservoir');assert.equal(await L('.mailitem').count(),1);
 await fill('search','');await hit('unread');assert.equal(await L('.mailitem.unread').count(),4);
 await hit('unread');
 await hit('settings');await hit('plans');await hit('tier','dedicated');
 await hit('postage');await hit('pause');await hit('close');
 await hit('compose');await L('#from').selectOption('will');await fill('to','maya@garden.test');
 await fill('subject','Second note');await fill('body','See you next week.');
 await hit('saveReview');assert.ok(await button('confirmSend').isDisabled());await hit('close');
 await hit('postage');await hit('pause');await hit('close');
 await hit('review');assert.match(await text('#sheet'),/Direct from this planet/);await hit('confirmSend');
 await see('.receipt');assert.match(await text('.wallet'),/8 stamps/);
 await hit('settings');await hit('plans');await hit('tier','shared');
 await hit('compose');await fill('to','maya@garden.test');await fill('subject','Third note');await fill('body','Save this message for later.');
 await hit('saveReview');assert.ok(await button('confirmSend').isDisabled());assert.match(await text('#sheet'),/Daily limit/);
 await hit('close');await hit('postage');await hit('buy');await hit('fund');assert.match(await text('#sheet'),/18 stamps/);
 await hit('close');await hit('review');assert.ok(await button('confirmSend').isDisabled());await hit('close');
 console.log('PASS filtering, archive, pause, direct route, downgrade, funding, daily limit and saved draft');
 await hit('add');await fill('alias','orchard');await hit('create');await see('.placeholder');await hit('settings');
 await L('#sheet [data-act=mailbox][data-key=orchard]').click();
 await L('input[name=mode][value=review]').check();await hit('savePolicy');await hit('folder','drafts');
 await hit('discard');await hit('delete');
 await hit('folder','inbox');await hit('settings');
 const download=page.waitForEvent('download');await hit('export');
 const file=await download;
 const contents=JSON.parse(fs.readFileSync(await file.path(),'utf8'));
 assert.equal(contents.domain,'sampel-palnet.bots.test');assert.ok(contents.boxes.some(x=>x.id==='orchard'&&x.mode==='review'));
 assert.ok(!('plan' in contents));
 if(native){
   await hit('settings');await hit('import');
   await L('#archiveFile').setInputFiles({name:'export.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(contents))});
   await hit('restoreMail');assert.match(await text('#announce'),/Imported 0 messages/);
 }
 await page.reload();await see('.wallet');
 assert.match(await text('.wallet'),/18 stamps/);
 console.log('PASS address creation, policy update, discard, JSON export, refresh and restored state');
 for(const width of [1440,1120,1056,820,800,540,390,320]){
    await view(width);
    if(width<=800){
       if(await L('article').isVisible())await hit('back');
       await hit('select');await fits();await hit('details');await fits();await hit('close');await hit('back');
    }
    await goMenu();await hit('postage');await fits();await hit('close');
    await goMenu();await hit('settings');await fits();await hit('close');
    await hit('compose');await fits();await hit('close');
 }
 assert.deepEqual(errors,[]);
 console.log('PASS 8 responsive widths, dialogs, no unexpected network requests or browser errors');
 }catch(error){console.error(String(error).split('#'+url.split('#')[1]).join('#REDACTED'));console.error(errors);process.exitCode=1}
 finally{await browser.close()}
})()
