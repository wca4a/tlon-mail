/* Mounted React Native view in a local React Native Web client. */
const {chromium}=require(process.env.PLAYWRIGHT_PATH||'playwright');
const assert=require('node:assert/strict');
const {TEST_OWNER, CLIENT_ORIGIN, MAIL_SHOTS}=process.env;
(async()=>{
 const browser=await chromium.launch();
 try{
  const page=await browser.newPage({viewport:{width:390,height:852}});
  page.setDefaultTimeout(30000);
  const errors=[];
  page.on('pageerror',err=>errors.push(String(err)));
  page.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,120))});
  await page.route('**/*',route=>{
    if(![CLIENT_ORIGIN,new URL(TEST_OWNER).origin].includes(new URL(route.request().url()).origin)){
      errors.push('Unrecognized origin');return route.abort()
    }
    return route.continue()
  });
  const sample=Buffer.from('Attachment for the mobile view.\n');
  const key=require('node:crypto').createHash('sha256').update(sample).digest('hex');
  async function policy(mode){
    const link=new URL(TEST_OWNER);
    const response=await fetch(link.origin+'/api',{method:'POST',headers:{
      Authorization:'Bearer '+link.hash.slice(1),'Content-Type':'application/json'},
      body:JSON.stringify({op:'policy',scope:'garden',box:'maya',kind:'human',mode})});
    assert.equal(response.status,200);
  }
  const hit=name=>page.getByRole('button',{name,exact:true}).first().click();
  const wait=async txt=>{
    try{await page.getByText(txt,{exact:false}).first().waitFor({state:'visible'})}
    catch(e){
      const stage=(await page.locator('body').innerText()).split(TEST_OWNER).join('[owner link]').slice(-360);
      console.error('Last screen:',stage);
      throw e;
    }
  };
  const shot=async key=>{if(MAIL_SHOTS)await page.screenshot({path:MAIL_SHOTS+'/rn-'+key+'.png'})};
  await page.goto(CLIENT_ORIGIN);
  await page.getByLabel('Local mail link').fill('https://example.invalid');
  await hit('Connect');await wait('Use the private loopback');
  await page.getByLabel('Local mail link').fill(TEST_OWNER);
  await hit('Connect');await wait('10 stamps');
  await shot('inbox');
  await hit('Print run for the field guide');await hit('Review scout draft');
  await wait('Shared relay can read this message');await shot('review');
  await policy('receive');
  await hit('Edit');
  const choose=page.waitForEvent('filechooser');await hit('Attach files');
  await (await choose).setFiles({name:'report.bin',mimeType:'application/octet-stream',buffer:sample});
  await wait('report.bin');await hit('Save and review');await wait(key);
  await hit('Approve and send · $0.50');await wait('Accepted by the other planet');
  await hit('List');await wait('9 stamps');await hit('Switch planet');
  await wait('Self-hosted');await hit('Re: Print run for the field guide');
  await wait(key);assert.equal(await page.getByRole('button',{name:'Reply'}).count(),0);
  const download=page.waitForEvent('download');await hit('Download report.bin');
  assert.deepEqual(require('node:fs').readFileSync(await (await download).path()),sample);
  await shot('file');await policy('review');await hit('Refresh');await hit('Reply');
  console.log('PASS native attachment upload, hash, download and Reply on mail received before permission change');
  await page.getByLabel('Body').fill('Thank you, the copies are on the way.');
  await hit('Save and review');await hit('Approve and send · free');await wait('Accepted by the other planet');
  await hit('List');await hit('Compose');
  await page.getByLabel('Recipient').fill('missing@sampel-palnet.bots.test');
  await page.getByLabel('Subject').fill('An editable retry');
  await page.getByLabel('Body').fill('Keep this text');
  const retryFile=page.waitForEvent('filechooser');await hit('Attach files');
  await (await retryFile).setFiles({name:'copy.bin',mimeType:'application/octet-stream',buffer:sample});
  await wait('copy.bin');await hit('Save and review');await wait(key);await hit('Approve and send · free');
  await wait('550');await hit('Edit and retry');
  assert.equal(await page.getByLabel('Subject').inputValue(),'An editable retry');
  assert.equal(await page.getByLabel('Body').inputValue(),'Keep this text');
  assert.equal(await page.getByLabel('Recipient').isEditable(),true);await wait('copy.bin');
  await page.getByLabel('Recipient').fill('quill@sampel-palnet.bots.test');
  await hit('Save and review');await wait(key);await hit('Approve and send · free');await wait('Accepted by the other planet');
  console.log('PASS native failed delivery, correction with retained attachment and new approval');
  await hit('List');await hit('Switch planet');await wait('9 stamps');await wait('copies are on the way');
  await page.setViewportSize({width:1000,height:780});await shot('desktop');
  await hit('Disconnect');await wait('Connect test planets');
  assert.equal(await page.getByLabel('Local mail link').inputValue(),'');
  assert.deepEqual(errors,[]);
  console.log('PASS React Native Web screen on local client origin, reject nonlocal URL, owner connection, paid review, direct reply, clear session');
 }catch(e){
  console.error(String(e).split(TEST_OWNER).join('[private link]'));
  process.exitCode=1;
 }finally{await browser.close()}
})()
