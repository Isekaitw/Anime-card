import { CHARACTERS, RARITY_ORDER } from "./data.js";
import { loadSave, resetSave } from "./storage.js";

let state = loadSave();
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const fmt = n => new Intl.NumberFormat("zh-TW").format(n);
const esc = s => String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const hasCharacters = Array.isArray(CHARACTERS) && CHARACTERS.length > 0;

function go(page) {
  $$(".page").forEach(p => p.classList.toggle("active", p.id === "page-" + page));
  $$("[data-page]").forEach(b => b.classList.toggle("active", b.dataset.page === page));
  window.scrollTo({top:0, behavior:"smooth"});
  if (page === "collection") renderCollection();
  if (page === "archive") renderArchive();
}
function toast(message) {
  const el = $("#toast");
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove("show"), 2400);
}
function character(id) { return CHARACTERS.find(c => c.id === id); }
function card(c) {
  const item = state.collection?.[c.id], locked = !item;
  return `<article class="character-card ${locked?"locked":""}" data-character="${esc(c.id)}"><div class="card-art" style="--card-bg:${c.bg}"><span class="card-number">${esc(c.id)}</span><span class="card-rarity chip ${c.rarity.toLowerCase()}">${esc(c.rarity)}</span><span class="card-symbol">${locked?"✧":esc(c.symbol)}</span></div><div class="card-info"><h3>${locked?"？？？":esc(c.name)}</h3><p>${locked?"尚未設定角色":esc(c.anime)}</p><div class="card-meta"><span>${locked?"待設定":esc(c.element)}</span><span class="owned-count">${item?"× "+item.count:""}</span></div></div></article>`;
}
function renderStats() {
  const owned = hasCharacters ? CHARACTERS.filter(c => state.collection?.[c.id]).length : 0;
  const progress = hasCharacters ? Math.round(owned / CHARACTERS.length * 100) : 0;
  $("#wallet-count").textContent = fmt(state.stardust || 0);
  $("#summon-balance").textContent = fmt(state.stardust || 0);
  $("#stat-owned").textContent = owned;
  $("#stat-progress").textContent = progress + "%";
  $("#stat-total").textContent = hasCharacters ? "共 " + CHARACTERS.length + " 位角色" : "尚未匯入角色資料";
  $("#stat-draws").textContent = state.totalDraws || 0;
  $("#stat-pity").textContent = (state.pity || 0) + " / 100";
  $("#pity-label").textContent = (state.pity || 0) + " / 100";
  $("#pity-bar").style.width = (state.pity || 0) + "%";
  $("#collection-count").textContent = "已收藏 " + owned + " 種角色";
  $("#collection-shards").textContent = "碎片 " + (state.shards || 0);
}
function renderCollection() {
  const q = $("#collection-search").value.trim().toLowerCase();
  const rarity = $("#collection-rarity").value;
  const sort = $("#collection-sort").value;
  let list = CHARACTERS.filter(c => state.collection?.[c.id] && (!q || (c.name+" "+c.roman+" "+c.anime).toLowerCase().includes(q)) && (rarity === "all" || c.rarity === rarity));
  if (sort === "rarity") list.sort((a,b) => RARITY_ORDER[b.rarity] - RARITY_ORDER[a.rarity]);
  if (sort === "name") list.sort((a,b) => a.name.localeCompare(b.name,"zh-Hant"));
  if (sort === "recent") list.sort((a,b) => new Date(state.collection[b.id].lastObtainedAt) - new Date(state.collection[a.id].lastObtainedAt));
  $("#collection-grid").innerHTML = list.length ? list.map(card).join("") : '<div class="empty-state">目前沒有角色資料或收藏。匯入角色資料後，這裡會顯示收藏內容。</div>';
  renderStats();
}
function renderArchive() {
  const q = $("#archive-search").value.trim().toLowerCase();
  const rarity = $("#archive-rarity").value;
  const owned = $("#archive-owned").value;
  const list = CHARACTERS.filter(c => (!q || (c.name+" "+c.roman+" "+c.anime+" "+c.element).toLowerCase().includes(q)) && (rarity === "all" || c.rarity === rarity) && (owned === "all" || (owned === "owned" ? !!state.collection?.[c.id] : !state.collection?.[c.id])));
  $("#archive-grid").innerHTML = list.length ? list.map(card).join("") : '<div class="empty-state">角色資料庫目前是空的。介面已就緒，等待日後匯入資料。</div>';
  $("#archive-count").textContent = "顯示 " + list.length + " / " + CHARACTERS.length + " 位角色";
  renderStats();
}
function renderRecent() {
  const list = (state.history || []).slice(0,5).map(h => character(h.characterId)).filter(Boolean);
  $("#recent-draws").innerHTML = list.length ? list.map(card).join("") : '<div class="empty-state">目前沒有紀錄。這是保留介面用的空白原型。</div>';
}
function renderAll() { renderStats(); renderRecent(); if ($("#page-collection").classList.contains("active")) renderCollection(); if ($("#page-archive").classList.contains("active")) renderArchive(); }

$$("[data-page]").forEach(b => b.addEventListener("click", () => go(b.dataset.page)));
$("#draw-one").addEventListener("click", () => toast("目前是空白介面骨架，尚未載入角色資料。"));
$("#draw-ten").addEventListener("click", () => toast("目前是空白介面骨架，尚未載入角色資料。"));
$("#draw-one").disabled = true;
$("#draw-ten").disabled = true;
$("#show-rates").addEventListener("click", () => toast("角色資料與遊戲規則尚未設定。"));
$$("[data-close]").forEach(b => b.addEventListener("click", () => b.closest("dialog").close()));
["collection-search","collection-rarity","collection-sort"].forEach(id => $("#"+id).addEventListener("input", renderCollection));
["archive-search","archive-rarity","archive-owned"].forEach(id => $("#"+id).addEventListener("input", renderArchive));
document.addEventListener("click", e => {
  const target = e.target.closest("[data-character]");
  if (!target) return;
  const c = character(target.dataset.character);
  if (!c) return;
  $("#character-detail").innerHTML = `<div class="detail-hero" style="background:${c.bg}">${esc(c.symbol)}</div><span class="eyebrow">${esc(c.id)} / CHARACTER PROFILE</span><h2>${esc(c.name)}</h2><div class="detail-tags"><span class="chip ${c.rarity.toLowerCase()}">${esc(c.rarity)}</span><span class="chip sr">${esc(c.element)}</span></div><p class="detail-copy">${esc(c.bio)}</p><p class="detail-copy">所屬作品：${esc(c.anime)}</p>`;
  $("#character-dialog").showModal();
});
$("#reset-demo").addEventListener("click", () => {
  if (!confirm("確定重設本機介面示範資料？")) return;
  state = resetSave();
  renderAll();
  toast("本機示範資料已重設。");
});
renderAll();
