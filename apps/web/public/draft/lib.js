// Small helpers and the pieces every screen shares.
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const $=(q,e=document)=>e.querySelector(q),$$=(q,e=document)=>[...e.querySelectorAll(q)];
const p$=n=>n>=100?'£'+(n/100).toFixed(2):(+n.toFixed(1))+'p';
const npc=id=>NPCS.find(n=>n.id==id),npcOf=page=>npc(PAGES[page]?.npc),reel=id=>REELS.find(r=>r.id==id);
const reelsOf=n=>REELS.filter(r=>n.pages.includes(r.page)),waiting=rs=>rs.filter(r=>r.status=='ready');
const vars=n=>n?`--c:${n.c};--pale:${n.pale};--deep:${n.deep}`:'';
const cnt=n=>n?`<span class="n">${n}<span class="sr"> waiting for you</span></span>`:'';
const many=(n,w)=>`${n} ${w}${n==1?'':'s'}`;
/* Everything the draft remembers while it is open. */
const S={home:'rooms',paused:false,spent:4127,cap:10000,limit:10,stronger:false,sel:[],stf:'all',pgf:'all',auto:true,compare:true,ladder:{basil:1,nova:0,pip:2},
 mk:{npc:'basil',page:'faceless-kitchen',kinds:['animation'],look:0,style:'auto',q:'standard',topic:'',themes:['always show the price'],angles:[],count:5,preview:false,done:false},
 week:{},wkpage:'faceless-kitchen',tpl:'all',tb:{look:1,type:'text',pal:0,move:'Snappy',scene:0,sound:true,variety:true,lines:['me: i am not going to text them','also me, 2 minutes later:','hey. are you awake?'],msgs:[]},
 af:'all',as:'',ak:'all',plan:'all',writer:'Claude',cost:[2310,1204,613],quick:{step:0,topic:'',hook:0},hire:{step:0,name:'',handle:'',c:'#7cf2c4',shape:'ghost',eyes:'happy',hat:'headphones',ans:{}},drafts:{},shots:4,learned:false,eyesgoal:4,keys:{Claude:1,Gemini:1,YouTube:1}};
const wk=k=>S.week[k]??={mode:k=='lovedripworld'?0:1,per:PAGES[k].daily,kinds:['animation','text']};
/* buttons and links */
const bt=(t,i,cls,a,v='',x='')=>`<button type="button" class="btn ${cls||''}" data-a="${a}" data-v="${esc(v)}" ${x}>${i?ic(i):''}${t?`<span>${t}</span>`:''}</button>`;
const ln=(t,i,cls,h)=>`<a class="btn ${cls||''}" href="#${h}">${i?ic(i):''}<span>${t}</span></a>`;
const say=(t,i,cls,v)=>bt(t,i,cls,'say',v);
const chip=(t,on,a,v='',x='')=>`<button type="button" class="chip ${on?'on':''}" data-a="${a}" data-v="${esc(v)}" aria-pressed="${!!on}" ${x}>${t}</button>`;
const keep=(t,a,v)=>`<span class="chip keep">${esc(t)}<button type="button" data-a="${a}" data-v="${esc(v)}" aria-label="Remove ${esc(t)}" style="display:grid;place-items:center;width:28px;height:28px;margin-right:-9px">${ic('x')}</button></span>`;
const sw=(on,a,label,v='')=>`<button type="button" class="sw" role="switch" aria-checked="${!!on}" aria-label="${esc(label)}" data-a="${a}" data-v="${esc(v)}"></button>`;
const tag=(t,c='')=>`<span class="tag ${c}">${t}</span>`;
const works=tag('Works','works'),partly=tag('Partly built'),notyet=tag('Not built yet','no'),later=tag('Later','no'),idea=tag('New idea','idea');
const head=(h,p,acts='')=>`<header class="head"><div><h1>${h}</h1>${p?`<p>${p}</p>`:''}</div>${acts?`<div class="row">${acts}</div>`:''}</header>`;
const sec=(h,p='',r='')=>`<div class="sec"><h2>${h}</h2>${r?`<div class="sp">${r}</div>`:''}${p?`<p>${p}</p>`:''}</div>`;
const box=(h,body,r='',cls='')=>`<section class="box ${cls}">${h?`<h3>${h}${r?`<small>${r}</small>`:''}</h3>`:''}${body}</section>`;
const fld=(l,v='',o={})=>`<label class="f">${l}${o.area?`<textarea rows="${o.area}" name="${o.name||''}" placeholder="${esc(o.ph||'')}">${esc(v)}</textarea>`:o.opts?`<select name="${o.name||''}" ${o.a?`data-ch="${o.a}"`:''}>${o.opts.map(x=>{const[k,t]=Array.isArray(x)?x:[x,x];return`<option value="${esc(k)}" ${k==v?'selected':''}>${esc(t)}</option>`}).join('')}</select>`:`<input name="${o.name||''}" type="${o.type||'text'}" value="${esc(v)}" placeholder="${esc(o.ph||'')}" ${o.a?`data-in="${o.a}"`:''}>`}${o.hint?`<small>${o.hint}</small>`:''}</label>`;
const bar=(p,c='')=>`<div class="bar" role="img" aria-label="${Math.round(p)}%"><i style="width:${p}%;${c?'background:'+c:''}"></i></div>`;
const empty=(t,a='')=>`<div class="box notyet" style="text-align:center;padding:34px 20px"><p class="mute" style="margin-bottom:${a?14:0}px">${t}</p>${a}</div>`;
const saysaved=v=>`data-f="say" data-v="${esc(v)}"`;
/* a page on Instagram, drawn as a phone */
function phone(k){const p=PAGES[k],n=npc(p.npc),rs=REELS.filter(r=>r.page==k&&r.cover),cells=[...rs,...Array(9)].slice(0,9);
 return`<div class="phone" style="${vars(n)}"><div class="scr"><div class="bar0">${n?av(n,20):ic('users')}<span style="overflow:hidden;text-overflow:ellipsis">${p.h.slice(1)}</span></div><div class="g">${cells.map(r=>r?`<img src="${cov(r.cover)}" alt="" loading="lazy">`:'<i></i>').join('')}</div></div></div>`}
