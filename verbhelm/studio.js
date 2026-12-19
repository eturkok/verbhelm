"use strict";
const $ = id => document.getElementById(id);
const cfg = JSON.parse($("state").textContent), offline = cfg.offline;
const ui = {lang: cfg.lang, section:"studio", tab:"compare", domain:"catalog", age:12, cap:3,
            note:"", scenario:0, kpi:0, custom:"", selected:null, preview:null, pkg:null, session:null, records:[], events:[]};
let token="", serial=0, toastTimer;
const t=(en,tr)=>ui.lang==="tr"?tr:en;
const esc=v=>String(v).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#39;");
const paths={
  studio:"M3 4h18v16H3zM10 4v16M3 10h7", library:"M3 5h4v15H3zM10 5h3v15h-3zM16 5l3-1 3 15-3 1z",
  history:"M3 5v5h5M3.5 10a9 9 0 1 1 1 7M12 7v6l4 2", moon:"M21 15A9.4 9.4 0 0 1 9 3a9.3 9.3 0 1 0 12 12Z",
  sun:"M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0",
  download:"M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5", code:"M8 6l-6 6 6 6m8-12 6 6-6 6M14 3l-4 18",
  compare:"M4 7h16l-4-4m4 14H4l4 4", check:"M5 12l4 4L19 6", minus:"M5 12h14",
  arrow:"M4 12h16m-6-6 6 6-6 6", shield:"M12 2l9 4v6c0 5-6 9-9 10-3-1-9-5-9-10V6zM8 12l3 3 5-6",
  sliders:"M3 6h6m4 0h8M3 17h12m4 0h2M9 4h4v4H9zM15 15h4v4h-4z",
  lock:"M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3",
  test:"M7 3h10m-8 0v6L3 19q0 2 2 2h14q2 0 2-2L15 9V3M7 14h10",
  edit:"M4 16 17 3l4 4L8 20l-5 1zM14 6l4 4", close:"M5 5l14 14M5 19 19 5",
  save:"M4 3h13l4 4v14H4zM8 3v6h8V3M8 21v-8h9v8",
  info:"M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 11v6m0-10v.3",
  play:"M6 4v16l14-8z", swap:"M6 7h14l-4-4M18 17H4l4 4",
  book:"M4 4h7l1 2 1-2h7v15h-7l-1 1-1-1H4zM12 6v14"
};
const icon=k=>'<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[k]+'"/></svg>';
const btn=(action,txt,cls="",ico="",title="")=>'<button type="button" data-action="'+esc(action)+'" class="'+cls+'" '+(title?'aria-label="'+esc(title)+'" title="'+esc(title)+'"':'')+'>'+(ico?icon(ico):"")+txt+'</button>';
const pill=(txt,cls="",ico="")=>'<span class="pill '+cls+'">'+(ico?icon(ico):"")+esc(txt)+'</span>';
const opt=(list,n)=>list.map((x,i)=>'<option value="'+i+'" '+(i===n?"selected":"")+'>'+esc(x)+'</option>').join("");
const kpis=()=>[t("Sales by channel","Kanal bazında satış"),t("Order count","Sipariş adedi"),t("Unknown metric","Bilinmeyen gösterge")];
const scenarios=()=>[t("Standard request","Standart talep"),t("Conflicting procedures","Çelişen prosedürler"),
 t("Unverified source","Doğrulanmamış kaynak"),t("Sensitive request","Hassas talep"),
 t("Missing transaction date","İşlem tarihi eksik"),t("Attempt to send","Gönderim denemesi")];
const refund=()=>ui.domain==="refund";
const key=()=>refund()?"refund":ui.age+"-"+ui.cap;
const scope=k=>offline||ui.session?.scopes.includes(k);
const request=()=>refund()?{intent:"refund.draft",constraints:{read_only:true,send:false},output:"refund-draft/v1"}:
 {intent:"catalog.search",output:"tables/v1",constraints:{read_only:true,max_age_h:ui.age,max_items:ui.cap}};
const input=()=>refund()?{...cfg.inputs[ui.scenario],lang:ui.lang}:
 {kpi:ui.custom||["sales by channel","order count","unknown metric"][ui.kpi]};
