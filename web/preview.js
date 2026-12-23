// The file preview is offline. The two-planet server never ships this adapter.
const cacheKey='tlon-mail-preview-4';
let cache;
function initial(){
 const created=Math.floor(Date.now()/1000), store={receipts:[],requests:{}};
 for(const scope of ['hosted','garden']){
   const isA=scope==='hosted';
   store[scope]={scope,domain:isA?'sampel-palnet.bots.test':'garden.test',
     peerDomain:isA?'garden.test':'sampel-palnet.bots.test',ship:isA?'~sampel-palnet':'~palnet-sampel',
     boxes:fixtures[scope].map(([id,kind,mode])=>({id,kind,mode,epoch:'1'})),letters:[],
     plan:isA?{tier:'shared',paused:false,price:50,upgrade:500,available:10,spent:0,held:0,today:0,month:0,daily:2,monthly:10,history:[]}:null};
 }
 fixtures.mail.forEach(([box,who,subject,body,age,unread],i)=>{
   let rank=fixtures.mail.length-i;
   store.hosted.letters.push({box,uid:'native-'+rank,peer:who+'@garden.test',subject,body,mid:'<example-'+i+'@garden.test>',
     parent:'',author:'remote',stage:'inbox',ts:created-age*60,rank,unread,archived:false,version:'1',epoch:'1'});
 });
 const first=store.hosted.letters[0];
 store.hosted.letters.push({box:'scout',uid:'out-9',peer:first.peer,subject:'Re: '+first.subject,body:fixtures.reply,mid:'',
    parent:first.mid,author:'bot',stage:'review',ts:created-200,rank:9,unread:false,archived:false,version:'1',epoch:'1'});
 return store;
}
function preview(req) {
 try{cache=JSON.parse(localStorage.getItem(cacheKey))||cache}catch{}
 if(!cache||req.op==='reset'){cache=initial()}
 const scope=req.scope,s=cache[scope], other=cache[scope==='hosted'?'garden':'hosted'], p=s.plan;
 const now=Math.floor(Date.now()/1000),plan=cache.hosted.plan;
 const timeKey=(t,n)=>new Date(t*1000).toISOString().slice(0,n);
 function counts(){
   for(const [prop,n] of [['today',10],['month',7]]){
     plan[prop]=plan.history.filter(r=>r.state==='spent'&&timeKey(r.ts,n)===timeKey(now,n)).length;
   }
 }
 counts();
 let box=s.boxes.find(b=>b.id===req.box),row=s.letters.find(m=>m.uid===req.uid&&m.box===req.box);
 let extra={};
 const valid=(b)=>/^[a-z0-9][a-z0-9-]{0,31}$/.test(b)&&!['postmaster','abuse'].includes(b);
 const need=(v,x)=>{if(!v) throw Error(x)};
 switch(req.op){
   case 'snapshot':case 'reset':break;
   case 'policy':
     need(valid(req.box),'Use a lower-case name with letters, digits or dashes.');
     if(!box&&req.mode!=='off') s.boxes.push({id:req.box,kind:req.kind,mode:req.mode,epoch:'1'});
     if(box&&box.mode!==req.mode){box.mode=req.mode;box.epoch=String(+box.epoch+1)}
     break;
   case 'flag':
     need(row,'This item has changed.');
     if(['archive','restore'].includes(req.flag))row.archived=req.flag==='archive';
     if(['read','unread'].includes(req.flag))row.unread=req.flag==='unread';
     if(req.flag==='discard'&&row.stage==='review')row.stage='discarded';
     break;
   case 'attachment': {
     const file=row?.attachments?.[req.index];
     need(file&&file.sha256===req.sha256,'File unavailable.');
     return file;
   }
   case 'draft': {
     need(box?.mode==='review','Enable owner review for this mailbox.');
     const parts=req.to.split('@');
     need(parts.length===2&&valid(parts[0])&&parts[1]===s.peerDomain,'Choose an address at '+s.peerDomain+'.');
     if(req.uid)need(row?.stage==='review'&&row.version===req.version,'Draft changed. Review it again.');
     const rank=s.letters.length+1;
     let out={box:req.box,uid:row?.uid||'out-'+rank,rank:row?.rank||rank,stage:'review',body:req.body,subject:req.subject,attachments:req.attachments||[],
       ts:now,author:'owner',parent:req.parent,mid:'',peer:req.to,version:String(1+Number(row?.version||0)),
       unread:false,archived:false,epoch:box.epoch};
     if(row) Object.assign(row,out); else s.letters.push(out);
     extra.uid=out.uid;
     break;
   }
   case 'send': {
     need(req.confirm==='send-once'&&row?.stage==='review'&&row.version===req.version&&row.body===req.body&&
       row.subject===req.subject&&row.peer===req.to&&row.parent===req.parent,'Review this message again.');
     need(JSON.stringify(req.attachments||[])===JSON.stringify(row.attachments||[]),'Review the files again.');
     need(box.mode==='review'&&box.epoch===row.epoch,'Mailbox permissions changed. Save a new version.');
     if(p){
       need(!p.paused,'Hosted sending is paused.');
       need(p.tier===req.tier&&p.price===req.price,'Review the current price and route.');
       need(p.available>0,'Add test stamps before sending.');
       need(p.today<p.daily&&p.month<p.monthly,'Owner limit reached.');
     }
     const to=row.peer.split('@')[0], target=other.boxes.find(b=>b.id===to&&b.mode!=='off');
     row.mid='<mail-'+row.uid+'@'+s.domain+'>';
     row.ts=now;
     extra.uid=row.uid;
     extra.stage=row.stage=target?'accepted':'failed';
     if(p)p.history.unshift({item:row.uid,ts:now,route:p.tier,state:target?'spent':'released'});
     if(!target) break;
     if(p){p.available--;p.spent++;counts()}
     const rank=other.letters.length+1;
     other.letters.push({box:to,uid:'native-'+rank,peer:row.box+'@'+s.domain,rank,stage:'inbox',subject:row.subject,body:row.body,
       mid:row.mid,parent:row.parent,attachments:row.attachments||[],ts:now,author:'remote',unread:true,archived:false,version:'1',epoch:target.epoch});
     break;
   }
   case 'export':return {archive:{version:1,planet:s.ship,domain:s.domain,boxes:s.boxes,letters:s.letters}};
   case 'fund':
     if(!cache.requests[req.request]){p.available+=10;cache.requests[req.request]=true}
     break;
   case 'pause':p.paused=req.paused;break;
   case 'tier':p.tier=req.tier;break;
   default:throw Error('Requires the local two-planet build.');
 }
 try{localStorage.setItem(cacheKey,JSON.stringify(cache))}
 catch{throw Error('Preview storage is full. Try a smaller file or use the local planets.')}
 return JSON.parse(JSON.stringify({...s,letters:s.letters.filter(x=>x.stage!=='discarded'),...extra}));
}