function reelCard(r,o={}){const n=npcOf(r.page),st=ST[r.status];return`<article class="reel ${r.status=='killed'?'dim':''}" style="${vars(n)}">
 ${o.tick&&r.status!='making'?`<button type="button" class="tick" role="checkbox" aria-checked="${S.sel.includes(r.id)}" aria-label="Pick to make again: ${esc(r.hook)}" data-a="tick" data-v="${r.id}"><i>${ic('check')}</i></button>`:''}
 <a href="#reel-${r.id}" class="pic">${r.cover?`<img src="${cov(r.cover)}" alt="" loading="lazy">${tag(st[0],st[1])}`:`<span class="busy"><span class="spin"></span><b style="color:var(--ink)">${r.pct}%</b>${esc(r.step)}</span>`}</a>
 <a href="#reel-${r.id}"><b>${esc(r.hook)}</b></a><small>${o.who===0?'':esc(PAGES[r.page].h)+' · '}${KIND[r.kind]} · ${r.when}</small></article>`}
const reelGrid=(rs,o)=>rs.length?`<div class="reels">${rs.map(r=>reelCard(r,o)).join('')}</div>`:empty('No reels here yet.',ln('Make some','wand-sparkles','','make'));
function redoBar(shown){const rs=S.sel.map(reel).filter(Boolean);if(!rs.length)return'';const c=rs.reduce((a,r)=>a+r.cost,0);
 return`<div class="redo"><p><b>${many(rs.length,'reel')} picked.</b> Making ${rs.length==1?'it':'them'} again costs about ${p$(c)}, never more than ${p$(rs.length*S.limit)}. The old ones stay.</p>${bt('Select all shown','','sm','selall',shown.map(r=>r.id).join())}${bt('Clear','','sm','selnone')}${bt(`Make ${rs.length==1?'it':'them'} again`,'refresh-cw','sm wait','redo')}</div>`}
const NAVS=[['reels','film','All reels'],['templates','layout-template','Templates'],['assets','boxes','Asset bank'],['eyes','eye','Eyes'],['ears','ear','Ears'],['learning','graduation-cap','Learning'],['quick','zap','Quick Reel']];
const NAVC=[['money','gauge','Money and control'],['plan','map','The plan'],['keys','settings','Settings']];
/* dialogs and messages */
let tt;function toast(m){const t=$('#toast');t.textContent=m;t.classList.add('up');clearTimeout(tt);tt=setTimeout(()=>t.classList.remove('up'),3200)}
function dlg(title,body,wide){$('dialog')?.remove();document.body.insertAdjacentHTML('beforeend',`<dialog class="${wide?'wide':''}" aria-label="${esc(title)}"><div class="row no" style="margin-bottom:14px"><h2>${esc(title)}</h2><button type="button" class="btn sm sq sp" data-a="close" aria-label="Close">${ic('x')}</button></div>${body}</dialog>`);const d=$('dialog');d.addEventListener('close',()=>d.remove());d.addEventListener('click',e=>{if(e.target==d)d.close()});d.showModal()}
