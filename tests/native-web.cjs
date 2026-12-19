/* Mounted React Native view in a local React Native Web client. */
const {chromium}=require(process.env.PLAYWRIGHT_PATH||'playwright');
const assert=require('node:assert/strict');
const {TEST_OWNER, CLIENT_ORIGIN, MAIL_SHOTS}=process.env;
(async()=>{
 const browser=await chromium.launch();
 try{
  const page=await browser.newPage({viewport:{width:390,height:852}});
  page.setDefaultTimeout(4500);
  const errors=[];
  page.on('pageerror',err=>errors.push(String(err)));
  page.on('console',m=>{if(m.type()==='error')errors.push(m.text().slice(0,120))});
  await page.route('**/*',route=>{
    if(![CLIENT_ORIGIN,new URL(TEST_OWNER).origin].includes(new URL(route.request().url()).origin)){
      errors.push('Unrecognized origin');return route.abort()
    }
    return route.continue()
  });
  const hit=name=>page.getByRole('button',{name,exact:true}).first().click();
  const wait=txt=>page.getByText(txt,{exact:false}).first().waitFor({state:'visible'});
  const shot=async key=>{if(MAIL_SHOTS)await page.screenshot({path:MAIL_SHOTS+'/rn-'+key+'.png'})};
  await page.goto(CLIENT_ORIGIN);
  await page.getByLabel('Local mail link').fill('https://example.invalid');
  await hit('Connect');await wait('Use the private loopback');
  await page.getByLabel('Local mail link').fill(TEST_OWNER);
  await hit('Connect');await wait('10 stamps');
  await shot('inbox');
  await hit('Print run for the field guide');await hit('Review scout draft');
  await wait('Shared relay can read this message');await shot('review');
  await hit('Approve and send · $0.50');await wait('Accepted by the other planet');
  await hit('List');await wait('9 stamps');await hit('Switch planet');
  await wait('Self-hosted');await hit('Re: Print run for the field guide');await hit('Reply');
  await page.getByLabel('Body').fill('Thank you, the copies are on the way.');
  await hit('Save and review');await hit('Approve and send · free');await wait('Accepted by the other planet');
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
