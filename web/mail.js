const $=id=>document.getElementById(id);
const root=$('app'),sheet=$('sheet');
const escapeHtml=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const e=escapeHtml;
const I=icon;
const money=c=>'$'+(c/100).toFixed(2);
const nameOf=id=>Object.hasOwn(fixtures.labels,id)?fixtures.labels[id]:id[0].toUpperCase()+id.slice(1);
const initials=s=>s.split(/\s+/).map(x=>x[0]).slice(0,2).join('').toUpperCase();
const sender=m=>nameOf(m.peer.split('@')[0]||'unknown');
const id=()=>Array.from(crypto.getRandomValues(new Uint8Array(15)),b=>b.toString(16).padStart(2,'0')).join('');
const bytes=t=>new TextEncoder().encode(t).length;
const fullTime=ts=>new Date(ts*1000).toLocaleString('en-US',{month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit'});
function when(ts) {
 const date=new Date(ts*1000),today=new Date();
 if(date.toDateString()===today.toDateString())return date.toLocaleTimeString('en-US',{hour:'numeric',minute:'2-digit'}).toLowerCase();
 today.setDate(today.getDate()-1);
 return date.toDateString()===today.toDateString()?'Yesterday':date.toLocaleDateString('en-US',{month:'short',day:'numeric'});
}
let token='',scope='hosted',data,folder='inbox',filter='',unreadOnly=false,query='',selected='',drawer=false,narrowOpen=false;
let listLimit=50;
let pending=false,draftEdit=null,approval=null,timer=null,panel=null;
const folders={inbox:['Inbox','inbox'],drafts:['Drafts','draft'],sent:['Sent','send'],archive:['Archive','archive']};
const selectedMsg=()=>data.letters.find(m=>m.uid===selected);
const boxBy=b=>data.boxes.find(x=>x.id===b);
const myAddr=b=>b+'@'+data.domain;
const modeName={off:'Off',receive:'Receive only',review:'Owner approval'};
const stageName={accepted:'Accepted',review:'Draft',inbox:'Inbox',failed:'Failed',queued:'Queued',uncertain:'Unconfirmed',sending:'Sending'};
const desktop=()=>window.matchMedia('(min-width: 801px)').matches;
function button(action,label,content,cls='',attrs=''){
 return `<button type="button" data-act="${e(action)}" aria-label="${e(label)}" class="${cls}" ${attrs}>${content}</button>`;
}
const tool=(act,label,ico,attrs='')=>button(act,label,I(ico,18),'tool',`title="${e(label)}" ${attrs}`);
const strokeBadge=(key,kind='bot',s=23)=>`<span class="badge badge-${['scout','quill','will','maya'].includes(key)?key:'other'}" style="width:${s}px;height:${s}px">${I(kind==='human'?'person':key==='quill'?'edit':'spark',s*.64)}</span>`;
function badge(box,s=22){return strokeBadge(box,boxBy(box)?.kind,s)}
function avatar(m){
 const key=m.peer.split('@')[0], c=['maya','studio','eli','jo','notes','fern','will','scout'].includes(key)?key:'other';
 return `<span class="avatar avatar-${c}">${e(initials(sender(m)))}</span>`;
}
function notify(msg,error=false){
 const target=$('announce');target.textContent=msg;target.className=error?'on error':'on';
 clearTimeout(timer);timer=setTimeout(()=>{target.className=''},3800);
}
function fail(err){
 const el=$('formError');
 if(el&&sheet.open){el.textContent=err.message;el.hidden=false;}
 else notify(err.message,true)
}
async function api(op,props={}){
 const req={scope,op,...props};
 if(localPreview)return preview(req);
 if(!token)throw Error('Open the private link printed by the mail launcher.');
 const result=await fetch('/api',{method:'POST',headers:{'Authorization':'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(req)});
 const response=await result.json();
 if(!result.ok){
   if(op==='send'&&result.status===409&&response.stage){
     const current=await api('snapshot');
     return {...current,uid:response.uid,stage:response.stage};
   }
   throw Error(response.error||'Could not contact the planet.');
 }
 return response;
}
function getRows(){
 const lower=query.trim().toLowerCase();
 return data.letters.filter(m=>{
   if(filter&&m.box!==filter)return false;
   if(unreadOnly&&!m.unread)return false;
   if(!lower){
     if(folder==='archive')return m.archived;
     if(m.archived)return false;
     return folder==='inbox'?m.stage==='inbox':folder==='drafts'?m.stage==='review':!['inbox','review'].includes(m.stage);
   }
   return [sender(m),m.peer,m.subject,m.body,m.box,...(m.attachments||[]).map(a=>a.name)].join('\n').toLowerCase().includes(lower);
 }).sort((a,b)=>b.rank-a.rank);
}
function count(folderName){
 return data.letters.filter(m=>(!filter||m.box===filter)&&!m.archived&&
  (folderName==='inbox'?m.stage==='inbox'&&m.unread:folderName==='drafts'&&m.stage==='review')).length;
}
function links(){
 const p=data.plan;
 return `<aside class="sidebar" aria-label="Navigation">
  ${button('switch','Switch planets',`<span class="sigil">${sigils[scope]}</span><span class="identity"><strong>Tlon Mail</strong><small>${e(data.ship)}</small></span>${I('swap',16)}`,'identitybtn')}
  ${button('compose','Compose',I('compose',16)+'Compose','btn primary composeBtn')}
  <nav>${Object.entries(folders).map(([k,[label,ico]])=>{
    const n=count(k);
    return button('folder',label,`${I(ico,18)}<span>${label}</span>${n?`<small>${n}</small>`:''}`,'navrow '+(k===folder&&!filter&&!query?'chosen':''),'data-key="'+k+'"')
  }).join('')}</nav>
  <div class="mbHead"><span>Mailboxes</span>${tool('add','Add a mailbox','plus')}</div>
  <div class="mailboxes">${[...data.boxes].sort((a,b)=>b.kind.localeCompare(a.kind)||a.id.localeCompare(b.id)).map(b=>{
    const n=data.letters.filter(m=>!m.archived&&m.stage==='inbox'&&m.unread&&m.box===b.id).length;
    return `<div class="mailbox ${filter===b.id?'chosen':''}">${button('filter',nameOf(b.id),badge(b.id)+
       '<span>'+e(nameOf(b.id))+'</span>'+(b.mode==='off'?'<small>Off</small>':n?'<small>'+n+'</small>':''),'navrow','data-key="'+e(b.id)+'"')}
       ${tool('mailbox','Manage '+nameOf(b.id),'settings','data-key="'+e(b.id)+'"')}</div>`
  }).join('')}</div>
  <div class="bottom">
  ${p?button('postage','Postage and spending',`<span class="smallstamp">${stamp(34)}</span><span class="identity"><strong>${p.available} stamp${p.available===1?'':'s'}</strong><small>${p.paused?'Sending paused':p.today+' of '+p.daily+' sends today'}</small></span>${I('chevron',15)}`,'wallet'):
    button('settings','Self-hosted mail',I('shield',19)+'Self-hosted','navrow')}
  ${button('settings','Mail settings',I('settings',18)+'<span>Settings</span>','navrow')}
  <div class="smallnote"><span></span>${localPreview?'Offline preview':'Local planets'} · Test mail</div>
  </div>
 </aside>`;
}
function listRow(m){
 const hasReply=data.letters.some(r=>m.mid&&r.parent===m.mid&&r.box===m.box&&r.stage==='review');
 const active=selected===m.uid&&(desktop()||narrowOpen);
 const title=(m.stage==='inbox'?'':'To ')+sender(m);
 const tag=m.stage==='inbox'?'':m.stage!=='accepted'?`<em>${e(stageName[m.stage])}</em>`:'';
 return button('select',title+' · '+m.subject,`<span class="itemName">${m.unread?'<span class="dot"></span>':''}<b>${e(title)}</b><time>${e(when(m.ts))}</time></span>
  <span class="itemSubject">${e(m.subject||'(No subject)')}</span>
  <span class="itemBody">${e(m.body.trim().replace(/\n+/g,' '))}</span>
  <span class="itemBox">${badge(m.box,16)}${e(nameOf(m.box))}${m.attachments?.length?' · '+m.attachments.length+' file'+(m.attachments.length===1?'':'s'):''}${hasReply?'<em>'+I('edit',12)+' Draft reply</em>':tag}</span>`,
 'mailitem '+(active?'active ':'')+(m.unread?'unread':''),'data-uid="'+e(m.uid)+'" aria-current="'+active+'"');
}
function emptyList(){
 let [title,sub]=query?['No results','Try another name or phrase.']:unreadOnly?['All caught up','No unread messages in this view.']:
  folder==='drafts'?['No drafts','Save a message or review a bot’s draft here.']:
  folder==='sent'?['No sent messages','Your sent messages and delivery status will appear here.']:
  folder==='archive'?['Archive is empty','Archived messages stay on your planet.']:
  !data.boxes.length?['Start with an address','Add an inbox for yourself or a bot.']:['Inbox is clear','New mail will appear here.'];
 return `<div class="placeholder">${I(query?'search':folders[folder][1],28)}<strong>${title}</strong><p>${sub}</p>${!data.boxes.length?button('add','Add a mailbox','Add a mailbox','btn primary'):''}</div>`;
}
function list(){
 let title=query?'Search':filter?nameOf(filter):folders[folder][0];
 let rows=getRows();
 return `<section class="listing" aria-label="Mail list">
  <header class="bar"><span class="hamburger">${tool('drawer','Mail menu','menu')}</span><h1>${e(title)}</h1>
    ${filter?tool('mailbox','Mailbox settings','settings','data-key="'+e(filter)+'"'):''}
    ${button('unread','Unread only',I('filter',17),'tool '+(unreadOnly?'on':''),'aria-pressed="'+unreadOnly+'" title="Unread only"')}
    ${tool('sync','Refresh mail','refresh')}
    <span class="hamburger">${tool('compose','New message','compose')}</span>
  </header>
  <div class="searchbox">${I('search',16)}<input type="search" id="search" autocomplete="off" aria-label="Search mail" placeholder="Search mail" value="${e(query)}"><kbd>/</kbd></div>
  <div class="items" id="items">${rows.length?rows.slice(0,listLimit).map(listRow).join('')+(rows.length>listLimit?button('more','Show more','Show more','btn pale'):''):emptyList()}</div>
 </section>`
}
function thread(m){
 const linked=new Set([m.uid]);
 let keys=new Set([m.mid,m.parent].filter(Boolean));
 for(let i=0;i<data.letters.length;i++){
   let added=false;
   for(const row of data.letters){
     if(row.box!==m.box||row.peer!==m.peer||linked.has(row.uid))continue;
     if(keys.has(row.mid)||keys.has(row.parent)){
       linked.add(row.uid);added=true;
       if(row.mid)keys.add(row.mid);
       if(row.parent)keys.add(row.parent);
     }
   }
   if(!added)break;
 }
 return data.letters.filter(x=>linked.has(x.uid)).sort((a,b)=>a.rank-b.rank);
}
const fileBytes=n=>n>=1048576?(n/1048576).toFixed(1)+' MiB':n>=1024?(n/1024).toFixed(1)+' KiB':n+' B';
function fileList(m,edit=false){
 const files=m.attachments||[];
 if(!files.length)return '';
 return `<div class="attachments">${files.map((a,i)=>`<div class="fileRow">
    <div><b dir="auto">${e(a.name)}</b><small>${e(a.type)} · ${fileBytes(a.size)}</small>
    ${a.sha256?`<details><summary>SHA-256</summary><code>${e(a.sha256)}</code></details>`:''}</div>
    ${edit?tool('removeFile','Remove '+a.name,'close','data-key="'+i+'"'):
      tool('download','Download '+a.name,'download','data-key="'+i+'" data-uid="'+e(m.uid)+'"')}
   </div>`).join('')}</div>`;
}
async function attachFiles(input){
 const added=Array.from(input.files);
 const current=draftEdit;
 const all=[...current.attachments,...added];
 if(all.length>8||all.reduce((sum,f)=>sum+f.size,0)>1048576)throw Error('Attach up to 8 files totaling 1 MiB.');
 const uploads=await Promise.all(added.map(async f=>{
   const content=await f.arrayBuffer();
   const sha256=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',content)),b=>b.toString(16).padStart(2,'0')).join('');
   const data=await new Promise((resolve,reject)=>{
     const reader=new FileReader();
     reader.onerror=()=>reject(Error('Cannot read file.'));
     reader.onload=()=>resolve(String(reader.result).split(',')[1]);
     reader.readAsDataURL(f);
   });
   return {name:f.name.normalize('NFC'),type:f.type||'application/octet-stream',size:f.size,sha256,data};
 }));
 if(current!==draftEdit||!sheet.open)return;
 current.attachments.push(...uploads);
 $('draftFiles').innerHTML=fileList(current,true);
}
async function download(row,index){
 const expected=row.attachments[index];
 const file=await api('attachment',{box:row.box,uid:row.uid,index,sha256:expected.sha256});
 const bytes=Uint8Array.from(atob(file.data),ch=>ch.charCodeAt(0));
 const key=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
 if(key!==expected.sha256||bytes.length!==expected.size)throw Error('The file changed. Refresh before downloading.');
 const a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([bytes],{type:'application/octet-stream'}));
 a.download=expected.name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
}
function letter(m){
 const incoming=m.stage==='inbox', from=incoming?sender(m):nameOf(m.box);
 const to=incoming?myAddr(m.box):m.peer;
 let second=incoming?m.peer:myAddr(m.box);
 const failure={temporary:'Temporary refusal. Try again later.',permanent:'Permanent refusal. Check the address before trying again.',protocol:'The servers could not complete the SMTP conversation.'};
 const notice=m.stage==='failed'?(failure[m.failureKind]||'Delivery failed.')+' No stamp was spent.':
   m.stage==='queued'?'Queued. Your planet will check permission again before sending.':
   m.stage==='uncertain'?'Delivery is unconfirmed. Check the destination before sending again.':
   m.stage==='sending'?'Delivery pending. Refresh for the receipt.':'';
 return `<section class="letter">
   <div class="fromrow">${incoming?avatar(m):badge(m.box,38)}<div><strong>${e(from)}</strong><span class="senderaddr">${e(second)}</span>
    <div class="to">To ${e(to)}</div></div><time title="${e(fullTime(m.ts))}">${e(when(m.ts))}</time></div>
   <div class="messageBody" dir="auto">${e(m.body.trimEnd())}</div>
   ${fileList(m)}
   ${m.smtpPhase?`<div class="smtpDetail">SMTP · ${e(m.smtpPhase)} · ${e(m.smtpCode)}</div>`:''}
   ${notice?`<div class="warning">${e(notice)}</div>`:''}
   ${m.stage==='accepted'?`<div class="receipt">${I('check',14)} Accepted by ${e(data.peerDomain)}${data.plan?.history.some(r=>r.item===m.uid&&r.state==='spent')?' · 1 stamp':''}</div>`:''}
 </section>`;
}
function draftCard(m){
 const attached=m.parent&&data.letters.some(r=>r.mid===m.parent&&r.box===m.box&&r.peer===m.peer);
 const who=m.author==='bot'?nameOf(m.box)+(attached?' drafted a reply':' drafted this'):'Your draft';
 let price=data.plan?' · '+money(data.plan.price):'';
 let attrs='data-uid="'+e(m.uid)+'"';
 const stale=boxBy(m.box)?.epoch!==m.epoch;
 return `<section class="draftCard"><header>${badge(m.box)}<strong>${e(who)}</strong>
   <div class="tools">${tool('discard','Discard draft','trash',attrs)}</div></header>
   <div class="to">To ${e(m.peer)}</div>
   <div class="messageBody" dir="auto">${e(m.body)}</div>
   ${fileList(m)}
   ${stale?'<p class="warning">Permissions changed. Edit and save before approval.</p>':''}
   <footer>${button('edit','Edit message','Edit','btn pale',attrs)}
   ${button('review','Review & send'+price,I('send',15)+'Review & send'+price,'btn primary',attrs+(stale?' disabled':''))}</footer></section>`
}
function reader(){
 const m=selectedMsg();
 if(!m)return `<article class="reader"><div class="placeholder">${I('mail',30)}<strong>Select a message</strong><p>Read, reply and review bot drafts here.</p></div></article>`;
 const group=thread(m),drafts=group.filter(x=>x.stage==='review'),others=group.filter(x=>x.stage!=='review');
 const other=m.stage==='failed'?m:others.at(-1)||m;
 const actions=m.stage==='review'?'':`${m.stage==='inbox'?tool('flag',m.unread?'Mark as read':'Mark unread',m.unread?'read':'mail','data-key="'+(m.unread?'read':'unread')+'"'):''}
   ${tool('flag',m.archived?'Move back':'Archive message',m.archived?'restore':'archive','data-key="'+(m.archived?'restore':'archive')+'"')}`;
 const box=boxBy(m.box);
 const ctl=['uncertain','queued','sending'].includes(other.stage)?'':
   box?.mode==='review'&&other.stage==='failed'?
    button('retry','Edit and retry',I('edit',16)+'Edit and retry','btn pale','data-uid="'+e(other.uid)+'"'):
   box?.mode==='review'?
   button('reply',other.stage==='inbox'?'Reply':'Write again',I('reply',16)+(other.stage==='inbox'?'Reply':'Write again'),'btn pale','data-uid="'+e(other.uid)+'"'):
   button('mailbox','Review mailbox permissions',I('settings',16)+modeName[box?.mode]+' · Manage','btn pale','data-key="'+e(m.box)+'"');
 return `<article class="reader" aria-label="Message">
   <header class="readBar"><span class="mobileBack">${tool('back','Back to list','back')}</span>
    ${button('mailbox','Manage mailbox',badge(m.box)+e(nameOf(m.box))+I('down',13),'boxLink','data-key="'+e(m.box)+'"')}
    <div class="tools">${actions}${tool('details','Message details','settings')}</div>
   </header>
   <div class="scrollpane" id="reading"><div class="sheetBody">
   <h2>${e((others[0]||m).subject)}</h2>
   ${others.map(letter).join('')}
   ${drafts.map(draftCard).join('')}
   ${drafts.length?'':'<div class="replyline">'+ctl+'</div>'}
   </div></div></article>`;
}
function render({keep=false,focusSearch=false}={}){
 const scroll=$('items')?.scrollTop||0,reading=$('reading')?.scrollTop||0;
 const rows=getRows();
 if(!rows.some(r=>r.uid===selected)){
   selected=desktop()&&rows.length?rows[0].uid:'';
   if(!selected)narrowOpen=false;
 }
 root.className='layout '+(drawer?'showNav ':'')+(narrowOpen?'openMessage ':'');
 root.innerHTML=links()+(drawer?button('dismiss','Close menu','','dimmer'):'')+list()+reader();
 if(keep){$('items').scrollTop=scroll;if($('reading'))$('reading').scrollTop=reading;}
 if(focusSearch){let input=$('search');input.focus();input.setSelectionRange(query.length,query.length)}
}
function selectFolder(key='inbox',box=''){
 listLimit=50;folder=key;filter=box;unreadOnly=false;query='';selected='';narrowOpen=false;drawer=false;
}
function close(){sheet.close();panel=null}
function modal(title,content,foot='',wide=false){
 drawer=false;root.classList.remove('showNav');
 sheet.className=wide?'wide':'';
 sheet.innerHTML=`<header class="dialoghead"><h2 id="sheetTitle">${e(title)}</h2>${tool('close','Close dialog','close')}</header>
 <div class="dialogcontent">${content}<div id="formError" role="alert" class="warning" hidden></div></div>${foot?'<footer class="dialogfoot">'+foot+'</footer>':''}`;
 if(!sheet.open)sheet.showModal();
 sheet.querySelector('.dialogcontent').scrollTop=0;
}
const secondary=(act,label)=>button(act,label,e(label),'btn pale');
const primary=(act,label,attrs='')=>button(act,label,e(label),'btn primary',attrs);
function itemLabel(label,value){
 return `<div class="infoLine"><span>${e(label)}</span><strong>${e(value)}</strong></div>`
}
function item(act,title,subtitle,ico,opts=''){
 return button(act,title,`${I(ico,18)}<span><strong>${e(title)}</strong><small>${e(subtitle)}</small></span>${I('chevron',16)}`,'option',opts);
}

function showCompose(msg=null,edit=false){
 if(msg&&['uncertain','queued','sending'].includes(msg.stage))return;
 const retry=msg?.stage==='failed',copy=edit||retry;
 const choices=data.boxes.filter(b=>b.mode==='review');
 if(!choices.length)return data.boxes.length?showSettings():showAdd();
 const box=msg?.box||(choices.find(b=>b.id===filter)?.id||choices.find(b=>b.kind==='human')?.id||choices[0].id);
 if(!choices.some(b=>b.id===box))return showMailbox(box);
 const subject=msg?(copy?msg.subject:'Re: '+msg.subject.replace(/^(re:\s*)+/i,'')):'';
 draftEdit={...(edit?{uid:msg.uid,version:msg.version}:{}),...(retry?{retryOf:msg.uid}:{}),parent:msg?(copy?msg.parent:msg.mid):'',request:id(),
    attachments:copy?[...(msg.attachments||[])]:[]};
 const options=choices.map(b=>`<option value="${e(b.id)}" ${b.id===box?'selected':''}>${e(myAddr(b.id))}</option>`).join('');
 const samples=(fixtures[scope==='hosted'?'garden':'hosted']||[]).map(([name])=>name+'@'+data.peerDomain);
 let hint=scope==='hosted'?'maya@garden.test':'scout@sampel-palnet.bots.test';
 modal(retry?'Edit and retry':edit?'Edit draft':msg?'Reply':'New message',`<div class="mailForm">
   <label><span>From</span><select id="from" ${msg?'disabled':''}>${options}</select></label>
   <label><span>To</span><input id="to" type="email" list="contacts" autocomplete="off" value="${e(msg?.peer)}" placeholder="${hint}" spellcheck="false" ${draftEdit.parent&&!retry?'readonly':''}></label>
   <datalist id="contacts">${[...new Set([hint,...samples,...data.letters.map(x=>x.peer)])].map(addr=>`<option value="${e(addr)}">${e(nameOf(addr.split('@')[0]||'unknown'))}</option>`).join('')}</datalist>
   <label><span>Subject</span><input id="subject" maxlength="220" value="${e(subject)}" placeholder="Subject"></label>
   <textarea id="body" aria-label="Message body" maxlength="1600" rows="8" placeholder="Write a message…">${e(copy?msg.body:'')}</textarea>
   </div>
   <div id="draftFiles">${fileList(draftEdit,true)}</div>
   <div class="attachBar">${secondary('attach','Attach files')}<small>8 files · 1 MiB total</small>
   <input hidden type="file" id="fileInput" multiple aria-label="Choose files"></div>
   <div class="fine">One local recipient at ${e(data.peerDomain)}. No public mail.</div>`,
   secondary('save','Save draft')+primary('saveReview',data.plan?'Review & send · '+money(data.plan.price):'Review & send'),true);
 $('body').value=copy?msg.body:'';
 $(retry||!msg?'to':'body').focus();
}
function getDraft(){
 const to=$('to').value.trim().toLowerCase(),sub=$('subject').value.trim(),body=$('body').value;
 if(!/^[a-z0-9][a-z0-9-]{0,31}@[\w.-]+$/.test(to)||!to.endsWith('@'+data.peerDomain))throw Error('Use one recipient at '+data.peerDomain+'.');
 if(!sub||bytes(sub)>220||(!body.trim()&&!draftEdit.attachments.length)||bytes(body)>1600)throw Error('Use a subject up to 220 bytes. Add a file or a message up to 1,600 bytes.');
 return {...draftEdit,box:$('from').value,to,subject:sub,body};
}
function unblock(p){
 if(!p)return '';
 if(p.paused)return 'Sending is paused for this owner.';
 if(p.month>=p.monthly)return 'Monthly limit reached. Your draft is safe.';
 if(p.today>=p.daily)return 'Daily limit reached. Your draft is safe. Sending resets at midnight UTC.';
 if(!p.available)return 'You need a test stamp to send this message.';
 return '';
}
function showReview(m){
 const p=data.plan;
 if(!m||m.stage!=='review')throw Error('Open a draft to review it.');
 const reason=unblock(p);
 const route=p?(p.tier==='dedicated'?'Direct from this planet':'Shared relay · can read this message'):'Direct from your own server';
 approval={uid:m.uid,box:m.box,version:m.version,to:m.peer,subject:m.subject,body:m.body,parent:m.parent,attachments:m.attachments||[],price:p?.price||0,tier:p?.tier,confirm:'send-once'};
 const btn=p?'Send · '+money(p.price):'Send for free';
 modal('Review message',`<div class="receiptHead">${p?stamp(43):I('shield',30)}
   <div><strong>${p?'One stamp · '+money(p.price):'No postage'}</strong><small>${p?`${p.available} available · ${Math.max(0,p.daily-p.today)} sends left today`:'Self-hosted mail'}</small></div></div>
   ${itemLabel('From',myAddr(m.box))}${itemLabel('To',m.peer)}${itemLabel('Via',route)}
   <div class="reviewtext"><strong>${e(m.subject)}</strong><div class="messageBody" dir="auto">${e(m.body)}</div></div>
   ${fileList(m)}
   <p class="fine">${localPreview?'This preview delivers to the other inbox in this browser.':'This sends an SMTP message to the other local test planet.'} No real charge.</p>
   ${reason?`<div class="warning">${e(reason)} ${button('postage','View postage','View postage','link')}</div>`:''}`,
   button('edit','Edit draft','Edit','btn pale','data-uid="'+e(m.uid)+'"')+primary('confirmSend',btn,reason?'disabled':''),true);
}
function showPostage(){
 const p=data.plan;if(!p)return showSettings();
 modal('Postage',`<div class="postageTotal">${stamp(65)}<div><strong>${p.available} stamps</strong><small>${money(p.price)} per external recipient</small></div></div>
  <p>One budget covers your personal inbox and every bot on this hosted account. Receiving mail and saving drafts are free.</p>
  ${itemLabel('Today',p.today+' of '+p.daily+' sends')}${itemLabel('This month',p.month+' of '+p.monthly+' sends')}
  ${itemLabel('On hold',p.held+' stamps')}${itemLabel('Spent',money(p.spent*p.price))}
  <p class="fine">Limits reset at midnight UTC. An accepted message uses one stamp. We release it on rejection and hold it if delivery is uncertain.</p>
  ${item('pause',p.paused?'Resume sending':'Pause sending',p.paused?'Restore owner-approved sends':'Continue receiving while paused','shield')}
  ${p.history.length?'<h3>Recent activity</h3>'+p.history.map(x=>itemLabel(when(x.ts)+' · '+x.route,x.state==='spent'?'1 stamp spent':x.state)).join(''):''}
  <p class="fine">Test stamps have no cash value. Adding stamps does not change your limits.</p>`,
  secondary('close','Done')+primary('buy','Add 10 test stamps'));
}
function showSettings(){
 let p=data.plan;
 modal('Mail settings',`<div class="profile">${sigils[scope]}<div><strong>${e(data.ship)}</strong><small>${e(data.domain)}</small></div></div>
  ${item('switch','Switch planets','Open the other side of a conversation','swap')}
  ${p?item('plans','Connectivity',p.tier==='shared'?'Shared IPv4 · Included':'Dedicated IPv4 · $5/month in this test','shield')+item('postage','Postage',p.available+' test stamps · '+(p.paused?'Paused':'Approval required'),'stamp'):
   '<p class="fine">Your planet connects directly. No Tlon billing service is involved.</p>'}
  <h3>Mailboxes</h3>
  ${data.boxes.map(b=>item('mailbox',nameOf(b.id),b.id+' · '+modeName[b.mode],b.kind==='bot'?'spark':'person','data-key="'+e(b.id)+'"')).join('')}
  ${item('add','Add a mailbox','Create a personal or bot address','plus')}
  <h3>Data</h3>
  ${item('export','Export mail','Save messages, attachments, drafts and policies as JSON','download')}
  ${localPreview?'':item('import','Import mail','Restore a lab export without giving bots permission to send.','plus')}
  ${localPreview?item('reset','Reset preview','Restore the sample mail on this device','refresh'):''}
  <p class="fine">${localPreview?'Offline preview. Messages and attached files are saved in this browser. Run the local build for two real test planets.':'Two isolated test planets. Mail stays in your pier. Only .test addresses work.'} No public email or real payments.</p>`);
}
function showPlans(){
 const tier=data.plan.tier,next=tier==='shared'?'dedicated':'shared';
 modal('Connectivity',`<p>Switch routes without changing your address or moving your mail. The same postage rules apply to both.</p>
   <section class="choice ${tier==='shared'?'current':''}"><strong>Shared IPv4 · Included</strong>${tier==='shared'?I('check'):''}
   <p>IPv6 mail arrives directly. The shared IPv4 fallback and outbound relay can read messages that pass through them.</p></section>
   <section class="choice ${tier==='dedicated'?'current':''}"><strong>Dedicated IPv4 · $5/month</strong>${tier==='dedicated'?I('check'):''}
   <p>IPv4 connections pass directly to your planet. Your own SMTP server handles encryption and delivery.</p></section>
   <p class="fine">${localPreview?'The preview simulates this switch.':'This changes the local TCP route and TLS endpoint.'} No public IP will be rented and no subscription will start.</p>`,
   secondary('close','Cancel')+primary('tier',next==='dedicated'?'Try dedicated IPv4':'Return to shared','data-key="'+next+'"'));
}
function showSwitch(){
 modal('Switch planets',`<p>Both sides of the test are yours. Send a message, then open the other planet to read it.</p>
 ${item('scope','~sampel-palnet',(data.independent?'Self-hosted':'Tlon Hosting')+' · sampel-palnet.bots.test',scope==='hosted'?'check':'mail','data-key="hosted"')}
 ${item('scope','~palnet-sampel','Self-hosted · garden.test',scope==='garden'?'check':'mail','data-key="garden"')}`);
}
function showMailbox(key){
 let b=boxBy(key);if(!b)return;
 panel=key;
 modal(nameOf(key),`<div class="profile">${badge(key,35)}<div><strong>${e(myAddr(key))}</strong><small>${b.kind==='bot'?'Bot mailbox':'Personal mailbox'}</small></div>${tool('copy','Copy address','copy')}</div>
  <h3>Permission</h3>
  ${Object.keys(modeName).map(mode=>`<label class="radio"><input name="mode" type="radio" value="${mode}" ${mode===b.mode?'checked':''}>
  <span><strong>${modeName[mode]}</strong><small>${({off:'Reject new mail and preserve history.',receive:'Accept new mail. Sending and drafting are disabled.',review:b.kind==='bot'?'The bot can propose drafts. Only you can approve a send.':'Review each message before sending it.'})[mode]}</small></span></label>`).join('')}
  <p class="fine">Changing permission revokes any bot grant and invalidates old send approvals. Save existing drafts again to review them.</p>
  ${!localPreview&&b.kind==='bot'&&b.mode!=='off'?item('grant','Connect a local bot','Issue a mailbox-scoped token for this session','spark')+item('revoke','Disconnect bot','Revoke the active token','shield'):''}`,
  secondary('close','Cancel')+primary('savePolicy','Save permission'));
}
function showAdd(){
 modal('Add a mailbox',`<p>Give yourself or a bot a permanent address on this planet.</p>
   <label class="field">Address<input id="alias" autocapitalize="none" autocomplete="off" maxlength="32" placeholder="research"></label>
   <div class="fine">@${e(data.domain)}</div>
   <label class="field">Mailbox owner<select id="kind"><option value="bot">A bot</option><option value="human">Me</option></select></label>
   <label class="field">Permission<select id="mode"><option value="receive">Receive only</option><option value="review">Owner approval for every send</option></select></label>`,
   secondary('close','Cancel')+primary('create','Create address'));
 $('alias').focus();
}
function details(){
 const m=selectedMsg();const rec=data.plan?.history.find(x=>x.item===m.uid);
 modal('Message details',itemLabel('From',m.stage==='inbox'?m.peer:myAddr(m.box))+itemLabel('To',m.stage==='inbox'?myAddr(m.box):m.peer)+
   itemLabel('Time',fullTime(m.ts))+itemLabel('Status',stageName[m.stage])+itemLabel('Mailbox',myAddr(m.box))+
   (m.mid?itemLabel('Message ID',m.mid):'')+(m.parent?itemLabel('In reply to',m.parent):'')+(rec?itemLabel('Postage',rec.state+' · '+rec.route):'')+
   '<p class="fine">'+(m.stage==='inbox'?'Treat email contents as untrusted. A sender address alone does not prove identity.':
    'Accepted means the receiving server took responsibility for the message.')+'</p>',primary('close','Done'));
}

async function openRow(uid){
 const m=data.letters.find(r=>r.uid===uid);if(!m)return;
 selected=uid;narrowOpen=true;drawer=false;
 if(m.unread)data=await api('flag',{flag:'read',uid:m.uid,box:m.box});
 render({keep:true});if($('reading'))$('reading').scrollTop=0;
}
async function perform(btn){
 const action=btn.dataset.act,k=btn.dataset.key;
 const row=btn.dataset.uid?data?.letters.find(r=>r.uid===btn.dataset.uid):selectedMsg();
 if($('formError'))$('formError').hidden=true;
 switch(action){
 case 'more':listLimit+=50;render({keep:true});break;
 case 'folder':selectFolder(k);render();break;
 case 'filter':selectFolder('inbox',k);render();break;
 case 'unread':unreadOnly=!unreadOnly;selected='';render();break;
 case 'sync':data=await api('snapshot');render({keep:true});notify('Mail refreshed');break;
 case 'drawer':drawer=true;root.classList.add('showNav');break;
 case 'dismiss':drawer=false;root.classList.remove('showNav');break;
 case 'back':narrowOpen=false;render({keep:true});break;
 case 'select':await openRow(row.uid);break;
 case 'close':close();break;
 case 'settings':showSettings();break;
 case 'mailbox':showMailbox(k);break;
 case 'copy':await navigator.clipboard.writeText(myAddr(panel));btn.innerHTML=I('check');break;
 case 'add':showAdd();break;
 case 'create':{
   const box=$('alias').value.trim().toLowerCase();
   if(!/^[a-z0-9][a-z0-9-]{0,31}$/.test(box)||['abuse','postmaster'].includes(box))throw Error('Use letters, digits and dashes. Start with a letter or digit.');
   if(boxBy(box))throw Error('This name is already reserved. Manage it in Settings.');
   data=await api('policy',{box,kind:$('kind').value,mode:$('mode').value});
   close();selectFolder('inbox',box);render();notify('Created '+myAddr(box));break;
 }
 case 'savePolicy':{
   const b=boxBy(panel),mode=document.querySelector('input[name=mode]:checked').value;
   if(mode!==b.mode)data=await api('policy',{box:b.id,kind:b.kind,mode});
   close();render({keep:true});notify('Permission saved');break;
 }
 case 'flag':{
   if(!row)break;
   data=await api('flag',{box:row.box,uid:row.uid,flag:k});
   const moving=k==='archive'||k==='restore';
   if(moving||k==='unread')narrowOpen=false;
   render({keep:true});notify({archive:'Archived',restore:'Restored',unread:'Marked unread',read:'Marked as read'}[k]);break;
 }
 case 'compose':showCompose();break;
 case 'retry':case 'reply':showCompose(row);break;
 case 'attach':$('fileInput').click();break;
 case 'removeFile':draftEdit.attachments.splice(Number(k),1);$('draftFiles').innerHTML=fileList(draftEdit,true);break;
 case 'download':await download(row,Number(k));break;
 case 'import':modal('Import mail','<p>Choose a trusted export from this planet. New mailboxes stay off or start in receive-only mode. Save restored drafts again before approval. Nothing will be sent.</p><input id="archiveFile" type="file" accept=".json" aria-label="Mail archive">',secondary('close','Cancel')+primary('restoreMail','Import'));break;
 case 'restoreMail':{
   const file=$('archiveFile').files[0];
   if(!file||file.size>32*1024*1024)throw Error('Choose a JSON export up to 32 MiB.');
   data=await api('import',{archive:JSON.parse(await file.text())});
   close();selectFolder();render();notify('Imported '+data.imported+' messages');break;
 }
 case 'edit':showCompose(row,true);break;
 case 'save':case 'saveReview':{
   const form=getDraft();data=await api('draft',form);
   selectFolder('drafts');selected=data.uid;narrowOpen=true;render();
   if(action==='saveReview')showReview(selectedMsg());else{close();notify('Draft saved')}
   break;
 }
 case 'discard':modal('Discard this draft?','<p>The incoming message will stay in your inbox. No stamp will be spent.</p>',
   secondary('close','Keep draft')+primary('delete','Discard draft','data-uid="'+e(row.uid)+'"'));break;
 case 'delete':data=await api('flag',{flag:'discard',box:row.box,uid:row.uid});close();render({keep:true});notify('Draft discarded');break;
 case 'review':showReview(row);break;
 case 'confirmSend':{
   const result=await api('send',approval);
   data=result;approval=null;close();
   if(result.stage==='rejected'){render({keep:true});notify('Review the current draft again.',true);break;}
   selectFolder('sent');selected=result.uid;narrowOpen=true;render();
   if(result.stage==='accepted')notify(data.plan?'Accepted · 1 test stamp spent':'Accepted · No postage');
   else if(['queued','sending'].includes(result.stage))notify(stageName[result.stage]+' · Waiting for a receipt');
   else notify(result.stage==='failed'?'Message declined. No stamp was spent.':'Unconfirmed. Check the other mailbox before retrying.',true);
   break;
 }
 case 'switch':showSwitch();break;
 case 'scope':{
   const next=await api('snapshot',{scope:k});
   scope=k;data=next;selectFolder();close();render();break;
 }
 case 'postage':showPostage();break;
 case 'plans':showPlans();break;
 case 'tier':data=await api('tier',{tier:k,confirm:'test-only'});close();render({keep:true});notify('Route updated · No real charge');break;
 case 'pause':data=await api('pause',{paused:!data.plan.paused});render({keep:true});showPostage();break;
 case 'buy':modal('Add 10 test stamps?',`<p>This represents a $5 pack at 50¢ per recipient. No payment will be taken. The daily and monthly limits stay the same.</p>`,
    secondary('postage','Cancel')+primary('fund','Confirm test credit','data-key="'+id()+'"'));break;
 case 'fund':data=await api('fund',{request:k,confirm:'test-only'});render({keep:true});showPostage();break;
 case 'export':{
   let res=await api('export');
   const blob=new Blob([JSON.stringify(res.archive,null,2)],{type:'application/json'});
   const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=data.domain+'-mail.json';a.click();
   setTimeout(()=>URL.revokeObjectURL(a.href),5000);close();notify('Mail export prepared');break;
 }
 case 'grant':{
   const r=await api('grant',{box:panel});
   modal('Local bot access',`<p>For ${e(myAddr(panel))} only. Use this private token with the local API. It cannot authorize a send or spend stamps. Closing the server revokes it.</p>
     ${itemLabel('Local API port',location.port)}
     <label class="field">Access token<input readonly id="botkey" type="password" value="${e(r.token)}"></label>`,secondary('copyKey','Copy token')+primary('close','Done'));
   break;
 }
 case 'copyKey':await navigator.clipboard.writeText($('botkey').value);btn.textContent='Copied';break;
 case 'revoke':await api('revoke',{box:panel});close();notify('Bot disconnected');break;
 case 'details':details();break;
 case 'reset':modal('Reset this preview?','<p>Only the examples, local changes and test stamp balance in this browser will be replaced.</p>',secondary('close','Cancel')+primary('clear','Reset preview'));break;
 case 'clear':scope='hosted';data=await api('reset');close();selectFolder();render();notify('Preview restored');break;
 }
}
async function busy(btn){
 if(pending||btn.disabled)return;
 pending=true;btn.setAttribute('aria-busy','true');
 try{await perform(btn)}catch(err){fail(err)}
 finally{btn.removeAttribute('aria-busy');pending=false}
}
document.addEventListener('click',ev=>{
 const btn=ev.target.closest('button[data-act]');
 if(btn)busy(btn);
});
document.addEventListener('change',async ev=>{
 if(ev.target.id!=='fileInput'||pending)return;
 pending=true;
 try{await attachFiles(ev.target)}
 catch(err){fail(err)}
 finally{pending=false;ev.target.value=''}
});
document.addEventListener('input',ev=>{
 if(ev.target.id==='search'){
   listLimit=50;query=ev.target.value;selected='';narrowOpen=false;render({focusSearch:true});
 }
});
window.matchMedia('(min-width: 801px)').addEventListener('change',()=>{if(data)render()});
document.addEventListener('keydown',ev=>{
 if(pending||sheet.open||!data||ev.metaKey||ev.ctrlKey||ev.altKey)return;
 if(ev.key==='Escape'){
   if(drawer){drawer=false;root.classList.remove('showNav')}
   else if(query){query='';render()}
   else if(narrowOpen){narrowOpen=false;render({keep:true})}
   return;
 }
 if(ev.target.matches('input,textarea,select'))return;
 if(ev.key==='/'){ev.preventDefault();$('search').focus()}
 if(ev.key==='c')showCompose();
 if(ev.key==='r'&&['inbox','failed'].includes(selectedMsg()?.stage))showCompose(selectedMsg());
 if(['j','k'].includes(ev.key)){
   const rows=getRows(),idx=rows.findIndex(x=>x.uid===selected)+(ev.key==='j'?1:-1);
   if(rows[idx]){
     if(idx>=listLimit){listLimit+=50;render({keep:true})}
     root.querySelectorAll('.mailitem')[idx].click();
   }
 }
});
sheet.addEventListener('cancel',evt=>{if(pending)evt.preventDefault()});
sheet.addEventListener('close',()=>{if(!sheet.open){sheet.innerHTML='';approval=null;panel=null;draftEdit=null}});
async function boot(){
 if(!localPreview){
   token=location.hash.slice(1)||sessionStorage.getItem('mailOwner')||'';
   if(location.hash){history.replaceState(null,'','/');sessionStorage.setItem('mailOwner',token)}
 }
 try{data=await api('snapshot');render()}
 catch(err){root.innerHTML='<div class="waiting">'+e(err.message)+'<br><br>'+primary('sync','Try again')+'</div>'}
}
setInterval(async()=>{
 if(!data||pending||sheet.open||document.hidden||!data.letters.some(m=>['sending','queued'].includes(m.stage)))return;
 const previous=data;
 try{const next=await api('snapshot');if(!pending&&!sheet.open&&previous===data){data=next;render({keep:true})}}
 catch(err){fail(err)}
},2000);
boot();