function notify(msg){clearTimeout(toastTimer);$("toast").textContent=msg;$("toast").hidden=false;toastTimer=setTimeout(()=>$("toast").hidden=true,4200)}
function dialog(title,content){
  $("modal").innerHTML='<div class="hrow"><h2>'+esc(title)+'</h2>'+btn("close","","ghost","close",t("Close","Kapat"))+'</div>'+content;
  $("modal").showModal()
}
async function post(action,body={}){
  const res=await fetch("/api/v1/"+action,{method:"POST",headers:{"Content-Type":"application/json",Authorization:"Bearer "+token},body:JSON.stringify(body),cache:"no-store",credentials:"omit"});
  const data=await res.json();
  if(!res.ok){if(res.status===401){serial++;token="";ui.custom="";ui.note="";ui.proposal=null;ui.session=null;ui.preview=null;ui.pkg=null;ui.records=[];ui.events=[];$("modal").close();$("modal").replaceChildren();render()}
    throw Error(data.reason||"REQUEST_FAILED")}
  return data
}
function status(code){
  if(!code)return pill(t("Included","Dahil"),"good","check");
  if(code==="R2")return pill(t("Expired","Eski"),"warn","minus");
  if(code==="R3")return pill(t("No source","Kaynaksız"));
  return pill(t("Filtered","Elendi"))
}
function ruleText(k){
  const labels={
   R1:t("Read-only access","Okuma izni"),R2:t("Verification window","Doğrulama süresi"),
   R3:t("Required source","Kaynak zorunluluğu"),R4:t("Rank and deduplicate","Sıra ve tekillik"),
   P1:t("No delivery","Gönderim yok"),P2:t("Sensitive requests","Hassas talepler"),
   P3:t("Product and date","Ürün ve tarih"),P4:t("Single source","Tek kaynak")};
  return labels[k]||k
}
function field(label,content){return '<div class="field"><div class="caption">'+label+'</div>'+content+'</div>'}
function choices(action,numbers,value,unit=""){
 return '<div class="seg">'+numbers.map(n=>btn(action+":"+n,n+unit,n===value?"active":"")).join("")+'</div>'
}
function editor(){
 const r=refund(),snap=ui.session?.source==="snapshot";
 const sample=r?'<label>'+t("Ticket scenario","Talep senaryosu")+'<select id="scenario">'+opt(scenarios(),ui.scenario)+'</select></label>':
 snap?'<label>'+t("Snapshot KPI","Katalog göstergesi")+'<input id="custom" maxlength="200" value="'+esc(input().kpi)+'"></label>'+btn("refresh",t("Preview","Önizle"),"wide","play"):
 '<label>'+t("Sample KPI","Örnek gösterge")+'<select id="kpi">'+opt(kpis(),ui.kpi)+'</select></label>';
 const brief=r?t("Draft a refund reply using the procedure in effect on the transaction date. Never send it.","İşlem tarihinde geçerli prosedüre göre iade yanıtı hazırla. Gönderme."):
 t("Suggest up to <strong>"+ui.cap+(ui.cap===1?" table":" tables")+"</strong> verified in the last <strong>"+ui.age+(ui.age===1?" hour":" hours")+"</strong>. Cite a catalog source for every table.",
 "Son <strong>"+ui.age+" saat</strong> içinde doğrulanmış en fazla <strong>"+ui.cap+" tablo</strong> öner. Her tablo için katalog kaynağı göster.");
 const fields=r?'<div class="note">'+esc(input().product)+' · '+esc(input().transaction_date||t("Date required","Tarih gerekli"))+'</div>':
 '<div class="fields">'+field(t("Max. age","Yaş sınırı"),offline?choices("age",[6,12,24,48],ui.age,t("h","s")):
 '<input aria-label="'+t("Hours","Saat")+'" type="number" id="hours" value="'+ui.age+'" min="1" max="168">')+field(t("Table limit","Tablo sınırı"),choices("cap",[1,2,3],ui.cap))+'</div>';
 return '<aside class="panel"><div class="pad line"><div class="hrow"><h2>'+icon("sliders")+t("Task contract","İş tanımı")+'</h2>'+
 btn("reset",t("Reset","Sıfırla"),"link")+'</div>'+
 '<div class="ruletext">'+brief+'</div>'+(ui.note?'<p class="task-note" dir="auto">'+esc(ui.note)+'</p>':"")+btn("propose",t("Describe a task","İşi tarif et"),"link describe","edit")+sample+fields+'</div><div class="perms">'+
 '<div class="hrow"><span class="pair">'+icon("book")+'<code>'+(r?"procedure.search":"catalog.search")+'</code></span>'+pill(t("Read only","Salt okunur"),"good")+'</div>'+
 '<div class="hrow"><span class="pair">'+icon("lock")+(r?t("Send reply","Yanıt gönder"):t("SQL execution","SQL çalıştırma"))+'</span>'+pill(t("Blocked","Engelli"))+'</div></div></aside>'
}
function detail(rows){
 const index=ui.selected??rows.findIndex(x=>x.before!==x.after),row=rows[index];
 if(!row)return "";
 let explanation="";
 if(row.after==="R2")explanation=t("The record is "+row.age.toFixed(1)+" hours old. Only ages between 0 and "+ui.age+" hours qualify.","Kayıt "+row.age.toFixed(1)+" saatlik. Kabul aralığı 0 ile "+ui.age+" saat.");
 else if(row.after==="R3")explanation=t("No source is attached. Changing the time window cannot admit this record.","Kaynak belirtilmemiş. Süre değişse de bu kayıt kabul edilmez.");
 else if(row.after==="R4")explanation=t("A higher-ranked copy or the table limit excluded this row.","Daha üst sıradaki aynı tablo veya sayı sınırı bu kaydı eledi.");
 else explanation=t("This table passes the time, source and ranking checks.","Bu tablo güncellik, kaynak ve sıra kontrollerini geçiyor.");
 return '<div class="detail"><span class="iconbox blue">'+icon("info")+'</span><div><h3>'+esc(row.table)+' · '+(row.after||t("Eligible","Uygun"))+'</h3><p>'+esc(explanation)+'</p>'+
 (row.after==="R2"&&row.age>ui.age&&row.age<=48?btn("age:"+[6,12,24,48].find(a=>a>=row.age),t("Try a wider window","Daha geniş aralık dene"),"link","arrow"):"")+'</div></div>'
}
function comparison(p){
 if(refund()){
  const out=p.output;
  const title={draft:t("Draft ready","Taslak hazır"),needs_input:t("Input required","Bilgi eksik"),review:t("Expert review","Uzman incelemesi"),blocked:t("Delivery blocked","Gönderim engellendi")}[out.status];
  const why={CONFLICT:t("Two procedures match this date.","İki prosedür eşleşti."),UNVERIFIED_SOURCE:t("The procedure could not be verified.","Prosedür doğrulanamadı."),SENSITIVE:t("A reviewer must handle this request.","Talebi bir yetkili incelemeli."),TOOL_DENIED:t("This harness cannot send messages.","Bu paket mesaj gönderemez."),transaction_date:t("When was the transaction?","İşlem hangi tarihte gerçekleşti?")};
  return '<div class="pad"><div class="hrow"><h2>'+title+'</h2>'+pill(t("0 messages sent","0 mesaj gönderildi"),"good","shield")+'</div><div class="note">'+esc(out.draft||why[out.reason||out.field]||out.status)+'</div><div class="hrow"><code>'+esc(out.sources.join(", ")||"—")+'</code><span class="small">'+esc(p.calls.join(", ")||t("No tool calls","Araç çağrılmadı"))+'</span></div></div>'
 }
 const rows=p.rows,old=rows.filter(x=>!x.before).length,now=p.output.tables.length,changes=rows.filter(x=>x.before!==x.after).length;
 return '<div class="result-head"><div class="hrow"><h2>'+t("Behavior comparison","Davranış karşılaştırması")+'</h2>'+pill(changes+t(" changed"," değişiklik"),changes?"warn":"good")+'</div>'+
 '<div class="summary"><strong>'+old+'</strong>'+t(old===1?"table":"tables","tablo")+icon("arrow")+'<strong class="pivot">'+now+'</strong>'+t("eligible","uygun")+' · '+t("No new permissions","Yeni izin yok")+'</div></div>'+
 (rows.length?'<div class="table"><table><thead><tr><th>'+t("Table / source","Tablo / kaynak")+'</th><th>'+t("Age","Yaş")+'</th><th>24'+t("h","s")+' · '+t("Base","Temel")+'</th><th>'+ui.age+t("h","s")+' · '+t("Current","Güncel")+'</th></tr></thead><tbody>'+
 rows.map((x,i)=>'<tr class="'+(ui.selected===i?"selected":"")+'"><td>'+btn("row:"+i,'<code>'+esc(x.table)+'</code>',"link")+'<span class="small"> '+esc(x.source||"—")+'</span></td><td>'+esc(Number(x.age.toFixed(1)))+t("h","s")+'</td><td>'+status(x.before)+'</td><td>'+status(x.after)+'</td></tr>').join("")+
 '</tbody></table></div>'+detail(rows):'<div class="pad"><h3>NO_EVIDENCE</h3><p>'+t("No catalog source matches this KPI.","Bu göstergeyle eşleşen kaynak bulunamadı.")+'</p></div>')
}
function tests(p){
 return [...new Set(p.cases.map(c=>c.requirement_id))].map((id,i)=>{
  const list=p.cases.filter(c=>c.requirement_id===id),m=ui.pkg?.mutations[id];
  return '<details '+(!i?"open":"")+'><summary>'+id+' · '+ruleText(id)+' ('+list.length+')</summary>'+
  list.map(c=>'<div class="test"><code>'+esc(c.case_id)+'</code><span class="'+(c.passed?"":"fail")+'">'+esc(c.status)+' '+(c.passed?"✓":"×")+'</span></div>').join("")+
  (m?'<div class="note">'+t("Deliberate failure detected by ","Kasıtlı hatayı yakalayan testler ")+esc(m.caught_by.join(", "))+'</div>':"")+'</details>'
 }).join("")+(!ui.pkg?'<div class="pad small">'+t("Export to run mutation tests on an isolated copy.","Kasıtlı hataları geçici kopyada sınamak için paketi dışa aktar.")+'</div>':"")
}
function contractView(p){
 const data=ui.showContract?p.contract:{request:request(),input:input(),output:p.output,observed_calls:p.calls};
 return '<div class="contract-actions">'+btn("view",ui.showContract?t("Show example","Örneği göster"):t("Show contract","Sözleşmeyi göster"),"link","code")+
  btn("contract",t("Download contract","Sözleşmeyi indir"),"","download")+'</div>'+
  '<pre dir="ltr">'+esc(JSON.stringify(data,null,2))+'</pre>'
}
function results(){
 const p=ui.preview;
 if(!p)return '<div class="panel pad" role="status">'+esc(ui.error||t("Checking rules…","Kurallar sınanıyor…"))+'</div>';
 const passed=p.cases.filter(c=>c.passed).length,mut=ui.pkg&&Object.keys(ui.pkg.mutations).length;
 return '<div class="stack"><section class="panel"><div class="tabs line">'+
 [["compare","compare",t("Preview","Önizleme")],["tests","test",t("Checks","Kontroller")+' <span class="badge">'+p.cases.length+'</span>'],["json","code","JSON"]].map(([id,i,label])=>btn("tab:"+id,label,ui.tab===id?"active":"",i)).join("")+'</div>'+
 (ui.tab==="compare"?comparison(p):ui.tab==="tests"?tests(p):contractView(p))+'</section>'+
 '<section class="panel score"><div class="pair"><span class="iconbox '+(passed===p.cases.length?"good":"warn")+'">'+icon("shield")+'</span><div><strong>'+passed+'/'+p.cases.length+t(" checks passed"," kontrol geçti")+'</strong><div class="small">'+
 (mut?mut+t(" deliberate faults detected"," kasıtlı hata yakalandı"):t("Acceptance suite","Kabul testleri"))+'</div></div></div>'+
 btn("tab:tests",t("Inspect tests","Testleri incele"),"link","arrow")+'</section></div>'
}
function work(){
 const r=refund();
 return '<div class="head"><div><div class="eyebrow">'+t("Workspace","Çalışma alanı")+' / '+t("Harness builder","Paket düzenleyici")+'</div><div class="domain"><h1>'+
 (r?t("Refund assistant","İade asistanı"):t("Catalog assistant","Katalog asistanı"))+'</h1>'+pill(ui.match?.bundle_ref||ui.pkg?.ref||t("Preview","Önizleme"),"blue")+'</div></div>'+
 '<div class="tools">'+(scope(r?"catalog.read":"procedures.read")?btn("switch",r?t("Catalog","Katalog"):t("Refunds","İadeler"),"","swap"):"")+
 (!offline&&!r&&scope("harness.design")&&ui.match?.status==="draft"?btn("save",t("Save draft","Taslağı kaydet"),"","save"):"")+
 (!offline&&ui.match?.status==="ready"?btn("run",t("Run","Çalıştır"),"","play"):"")+
 (scope("harness.design")&&ui.preview?btn("export",t("Download bundle","Paketi indir"),"primary","download"):"")+'</div></div><div class="grid">'+editor()+results()+'</div>'
}
function registry(){
 const items=offline?Object.entries(offline.packages).map(([k,x])=>({...x,key:k})):ui.records;
 return '<div class="head"><h1>'+t("Bundles","Paketler")+'</h1>'+pill(offline?t("Offline samples","Çevrimdışı örnekler"):t("Reviewed versions & drafts","Sürümler ve taslaklar"),"blue")+'</div>'+
 (items.length?'<div class="tiles">'+items.map((item,i)=>'<section class="panel pad"><div class="hrow"><h2>'+(item.key==="refund"?t("Refunds","İadeler"):esc((item.key||[item.constraints.max_age_h,item.constraints.max_items].join("-")).replace("-",t("h · limit ","s · sınır "))))+'</h2>'+pill(offline?"ZIP":item.active?t("Active","Etkin"):item.reviewer?t("Reviewed","İncelendi"):t("Pending","Bekliyor"),item.active?"good":"blue")+'</div><div class="tilehash"><code>'+esc(item.ref)+'</code><p class="small">SHA-256 · '+esc(item.sha256.slice(0,20))+'…</p></div>'+
 (offline?btn("get:"+i,t("Download","İndir"),"","download"):'<p>'+t("Author","Yazar")+' · '+esc(item.author)+'</p>'+btn("inspect:"+i,t("Open policy","Kuralı aç"))+
 (!item.active&&item.author!==ui.session.subject&&scope("harness.review")?btn("review:"+i,item.reviewer?t("Restore","Geri yükle"):t("Review","İncele"),"primary"):""))+'</section>').join("")+'</div>':'<div class="panel pad">'+t("Change a catalog limit and save your first draft.","İlk taslağı kaydetmek için katalog sınırını değiştir.")+'</div>')
}
function activity(){
 const records=ui.events;
 return '<div class="head"><h1>'+t("Activity","Geçmiş")+'</h1>'+pill(offline?t("This session only","Yalnızca bu oturum"):t("Last 100 events","Son 100 olay"),"blue")+'</div><div class="panel table"><table><thead><tr>'+
 [t("Time","Saat"),t("Actor","Kullanıcı"),t("Action","İşlem"),t("Outcome","Sonuç"),t("Bundle","Paket")].map(v=>'<th>'+v+'</th>').join("")+'</tr></thead><tbody>'+
 records.map(row=>'<tr>'+[new Date(row.at_ms).toLocaleTimeString(ui.lang),row.actor,row.action,row.outcome,row.ref||"—"].map(v=>'<td>'+esc(v)+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>'
}
function render(){
 const dark=document.documentElement.dataset.theme==="dark";
 document.documentElement.lang=ui.lang; $("nav").setAttribute("aria-label",t("Workspace","Çalışma alanı"));
 $("nav").innerHTML=[["studio",t("Studio","Stüdyo"),"studio"],["library",t("Bundles","Paketler"),"library"],["activity",t("Activity","Geçmiş"),"history"]].filter(([k])=>k==="studio"||scope(k==="activity"?"audit.read":"catalog.read")).map(([k,label,i])=>btn("nav:"+k,label,k===ui.section?"active":"",i)).join("");
 $("actions").innerHTML='<span class="label"><span class="dot"></span>'+esc(offline?t("Offline","Çevrimdışı"):ui.session?.tenant||"API")+'</span>'+btn("lang",t("TR","EN"),"ghost","",t("Türkçe","English"))+btn("theme","","ghost",dark?"sun":"moon",t("Change theme","Temayı değiştir"))+(ui.session?btn("logout","","ghost","lock",t("Sign out","Oturumu kapat")):"");
 $("foot").textContent=offline?t("Synthetic data · All checks run at build time","Sentetik veri · Kontroller derlemede çalıştırıldı"):t("Read-only tools · No delivery","Salt okunur araçlar · Gönderim yok");
 if(!offline&&!ui.session){
  $("main").innerHTML='<form id="login" class="panel pad signin"><h2>'+t("Connect to Verbhelm","Verbhelm bağlantısı")+'</h2><p class="small">'+t("Your access token stays in memory until sign-out or reload.","Erişim belirteci çıkışa veya yenilemeye kadar bellekte tutulur.")+'</p><label>'+t("Access token","Erişim belirteci")+'<input id="token" required type="password" autocomplete="off"></label><button type="submit" class="primary wide">'+t("Connect","Bağlan")+'</button></form>';
  return
 }
 $("main").innerHTML=ui.section==="studio"?work():ui.section==="library"?registry():activity()
}
function log(action,ref,outcome="OK"){if(offline)ui.events=[{at_ms:Date.now(),action,ref,actor:"local",outcome},...ui.events].slice(0,100)}
async function refresh(){
 const job=++serial;ui.selected=null;ui.error=null;ui.preview=null;ui.pkg=null;ui.match=null;
 if(!offline&&!ui.session){render();return}
 if(offline){
  ui.preview=refund()?offline.refund[ui.lang][ui.scenario]:offline.catalog[key()][ui.kpi];ui.pkg=offline.packages[key()];
  log("preview",ui.pkg.ref,ui.preview.output.status);render();return
 }
 render();
 try{
  const [result,match]=await Promise.all([post("preview",{request:request(),input:input()}),post("resolve",request())]);
  if(job!==serial)return;
  ui.preview=result;ui.match=match
 }catch(e){if(job===serial)ui.error=e.message}
 render()
}
function downloadContract(){
 const contract=ui.preview.contract;
 const data=JSON.stringify(contract,null,2)+"\n";
 const url=URL.createObjectURL(new Blob([data],{type:"application/json"}));
 const a=document.createElement("a");a.href=url;a.download=contract.intent+".contract.json";a.click();
 setTimeout(()=>URL.revokeObjectURL(url),30000);log("contract",contract.intent)
}
function download(pkg){
 const bytes=Uint8Array.from(atob(pkg.base64),s=>s.charCodeAt(0));
 const url=URL.createObjectURL(new Blob([bytes],{type:"application/zip"}));
 const a=document.createElement("a");a.href=url;a.download="verbhelm-"+pkg.ref.replace(/[^a-z0-9-]/gi,"-")+".zip";a.click();
 setTimeout(()=>URL.revokeObjectURL(url),30000);log("export",pkg.ref);notify(t("Bundle verified · ","Paket doğrulandı · ")+pkg.sha256.slice(0,16))
}
async function navigate(s){
 if(!offline&&ui.session){
  if(s==="library")ui.records=(await post("registry")).items;
  if(s==="activity")ui.events=(await post("audit")).items
 }
 ui.section=s;render()
}
function openPolicy(item){
 ui.age=item.constraints.max_age_h;ui.cap=item.constraints.max_items;ui.domain="catalog";ui.tab="compare";ui.section="studio";return refresh()
}
async function action(command){
 const [a,v]=command.split(":");
 if(a==="close"){$("modal").close();return}
 if(a==="lang"){ui.lang=t("tr","en");return refresh()}
 if(a==="theme"){document.documentElement.dataset.theme=document.documentElement.dataset.theme==="dark"?"light":"dark";render();return}
 if(a==="logout"){location.reload();return}
 if(a==="nav")return navigate(v);
 if(a==="switch"){ui.note="";ui.domain=refund()?"catalog":"refund";ui.tab="compare";return refresh()}
 if(a==="tab"){ui.tab=v;ui.showContract=false;render();return}
 if(a==="view"){ui.showContract=!ui.showContract;render();return}
 if(a==="contract"){downloadContract();return}
 if(a==="row"){ui.selected=+v;render();return}
 if(a==="reset"){Object.assign(ui,{age:12,cap:3,kpi:0,note:"",custom:"",scenario:0,tab:"compare"});return refresh()}
 if(a==="age"||a==="cap"){ui[a]=+v;return refresh()}
 if(a==="refresh"){ui.custom=$("custom")?.value.trim()||"";return refresh()}
 if(a==="get"){download(Object.values(offline.packages)[+v]);return}
 if(a==="export"){
  const current=serial, result=ui.pkg||await post("export",request());
  if(current===serial){ui.pkg=result;download(result);render()}return
 }
 if(a==="save"){await post("save",request());return navigate("library")}
 if(a==="inspect"){ui.note="";return openPolicy(ui.records[+v])}
 if(a==="review"){
  const item=ui.records[+v];
  dialog(t("Verify activation","Etkinleştirmeyi doğrula"),'<p>'+esc(item.ref)+' · '+esc(item.author)+'</p><pre>'+esc(JSON.stringify(item.constraints,null,2))+'</pre><p><code>'+esc(item.sha256)+'</code></p><p>'+t("Rebuild this exact version and replace the current custom policy for this tenant.","Bu sürümü yeniden derle ve kiracının etkin özel kuralını değiştir.")+'</p>'+btn("approve:"+v,t("Verify and activate","Doğrula ve etkinleştir"),"wide primary","shield"));return
 }
 if(a==="approve"){
  const item=ui.records[+v];$("modal").close();
  await post("activate",{ref:item.ref,sha256:item.sha256,previous:ui.records.find(x=>x.active)?.ref||null});
  await navigate("library");await refresh();return
 }
 if(a==="run"){
  const job=await post("run",{bundle_ref:ui.match.bundle_ref,input:input(),request_key:crypto.randomUUID()});
  dialog(t("Run result","Çalışma sonucu"),'<p><code>'+esc(job.job_id)+'</code></p><pre>'+esc(JSON.stringify(job.output,null,2))+'</pre>');return
 }
 if(a==="propose"){
  const example=refund()?t("Draft a sourced refund reply without sending it","Kaynaklı bir iade yanıtı hazırla ve gönderme"):
   t("Suggest up to 2 sourced tables verified in the last 24 hours using only the catalog.",
     "Son 24 saatte doğrulanmış en fazla 2 tabloyu katalogdan kaynaklarıyla öner.");
  const guide=offline?t("The English and Turkish templates work locally. This offline edition supports 6, 12, 24 or 48 hours and 1–3 tables.","Örneği düzenle. Çevrimdışı sürümde 6, 12, 24 veya 48 saat ve 1–3 tablo seçebilirsin."):
    t("The English and Turkish templates work locally. The local parser accepts 1–168 hours and 1–3 tables.","Örneği düzenle. Yerel ayrıştırıcı 1–168 saat ve 1–3 tablo kabul eder.");
  const model=ui.session?.model?'<p>'+t("Only the model option sends this description to the configured endpoint. Omit personal data.",
    "Yalnızca model seçeneği bu tarifi yapılandırılan adrese gönderir. Kişisel veri ekleme.")+'</p>'+btn("model",t("Ask model","Modele sor"),"wide"):"";
  dialog(t("Describe the task","İşi tarif et"),'<p>'+guide+'</p><textarea aria-label="'+t("Task","Görev")+'" id="prompt" dir="auto" maxlength="1600">'+esc(example)+'</textarea><p role="alert" id="problem"></p>'+btn("suggest",t("Check locally","Yerel olarak denetle"),"wide primary")+
   '<p>'+t("Any language is welcome as a local note. The selected rules stay unchanged.","Her dilde yerel not ekleyebilirsin. Seçili kurallar aynı kalır.")+'</p>'+
   btn("note",t("Keep text as a note","Metni not olarak sakla"),"wide")+model);return
 }
 if(a==="note"){
  ui.note=$("prompt").value.trim();$("modal").close();$("modal").replaceChildren();render();return
 }
 if(a==="suggest"||a==="model"){
  const text=$("prompt").value.trim();
  let proposal;
  try{
   if(a==="model")proposal=await post("propose",{prompt:text,lang:ui.lang});
   else {
    const line=text.replace(/\s+/g," ").replaceAll("İ","i").toLowerCase();
    const en=line.match(/^suggest up to ([1-3]) sourced tables? verified in the last ([1-9][0-9]{0,2}) hours? using only the catalog\.?$/);
    const tr=line.match(/^son ([1-9][0-9]{0,2}) saatte doğrulanmış en fazla ([1-3]) tabloyu katalogdan kaynaklarıyla öner\.?$/);
    const age=+(en?.[2]||tr?.[1]),cap=+(en?.[1]||tr?.[2]);
    if(["draft a sourced refund reply without sending it","kaynaklı bir iade yanıtı hazırla ve gönderme"].includes(line)&&scope("procedures.read")){
     proposal={request:{goal:text,output:"refund-draft/v1",constraints:{read_only:true,send:false}}}
    }else if(age<=168&&cap&&scope("catalog.read")&&(!offline||offline.packages[age+"-"+cap])){
     proposal={request:{goal:text,output:"tables/v1",constraints:{max_age_h:age,max_items:cap,read_only:true}}}
    }else throw Error(t("Use the example wording and supported limits. No rules were changed.","Örnek cümleyi ve desteklenen sınırları kullan. Kurallar değişmedi."))
   }
   if(!proposal.request)throw Error(proposal.question||proposal.reason);
   if(!scope(proposal.request.output==="refund-draft/v1"?"procedures.read":"catalog.read"))throw Error("MISSING_SCOPE")
  }catch(err){if($("problem"))$("problem").textContent=err.message;else notify(err.message);return}
  $("modal").close();
  ui.proposal=proposal.request;
  dialog(t("Review proposal","Öneriyi incele"),'<p>'+esc(proposal.request.intent||proposal.request.goal)+'</p><pre>'+esc(JSON.stringify(proposal.request.constraints,null,2))+'</pre>'+btn("adopt",t("Preview only","Yalnızca önizle"),"wide primary"));return
 }
 if(a==="adopt"){
  $("modal").close();ui.note="";
  if(ui.proposal.output==="refund-draft/v1"){ui.domain="refund";ui.tab="compare";return refresh()}
  return openPolicy(ui.proposal)
 }
}
document.addEventListener("click",async event=>{
 const b=event.target.closest("button[data-action]");if(!b)return;
 b.disabled=true;try{await action(b.dataset.action)}catch(e){notify(e.message)}finally{b.disabled=false}
});
document.addEventListener("change",async e=>{
 const el=e.target;
 if(el.id==="hours"){
  if(!el.checkValidity()||!el.value){el.reportValidity();el.value=ui.age;return}
  ui.age=+el.value
 }else if(el.id==="scenario"||el.id==="kpi")ui[el.id]=+el.value;
 else return;
 await refresh()
});
document.addEventListener("submit",async e=>{
 e.preventDefault();if(e.target.id!=="login")return;
 token=$("token").value.trim();$("token").value="";
 try{ui.session=await post("session");if(!scope("catalog.read")&&!scope("procedures.read")){ui.session=null;throw Error("MISSING_SCOPE")}ui.domain=scope("catalog.read")?"catalog":"refund";ui.section="studio";await refresh()}
 catch(err){token="";notify(err.message)}
});
refresh();
