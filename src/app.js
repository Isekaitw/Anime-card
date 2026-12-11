import { CHARACTERS, RARITY_ORDER } from "./data.js";
import { loadSave, resetSave, claimDaily, getOwnedCount } from "./storage.js";
import { draw } from "./gacha.js";
let state=loadSave();
const $=s=>document.querySelector(s);
const $$=s=>[...document.querySelectorAll(s)];
const fmt=n=>new Intl.NumberFormat("zh-TW").format(n);
const esc=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function character(id){return CHARACTERS.find(c=>c.id===id);}
function go(page){$$(".page").forEach(p=>p.classList.toggle("active",p.id==="page-"+page));$$("[data-page]").forEach(b=>b.classList.toggle("active",b.dataset.page===page));window.scrollTo({top:0,behavior:"smooth"});if(page==="collection")renderCollection();if(page==="archive")renderArchive();}
function toast(message){const el=$("#toast");el.textContent=message;el.classList.add("show");clearTimeout(toast.timer);toast.timer=setTimeout(()=>el.classList.remove("show"),2400);}
function card(c,owned=true,small=false){const item=state.collection[c.id];const locked=!item;return `<article class="character-card ${locked?"locked":""} ${small?"result-card":""}" data-character="${c.id}"><div class="card-art" style="--card-bg:${c.bg}"><span class="card-number">${c.id}</span><span class="card-rarity chip ${c.rarity.toLowerCase()}">${c.rarity}</span><span class="card-symbol">${locked?"✧":c.symbol}</span></div><div class="card-info"><h3>${locked?"？？？":esc(c.name)}</h3><p>${locked?"尚未相遇":esc(c.anime)}</p><div class="card-meta"><span>${locked?"待解鎖":esc(c.element)}</span><span class="owned-count">${item?"× "+item.count:""}</span></div></div></article>`;}
function renderStats(){
  const owned=getOwnedCount(state),progress=Math.round(owned/CHARACTERS.length*100);
  $("#wallet-count").textContent=fmt(state.stardust);$("#summon-balance").textContent=fmt(state.stardust);
  $("#stat-owned").textContent=owned;$("#stat-progress").textContent=progress+"%";$("#stat-total").textContent="共 "+CHARACTERS.length+" 位示範角色";$("#stat-draws").textContent=state.totalDraws;$("#stat-pity").textContent=state.pity+" / 100";
  $("#pity-label").textContent=state.pity+" / 100";$("#pity-bar").style.width=state.pity+"%";
  $("#collection-count").textContent="已收藏 "+owned+" 種角色";$("#collection-shards").textContent="碎片 "+state.shards;
}
function renderCollection(){
  const q=$("#collection-search").value.trim().toLowerCase(),rarity=$("#collection-rarity").value,sort=$("#collection-sort").value;
  let list=CHARACTERS.filter(c=>state.collection[c.id]&&(!q||(c.name+" "+c.roman+" "+c.anime).toLowerCase().includes(q))&&(rarity==="all"||c.rarity===rarity));
  if(sort==="rarity")list.sort((a,b)=>RARITY_ORDER[b.rarity]-RARITY_ORDER[a.rarity]);if(sort==="name")list.sort((a,b)=>a.name.localeCompare(b.name,"zh-Hant"));if(sort==="recent")list.sort((a,b)=>new Date(state.collection[b.id].lastObtainedAt)-new Date(state.collection[a.id].lastObtainedAt));
  $("#collection-grid").innerHTML=list.length?list.map(c=>card(c)).join(""):'<div class="empty-state">還沒有符合條件的收藏。去召喚大廳遇見新角色吧！</div>';
  renderStats();
}
function renderArchive(){
  const q=$("#archive-search").value.trim().toLowerCase(),rarity=$("#archive-rarity").value,owned=$("#archive-owned").value;
  const list=CHARACTERS.filter(c=>(!q||(c.name+" "+c.roman+" "+c.anime+" "+c.element).toLowerCase().includes(q))&&(rarity==="all"||c.rarity===rarity)&&(owned==="all"||(owned==="owned"?!!state.collection[c.id]:!state.collection[c.id])));
  $("#archive-grid").innerHTML=list.map(c=>card(c)).join("");$("#archive-count").textContent="顯示 "+list.length+" / "+CHARACTERS.length+" 位角色";renderStats();
}
function renderRecent(){
  const list=state.history.slice(0,5).map(h=>character(h.characterId)).filter(Boolean);
  $("#recent-draws").innerHTML=list.length?list.map(c=>card(c,true,true)).join(""):'<div class="empty-state">還沒有召喚紀錄，來遇見第一位角色吧。</div>';
}
function showResults(results){
  $("#result-title").textContent=results.length===10?"十次召喚結果":"召喚成功";
  $("#result-cards").innerHTML=results.map(r=>card(r.character,true,true)).join("");
  $("#result-dialog").showModal();renderAll();
}
function doDraw(count){const result=draw(state,count);if(!result.ok){toast(result.error);return;}state=result.state;showResults(result.results);const ur=result.results.some(r=>r.rarity==="UR");if(ur)toast("恭喜！遇見 UR 角色！");}
function openCharacter(id){
  const c=character(id);if(!c)return;const owned=state.collection[id];
  $("#character-detail").innerHTML=`<div class="detail-hero" style="background:${c.bg}">${owned?c.symbol:"✧"}</div><span class="eyebrow">${c.id} / CHARACTER PROFILE</span><h2>${owned?esc(c.name):"？？？"}</h2><div class="detail-tags"><span class="chip ${c.rarity.toLowerCase()}">${c.rarity}</span><span class="chip sr">${esc(c.element)}</span></div><p class="detail-copy">${owned?esc(c.bio):"尚未與這位角色相遇。完成召喚後即可解鎖詳細介紹。"}</p><p class="detail-copy">所屬作品：${owned?esc(c.anime):"？？？"}<br>收藏數量：${owned?owned.count:0}</p>`;
  $("#character-dialog").showModal();
}
function renderAll(){renderStats();renderRecent();if($("#page-collection").classList.contains("active"))renderCollection();if($("#page-archive").classList.contains("active"))renderArchive();}
$$("[data-page]").forEach(b=>b.addEventListener("click",()=>go(b.dataset.page)));
$("#draw-one").addEventListener("click",()=>doDraw(1));$("#draw-ten").addEventListener("click",()=>doDraw(10));
$("#show-rates").addEventListener("click",()=>$("#rates-dialog").showModal());
$$("[data-close]").forEach(b=>b.addEventListener("click",()=>b.closest("dialog").close()));
["collection-search","collection-rarity","collection-sort"].forEach(id=>$("#"+id).addEventListener("input",renderCollection));
["archive-search","archive-rarity","archive-owned"].forEach(id=>$("#"+id).addEventListener("input",renderArchive));
document.addEventListener("click",e=>{const target=e.target.closest("[data-character]");if(target)openCharacter(target.dataset.character);});
$("#reset-demo").addEventListener("click",()=>{if(!confirm("確定重設本機示範資料？收藏、點數及召喚紀錄都會清空。"))return;state=resetSave();renderAll();toast("示範資料已重設。");});
const daily=claimDaily(state);if(daily.ok){state=daily.state;toast("每日登入獎勵 +500 星塵！");}
renderAll();
