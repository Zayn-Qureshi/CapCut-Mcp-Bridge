"""The control panel page (shown in a native WebView2 window by panel.py)."""

HTML = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<style>
:root{--ink:#16181D;--muted:#5D6470;--line:#E2E5EA;--bg:#F4F5F7;--card:#FFFFFF;--accent:#00B3A4;--accent-d:#00968A;--accent-bg:#E3F7F5;
--ok:#1A7F37;--ok-bg:#E8F5EC;--warn:#9A6700;--warn-bg:#FFF6DB;--fail:#C62828;--fail-bg:#FDECEC;--nav:#111317}
*{box-sizing:border-box}html,body{margin:0;height:100%}
body{font:14px/1.45 "Segoe UI",system-ui,sans-serif;color:var(--ink);background:var(--bg);display:flex;overflow:hidden}
nav{width:212px;flex:none;background:var(--nav);color:#C4C9D1;display:flex;flex-direction:column;padding:18px 12px}
.brand{display:flex;align-items:center;gap:10px;padding:2px 8px 20px;color:#fff;font-weight:600;font-size:15px}
.logo{width:30px;height:30px;border-radius:8px;background:var(--accent);display:grid;place-items:center}
nav button{all:unset;cursor:pointer;display:flex;align-items:center;gap:10px;padding:9px 12px;border-radius:7px;margin:1px 0;color:#C4C9D1}
nav button:hover{background:#1D2026}nav button.on{background:#262A31;color:#fff;box-shadow:inset 3px 0 0 var(--accent)}
nav button:focus-visible,.btn:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
nav .sep{height:1px;background:#262A31;margin:10px 6px}
nav .ver{margin-top:auto;padding:8px 12px;font-size:12px;color:#7D8590}
main{flex:1;overflow:auto;padding:26px 32px 40px}
h1{font-size:22px;font-weight:600;margin:0 0 4px}.sub{color:var(--muted);margin:0 0 22px;max-width:760px}
h2{font-size:15px;margin:22px 0 10px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px;margin-bottom:22px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px}
.stat .k{color:var(--muted);font-size:12.5px;text-transform:uppercase;letter-spacing:.04em}
.stat .v{font-size:24px;font-weight:600;margin:4px 0 2px}.stat .d{color:var(--muted);font-size:13px}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}
th{text-align:left;font-weight:600;font-size:12.5px;color:var(--muted);background:#FAFBFC;padding:10px 14px;border-bottom:1px solid var(--line)}
td{padding:10px 14px;border-bottom:1px solid var(--line);vertical-align:middle}tr:last-child td{border-bottom:0}
td.nw,th.nw{white-space:nowrap}.num{font-variant-numeric:tabular-nums}
.pill{white-space:nowrap;display:inline-flex;align-items:center;gap:6px;font-size:12.5px;font-weight:600;padding:2px 10px;border-radius:999px}
.pill.ok{color:var(--ok);background:var(--ok-bg)}.pill.warn{color:var(--warn);background:var(--warn-bg)}
.pill.fail{color:var(--fail);background:var(--fail-bg)}.pill.off{color:var(--muted);background:#EEF0F3}
.pill.live{color:#00695F;background:var(--accent-bg)}
.chip{display:inline-block;font-family:Consolas,monospace;font-size:12px;padding:1px 7px;border-radius:5px;background:#EEF0F3;color:#3B414B;margin:2px 4px 2px 0}
.btn{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:6px;padding:7px 14px;border-radius:7px;font-weight:600;font-size:13px;
border:1px solid var(--line);background:#fff;color:var(--ink);transition:background .15s,opacity .15s;white-space:nowrap}
.btn:hover{background:#F0F2F5}.btn.primary{background:var(--accent);border-color:var(--accent-d);color:#fff}
.btn.primary:hover{background:var(--accent-d)}.btn.danger{color:var(--fail)}.btn[disabled]{opacity:.5;pointer-events:none}
.btn.sm{padding:5px 10px;font-size:12.5px}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.spacer{flex:1}
.muted{color:var(--muted)}.small{font-size:12.5px}.mono{font-family:Consolas,monospace;font-size:12.5px;word-break:break-all}
.fix{color:var(--muted);font-size:13px;margin-top:3px}
.empty{padding:28px;text-align:center;color:var(--muted)}
.banner{border-color:#8EDDD5;background:#F0FBFA;margin-bottom:18px}
.thumb{width:72px;height:41px;border-radius:5px;background:#E9ECF0 center/cover no-repeat;flex:none}
.spin{width:14px;height:14px;border:2px solid #C9CED6;border-top-color:var(--ink);border-radius:50%;animation:r .8s linear infinite;flex:none}
@keyframes r{to{transform:rotate(360deg)}}
@media (prefers-reduced-motion:reduce){.spin{animation-duration:3s}*{transition:none!important}}
#toast{position:fixed;right:20px;bottom:20px;max-width:460px;padding:12px 16px;border-radius:9px;background:#16181D;color:#fff;
box-shadow:0 8px 24px rgba(0,0,0,.18);opacity:0;transform:translateY(8px);transition:opacity .25s,transform .25s;pointer-events:none;z-index:9}
#toast.show{opacity:1;transform:none}#toast.err{background:var(--fail)}
.modal{position:fixed;inset:0;background:rgba(15,18,22,.42);display:none;place-items:center;z-index:5}
.modal.show{display:grid}.modal>.card{width:min(760px,92vw);max-height:86vh;overflow:auto;padding:22px}
.modal.small>.card{width:440px}
.tools{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}
.tools .card{cursor:pointer}.tools .card:hover{border-color:#B8BEC7}
.tools .name{font-family:Consolas,monospace;font-weight:600;font-size:14px}
pre.doc{white-space:pre-wrap;font:12.5px/1.5 Consolas,monospace;background:#FAFBFC;border:1px solid var(--line);border-radius:8px;padding:12px;margin:12px 0 0}
.reader{display:grid;grid-template-columns:230px 1fr;gap:16px;align-items:start}
.topics button{all:unset;cursor:pointer;display:block;width:100%;padding:8px 12px;border-radius:7px;margin-bottom:2px}
.topics button:hover{background:#E9ECF0}.topics button.on{background:var(--accent-bg);color:#00695F;font-weight:600}
.md h1{font-size:19px}.md h2{font-size:15.5px;margin:18px 0 6px}.md h3{font-size:14px;margin:14px 0 4px}
.md p{margin:6px 0}.md ul{margin:6px 0 6px 20px;padding:0}.md li{margin:3px 0}.md code{font-family:Consolas,monospace;background:#EEF0F3;padding:0 4px;border-radius:4px;font-size:12.5px}
.kv{display:grid;grid-template-columns:170px 1fr;gap:6px 14px;font-size:13.5px}.kv .k{color:var(--muted)}
.swatch{display:inline-block;width:12px;height:12px;border-radius:3px;border:1px solid rgba(0,0,0,.15);vertical-align:-1px;margin-right:4px}
.sheet{max-width:100%;border-radius:8px;border:1px solid var(--line);margin-top:8px}
</style></head><body>
<nav>
  <div class="brand"><div class="logo"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round"><path d="M3 17c3-7 15-7 18 0"/><path d="M7 13v5M12 11.3V18M17 13v5"/></svg></div>CapCut-Bridge</div>
  <button data-p="overview" class="on">Overview</button>
  <button data-p="projects">Projects</button>
  <button data-p="styles">Styles</button>
  <div class="sep"></div>
  <button data-p="tools">Tools</button>
  <button data-p="guides">Editing guides</button>
  <div class="sep"></div>
  <button data-p="apps">AI apps</button>
  <button data-p="setup">Setup check</button>
  <div class="ver" id="ver"></div>
</nav>
<main id="main"></main>
<div id="toast" role="status" aria-live="polite"></div>
<div class="modal small" id="modal"><div class="card"><div id="mtext" style="margin-bottom:18px"></div>
<div class="row"><span class="spacer"></span><button class="btn" id="mno">Cancel</button><button class="btn primary" id="myes">OK</button></div></div></div>
<div class="modal" id="sheet"><div class="card"><div class="row" style="margin-bottom:6px"><h1 id="stitle" style="margin:0"></h1><span class="spacer"></span><button class="btn" id="sclose">Close</button></div><div id="sbody"></div></div></div>
<script>
const $ = s => document.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
let api, page = "overview", cache = {}, livePoll = null;
const PILL = {ok:["ok","OK"], warn:["warn","Check"], fail:["fail","Problem"]};

function toast(msg, err){const t=$("#toast");t.textContent=msg;t.className="show"+(err?" err":"");clearTimeout(t._h);t._h=setTimeout(()=>t.className=err?"err":"",err?7000:3500)}
function confirmBox(html, yes="OK"){return new Promise(res=>{$("#mtext").innerHTML=html;$("#myes").textContent=yes;$("#modal").className="modal small show";
  $("#myes").onclick=()=>{$("#modal").className="modal small";res(true)};$("#mno").onclick=()=>{$("#modal").className="modal small";res(false)}})}
function sheet(title, html){$("#stitle").textContent=title;$("#sbody").innerHTML=html;$("#sheet").className="modal show";return $("#sbody")}
$("#sclose").onclick=()=>$("#sheet").className="modal";
document.addEventListener("keydown",e=>{if(e.key==="Escape"){$("#sheet").className="modal";$("#modal").className="modal small"}});
async function call(name, ...args){const r = await api[name](...args); if(!r.ok){toast(r.error, true); throw new Error(r.error)} return r.data}
function busy(btn, on){if(!btn)return; if(on){btn._t=btn.innerHTML;btn.innerHTML='<span class="spin"></span>'+btn._t;btn.disabled=true}else{btn.innerHTML=btn._t;btn.disabled=false}}
const loading = txt => `<div class="card row"><span class="spin"></span><span class="muted">${txt}</span></div>`;
const secs = s => s==null?"":(s>=60?`${Math.floor(s/60)}:${String(Math.round(s%60)).padStart(2,"0")}`:`${(+s).toFixed(1)} s`);

document.querySelectorAll("nav button").forEach(b=>b.onclick=()=>{document.querySelectorAll("nav button").forEach(x=>x.classList.toggle("on",x===b));page=b.dataset.p;clearInterval(livePoll);render()});
function render(){const m=$("#main");m.scrollTop=0;({overview,projects,styles,tools,guides,apps,setup})[page](m)}

// ------------------------------------------------------------------ overview
async function overview(m){
  m.innerHTML=`<h1>Overview</h1><p class="sub">Lets AI apps (Claude, Codex, Antigravity, Cursor, VS Code, ...) edit CapCut desktop projects on this PC. It writes the project files: it never clicks or types in CapCut, and you export from CapCut yourself.</p>
  <div id="inst"></div>
  <div class="grid" id="stats"></div>
  <div class="row"><button class="btn primary" id="addall">Add to all AI apps found</button><button class="btn" id="oc">Open CapCut</button><button class="btn" id="ovo">Voiceovers folder</button></div>`;
  const card=(id,k)=>`<div class="card stat" id="${id}"><div class="k">${k}</div><div class="v"><span class="spin"></span></div><div class="d">&nbsp;</div></div>`;
  $("#stats").innerHTML=card("c1","CapCut")+card("c2","AI apps")+card("c3","Setup")+card("c4","Projects")+card("c5","Styles")+card("c6","Tools");
  const fill=(id,v,d)=>{const c=$("#"+id); if(c){c.querySelector(".v").innerHTML=v;c.querySelector(".d").innerHTML=d}};
  $("#oc").onclick=async()=>toast(await call("open_capcut"));
  $("#addall").onclick=async e=>{const b=e.currentTarget;busy(b,1);try{const list=await call("apps");let n=0;
    for(const a of list.filter(a=>a.found&&a.auto&&(!a.added||a.legacy))){await call("add_app",a.key);n++}
    cache.quick=null;toast(n?`Added to ${n} app(s). Restart them to see CapCut-Bridge.`:"Already added to every app found.");overview(m)}finally{busy(b,0)}};
  call("install_state").then(st=>{if(!st.canInstall||st.installed)return;
    $("#inst").innerHTML=`<div class="card row banner"><div><b>CapCut-Bridge is not installed on this PC yet.</b><div class="muted small">Installs it for your user (no admin rights) and adds it to every AI app found. Adds Start menu and desktop shortcuts and an entry in Settings &gt; Apps. Each app's settings file is backed up first.</div></div>
      <span class="spacer"></span><button class="btn primary" id="ins">Install</button></div>`;
    $("#ins").onclick=async e=>{busy(e.currentTarget,1);try{toast(await call("install_self"));$("#inst").innerHTML="";cache.quick=null;overview(m)}finally{busy(e.currentTarget,0)}}}).catch(()=>{});
  call("status").then(s=>{
    fill("c1",s.installed?(s.running?'<span class="pill live">Running</span>':'<span class="pill off">Not running</span>'):'<span class="pill fail">Not installed</span>',
      s.installed?(s.open.length?`Open: <b>${s.open.map(esc).join(", ")}</b> (close it to edit)`:`Version ${esc(s.version||"?")}, no project open`):"Install CapCut desktop first");
    fill("c4",s.projects,"in CapCut's projects folder");
    fill("c5",s.styles,s.styles?"learned editing styles":"none learned yet");
    $("#ovo").onclick=()=>call("open_path",s.voiceoverFolder)}).catch(()=>fill("c1","?","Could not read"));
  call("tools").then(t=>fill("c6",t.length,"for AI apps, read live from the server")).catch(()=>fill("c6","?",""));
  call("apps").then(list=>{const found=list.filter(a=>a.found),added=found.filter(a=>a.added),con=added.filter(a=>a.connected),
      restart=added.filter(a=>a.running&&!a.connected),old=found.filter(a=>a.legacy);
    const oldOn=found.filter(a=>a.legacy&&a.connected);
    fill("c2",`${con.length+oldOn.length} connected`,(added.length?`Added to ${added.map(a=>esc(SHORT(a.label))).join(", ")}.`:"Not added to any app yet.")
      +(restart.length?` <b>Restart ${restart.map(a=>esc(SHORT(a.label))).join(", ")}</b> to connect.`:"")
      +(old.length?` Old setup in ${old.map(a=>esc(SHORT(a.label))).join(", ")}: click Add to update it.`:""))}).catch(()=>fill("c2","?",""));
  (cache.quick?Promise.resolve(cache.quick):call("doctor",true)).then(doc=>{cache.quick=doc;const st=PILL[doc.overall];
    const n=doc.checks.filter(c=>c.status!=="ok").length;
    fill("c3",`<span class="pill ${st[0]}">${st[1]}</span>`,n?`${n} item(s) to look at, see Setup check`:"Everything needed is in place")}).catch(()=>fill("c3","?",""));
}

// ------------------------------------------------------------------ projects
async function projects(m){
  m.innerHTML=`<div class="row"><div><h1>Projects</h1><p class="sub">Your CapCut projects. AI apps can edit a project while it is closed in CapCut (on CapCut's home page). Every edit makes an undo point first.</p></div>
  <span class="spacer"></span><button class="btn" id="rf">Refresh</button></div><div id="t">${loading("Reading projects...")}</div>`;
  $("#rf").onclick=()=>projects(m);
  const r=await call("projects");
  if(!r.projects.length){$("#t").innerHTML=`<div class="card empty">No CapCut projects found in ${esc(r.folder)}.<br>Create one in CapCut, or ask your AI app to create one.</div>`;return}
  $("#t").innerHTML=`<table><tr><th></th><th>Project</th><th class="nw">Length</th><th class="nw">Changed</th><th>Status</th><th class="nw">Undo points</th><th></th></tr>${r.projects.map((p,i)=>`
   <tr><td style="width:84px"><div class="thumb" id="th${i}"></div></td><td><b>${esc(p.name)}</b></td><td class="nw num">${secs(p.duration)}</td><td class="nw small muted num">${esc(p.modified)}</td>
   <td>${p.open?'<span class="pill warn">Open in CapCut</span>':'<span class="pill off">Closed</span>'}</td><td class="num">${p.undo||'<span class="muted">-</span>'}</td>
   <td style="text-align:right" class="nw"><button class="btn sm" data-f="${esc(p.folder)}">Folder</button> <button class="btn sm primary" data-d="${esc(p.name)}">Details</button></td></tr>`).join("")}</table>
   <p class="small muted" style="margin-top:10px">Folder: <span class="mono">${esc(r.folder)}</span></p>`;
  r.projects.forEach((p,i)=>{if(p.cover&&i<40)call("image",p.cover).then(u=>{if(u&&$("#th"+i))$("#th"+i).style.backgroundImage=`url(${u})`}).catch(()=>{})});
  m.querySelectorAll("[data-f]").forEach(b=>b.onclick=()=>call("open_path",b.dataset.f));
  m.querySelectorAll("[data-d]").forEach(b=>b.onclick=()=>projectSheet(b.dataset.d,m));
}
async function projectSheet(name,m){
  const body=sheet(name,loading("Reading the project..."));
  const d=await call("project_detail",name);
  const tr=d.tracks.map(t=>`<span class="chip">${esc(t.track)} ${esc(t.type)} · ${t.clips}</span>`).join("")||'<span class="muted">empty</span>';
  body.innerHTML=`<div class="kv" style="margin:8px 0 4px"><div class="k">Status</div><div>${d.open?'<span class="pill warn">Open in CapCut</span> <span class="small muted">Go back to CapCut\'s home page to let AI apps edit it.</span>':'<span class="pill off">Closed</span>'}</div>
    <div class="k">Length</div><div>${secs(d.duration)}${d.size?` · ${esc(d.size)}`:""}${d.fps?` · ${esc(d.fps)} fps`:""}</div><div class="k">Tracks</div><div>${tr}</div></div>
   <h2>Exports</h2>${d.exports.length?`<table>${d.exports.map(x=>`<tr><td class="mono">${esc(x.file)}</td><td class="nw small muted">${x.size_mb} MB · ${esc(x.exported)}</td><td style="text-align:right"><button class="btn sm" data-x="${esc(x.file)}">Open</button></td></tr>`).join("")}</table>`
     :'<div class="card empty small">No export yet. Export from CapCut (top right) when you are happy with it.</div>'}
   <h2>Undo points</h2><p class="small muted" style="margin:-4px 0 10px">Restoring brings the whole project back to how it was before that edit. The current state becomes an undo point too, so this can be undone.</p>
   ${d.undo.length?`<table><tr><th class="nw">When</th><th>Before</th><th></th></tr>${d.undo.map(u=>`<tr><td class="nw num">${esc(u.when)}</td><td>${esc(u.what)}</td>
     <td style="text-align:right"><button class="btn sm" data-u="${esc(u.id)}" ${d.open?"disabled":""}>Restore</button></td></tr>`).join("")}</table>`
     :'<div class="card empty small">No undo points: this project has not been edited through CapCut-Bridge.</div>'}`;
  body.querySelectorAll("[data-x]").forEach(b=>b.onclick=()=>call("open_path",b.dataset.x));
  body.querySelectorAll("[data-u]").forEach(b=>b.onclick=async()=>{const when=b.closest("tr").cells[0].textContent;
    if(!await confirmBox(`Restore <b>${esc(name)}</b> to how it was at <b>${esc(when)}</b>?<br><span class="muted small">The current state is saved as an undo point first.</span>`,"Restore"))return;
    busy(b,1);try{toast(await call("undo",name,b.dataset.u));projectSheet(name,m);projects(m)}finally{busy(b,0)}});
}

// ------------------------------------------------------------------ styles
async function styles(m){
  m.innerHTML=`<h1>Styles</h1><p class="sub">Editing styles learned from your earlier edits: pacing, camera moves, captions and more. Ask your AI app: <i>"learn my style from the projects X and Y"</i>, then <i>"edit this one in that style"</i>.</p><div id="t">${loading("Reading styles...")}</div>`;
  const list=await call("styles");
  if(!list.length){$("#t").innerHTML=`<div class="card empty">No styles learned yet.<br>Ask your AI app to learn one from a CapCut project you like, or from a finished video.</div>`;return}
  $("#t").innerHTML=`<table><tr><th>Style</th><th class="nw">Learned</th><th class="nw">From</th><th class="nw">Typical shot</th><th>Captions</th><th></th></tr>${list.map(s=>`
   <tr><td><b>${esc(s.name)}</b></td><td class="nw small muted num">${esc(s.learned)}</td><td class="nw">${s.sources} reference${s.sources===1?"":"s"}</td>
   <td class="num">${s.median_shot_s!=null?secs(s.median_shot_s):"-"}</td><td>${s.has_captions?'<span class="pill ok">Yes</span>':'<span class="pill off">No</span>'}</td>
   <td style="text-align:right" class="nw"><button class="btn sm danger" data-r="${esc(s.name)}">Remove</button> <button class="btn sm primary" data-s="${esc(s.name)}">Details</button></td></tr>`).join("")}</table>`;
  m.querySelectorAll("[data-s]").forEach(b=>b.onclick=()=>styleSheet(b.dataset.s));
  m.querySelectorAll("[data-r]").forEach(b=>b.onclick=async()=>{if(!await confirmBox(`Remove the style <b>${esc(b.dataset.r)}</b>? Projects edited with it are not changed.`,"Remove"))return;
    busy(b,1);try{toast(await call("style_remove",b.dataset.r));styles(m)}finally{busy(b,0)}});
}
const sw=c=>c?`<span class="swatch" style="background:${esc(c)}"></span>${esc(c)}`:"-";
function lookRows(c){if(!c)return"";return `<div class="k">Font</div><div>${esc((c.font||"default").replace(/_/g," "))} · size ${esc(c.size??"-")}${c.uppercase?" · UPPERCASE":""}</div>
  <div class="k">Colour</div><div>${sw(c.color)}${(c.accent_colors||[]).length?` &nbsp;highlight ${c.accent_colors.map(sw).join(" ")}`:""}</div>
  <div class="k">Look</div><div>${[c.outline&&"outline",c.box&&"box",c.shadow&&"shadow"].filter(Boolean).join(", ")||"plain"}${c.animation?` · animates in with ${esc(c.animation)}`:""}</div>
  ${c.words_per_caption?`<div class="k">Words at a time</div><div>${c.words_per_caption}${c.typical_duration_s?` · on screen ${secs(c.typical_duration_s)}`:""}</div>`:""}`}
async function styleSheet(name){
  const body=sheet(name,loading("Reading the style..."));const s=await call("style_show",name);
  const p=s.pacing||{},mo=s.motion,sp=s.speed,tr=s.transitions;
  body.innerHTML=`<p class="small muted" style="margin:2px 0 14px">Learned ${esc(s.learned)} from ${(s.sources||[]).map(x=>`<b>${esc(x.name)}</b> (${x.kind==="project"?"CapCut project":"video"})`).join(", ")}. A style describes the references; nothing is applied by itself.</p>
   <h2>Pacing</h2><div class="kv"><div class="k">Typical shot</div><div>${p.median_shot_s!=null?secs(p.median_shot_s):"-"}${p.short_shot_s!=null?` <span class="muted small">(most between ${secs(p.short_shot_s)} and ${secs(p.long_shot_s)})</span>`:""}</div>
     <div class="k">Cuts per minute</div><div>${esc(p.cuts_per_minute??"-")}</div><div class="k">Format</div><div>${esc((s.format||{}).ratio||"-")} · typical length ${secs((s.format||{}).typical_length_s)}</div>
     ${p.note?`<div class="k"></div><div class="small muted">${esc(p.note)}</div>`:""}</div>
   ${mo?`<h2>Camera moves and speed</h2><div class="kv"><div class="k">Clips with a move</div><div>${Math.round(mo.share_clips_with_moves*100)}%${mo.typical_zoom?` · zoom to ${mo.typical_zoom}× (up to ${mo.strongest_zoom}×)`:""}${mo.typical_move_s?` over ${secs(mo.typical_move_s)}`:""}</div>
     ${sp?`<div class="k">Sped up</div><div>${Math.round(sp.share_sped_up*100)}% of clips${sp.typical_fast_speed?`, to ${sp.typical_fast_speed}×`:""}</div>`:""}
     ${tr?`<div class="k">Transitions</div><div>${tr.used.length?tr.used.map(t=>`${esc(t.name)} (${secs(t.duration_s)}, ${t.times}×)`).join(", ")+` · on ${Math.round(tr.share_of_cuts*100)}% of cuts`:"straight cuts only"}</div>`:""}</div>`:""}
   ${s.captions?`<h2>Captions</h2><div class="kv">${lookRows(s.captions)}</div>`:""}
   ${s.titles?`<h2>Titles</h2><div class="kv">${lookRows(s.titles)}</div>`:""}
   ${s.audio&&s.audio.loudness_lufs!=null?`<h2>Sound</h2><div class="kv"><div class="k">Loudness</div><div>${s.audio.loudness_lufs} LUFS</div></div>`:""}
   ${(s.notes||[]).length?`<h2>Notes</h2><ul>${s.notes.map(n=>`<li>${esc(n)}</li>`).join("")}</ul>`:""}
   <div id="sheets"></div>`;
  for(const p of (s.contact_sheets||[])){const u=await call("image",p).catch(()=>"");if(u)$("#sheets").innerHTML+=`<h2>Frames from the video</h2><img class="sheet" src="${u}" alt="Frames from the reference video">`}
}

// ------------------------------------------------------------------ tools
async function tools(m){
  m.innerHTML=`<h1>Tools</h1><p class="sub">What AI apps can do with CapCut-Bridge. This list is read from the server itself, so new tools show up here as soon as they are added. Click a tool to read its full description.</p><div id="t">${loading("Reading the tools...")}</div>`;
  const list=await call("tools");
  $("#t").innerHTML=`<div class="tools">${list.map((t,i)=>`<div class="card" data-i="${i}" tabindex="0" role="button"><div class="name">${esc(t.name)}</div>
    <div class="small" style="margin:4px 0 8px">${esc(t.summary)}</div>${t.actions.map(a=>`<span class="chip">${esc(a)}</span>`).join("")}</div>`).join("")}</div>`;
  m.querySelectorAll("[data-i]").forEach(c=>{const open=()=>{const t=list[+c.dataset.i];sheet(t.name,`<p>${esc(t.summary)}</p><pre class="doc">${esc(t.description)}</pre>`)};
    c.onclick=open;c.onkeydown=e=>{if(e.key==="Enter")open()}});
}

// ------------------------------------------------------------------ guides
function md(text){   // the guides' small Markdown subset: headings, bullets, bold, code
  const inl=s=>esc(s).replace(/\*\*(.+?)\*\*/g,"<b>$1</b>").replace(/`([^`]+)`/g,"<code>$1</code>");
  let out="",inList=false;
  const lines=[];   // a wrapped bullet continues on indented lines: join them back first
  for(const raw of text.split("\n")){const l=raw.trimEnd();
    if(lines.length&&/^\s{2,}\S/.test(l)&&!/^\s*[-*]\s/.test(l)&&/^\s*[-*]\s/.test(lines[lines.length-1]))lines[lines.length-1]+=" "+l.trim();
    else lines.push(l)}
  for(const l of lines){
    const h=l.match(/^(#{1,3})\s+(.*)/),li=l.match(/^\s*[-*]\s+(.*)/);
    if(!li&&inList){out+="</ul>";inList=false}
    if(h)out+=`<h${h[1].length}>${inl(h[2])}</h${h[1].length}>`;
    else if(li){if(!inList){out+="<ul>";inList=true}out+=`<li>${inl(li[1])}</li>`}
    else if(l.trim())out+=`<p>${inl(l)}</p>`}
  return out+(inList?"</ul>":"")}
async function guides(m){
  m.innerHTML=`<h1>Editing guides</h1><p class="sub">Editing tips AI apps can read through the <span class="chip">guide</span> tool when they want them. They are references, not rules: each AI app decides whether to use them.</p>
   <div class="reader"><div class="card topics" id="tp" style="padding:8px">${loading("...")}</div><div class="card md" id="gd" style="min-height:300px"></div></div>`;
  const list=await call("guides");
  $("#tp").innerHTML=list.map(g=>`<button data-g="${esc(g.topic)}" title="${esc(g.about)}">${esc(g.topic.replace(/-/g," "))}</button>`).join("");
  const show=async t=>{m.querySelectorAll("[data-g]").forEach(b=>b.classList.toggle("on",b.dataset.g===t));cache.guide=t;
    $("#gd").innerHTML=loading("Reading...");const g=await call("guide",t);$("#gd").innerHTML=md(g.text||g.content||"")+(g.note?`<p class="small muted" style="margin-top:18px">${esc(g.note)}</p>`:"")};
  m.querySelectorAll("[data-g]").forEach(b=>b.onclick=()=>show(b.dataset.g));
  show(cache.guide||list[0].topic);
}

// ------------------------------------------------------------------ AI apps
const SHORT=l=>l.split(" (")[0];
function connPill(a,lv){
  const run=lv?lv.running.includes(a.key):a.running, con=lv?lv.connected.includes(a.key):a.connected;
  if(!a.added) return a.legacy?`<span class="pill warn">Old setup</span><div class="small muted">${con?"connected, ":""}runs from source as "capcut": Update replaces it</div>`:'<span class="pill off">Not added</span>';
  if(con) return '<span class="pill ok">Connected</span>';
  if(run) return `<span class="pill warn">Restart ${esc(SHORT(a.label))}</span>`;
  return `<span class="pill ok">Added</span><div class="small muted">connects when ${esc(SHORT(a.label))} starts</div>`;
}
async function apps(m){
  m.innerHTML=`<h1>AI apps</h1><p class="sub">Add CapCut-Bridge to an app, then restart that app (apps read their MCP settings only when they start). Each app's settings file is backed up before it changes. The status updates by itself.</p><div id="t">${loading("Looking for apps...")}</div>`;
  const list=await call("apps");
  $("#t").innerHTML=`<table><tr><th>App</th><th>On this PC</th><th class="nw">CapCut-Bridge</th><th>Tools</th><th></th></tr>${list.map(a=>`
   <tr><td><b>${esc(a.label)}</b>${a.config?`<div class="small muted mono">${esc(a.config)}</div>`:""}</td>
   <td>${a.found?'<span class="pill ok">Found</span>':'<span class="pill off">Not found</span>'}</td>
   <td id="st-${a.key}">${connPill(a)}</td><td class="small nw">${esc(a.tools)}</td>
   <td style="text-align:right">${a.added?`<button class="btn danger" data-rm="${a.key}">Remove</button>`:
     `<button class="btn primary" data-add="${a.key}" ${a.found?"":"disabled"}>${a.legacy?"Update":"Add"}</button>`}</td></tr>`).join("")}</table>
   <div class="card" style="margin-top:14px"><div class="row"><div><b>Another AI app?</b><div class="small muted">Copy the MCP settings and paste them into that app's MCP configuration.</div></div>
   <span class="spacer"></span><button class="btn" id="cpj">Copy MCP JSON</button></div></div>`;
  $("#cpj").onclick=async e=>{busy(e.currentTarget,1);try{await call("mcp_json");toast("Copied. Paste it into the app's MCP settings, then restart the app.")}finally{busy(e.currentTarget,0)}};
  m.querySelectorAll("[data-add]").forEach(b=>b.onclick=async()=>{busy(b,1);try{await call("add_app",b.dataset.add);cache.quick=null;toast("Added. Restart the app to see CapCut-Bridge.");apps(m)}finally{busy(b,0)}});
  m.querySelectorAll("[data-rm]").forEach(b=>b.onclick=async()=>{if(!await confirmBox("Remove CapCut-Bridge from this app? Its settings file is backed up first.","Remove"))return;
    busy(b,1);try{await call("remove_app",b.dataset.rm);cache.quick=null;toast("Removed.");apps(m)}finally{busy(b,0)}});
  livePoll=setInterval(async()=>{if(page!=="apps"){clearInterval(livePoll);return}
    try{const lv=await call("live");for(const a of list){const c=$("#st-"+a.key);if(c)c.innerHTML=connPill(a,lv)}}catch(e){}},4000);
}

// ------------------------------------------------------------------ setup
async function setup(m){
  m.innerHTML=`<div class="row"><div><h1>Setup check</h1><p class="sub">Everything CapCut-Bridge needs on this PC, and how to fix what is missing. Voice tools are optional: they add captions from speech and voiceovers.</p></div>
  <span class="spacer"></span><button class="btn primary" id="re">Check again</button></div><div id="t">${loading("Checking this PC (a few seconds)...")}</div>`;
  const run=async()=>{$("#t").innerHTML=loading("Checking this PC (a few seconds)...");const d=await call("doctor",false);cache.quick=null;
    const groups=[...new Set(d.checks.map(c=>c.group))];
    $("#t").innerHTML=groups.map(g=>`<h2>${esc(g)}</h2><table><tr><th style="width:110px">Status</th><th style="width:230px">Check</th><th>Result</th></tr>${d.checks.filter(c=>c.group===g).map(c=>`
     <tr><td><span class="pill ${PILL[c.status][0]}">${PILL[c.status][1]}</span></td><td><b>${esc(c.check)}</b></td>
     <td><span class="${c.detail.includes("\\")?"mono":""}">${esc(c.detail)}</span>${c.fix?`<div class="fix">Fix: ${esc(c.fix)}</div>`:""}</td></tr>`).join("")}</table>`).join("")};
  $("#re").onclick=async e=>{busy(e.currentTarget,1);try{await run()}finally{busy(e.currentTarget,0)}};
  await run();
}

window.addEventListener("pywebviewready", async()=>{api=window.pywebview.api;const i=await call("info");$("#ver").textContent="Version "+i.version;document.querySelector('nav button[data-p="__START__"]').click()});
</script></body></html>
"""
