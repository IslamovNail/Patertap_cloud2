"use strict";
const API = (window.API_BASE || "") + "/api";
const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];
const TYPE = { room: "Комната", apartment: "Квартира", studio: "Студия", bed: "Койко-место" };
const SLEEP = { early: "жаворонок", late: "сова" };
const CLEAN = { tidy: "аккуратный", moderate: "средне", messy: "беспорядок" };
const SOCIAL = { quiet: "тихий", moderate: "средне", social: "общительный" };
const PAGE = 12;
let META = { cities: [], districts: {}, universities: {} };
let offset = 0;
let timer = null;

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (n) => Number(n).toLocaleString("ru-RU") + " ₸";

/* ------------------------------------------------------------ auth: Amazon Cognito, Authorization Code + PKCE */
const AUTH = { cfg: null };
const safe = (store) => ({
  get: (k) => { try { return store.getItem(k); } catch { return null; } },
  set: (k, v) => { try { store.setItem(k, v); } catch { /* storage blocked */ } },
  del: (k) => { try { store.removeItem(k); } catch { /* storage blocked */ } },
});
const LS = safe(window.localStorage), SS = safe(window.sessionStorage);
const b64url = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const redirectUri = () => location.origin + "/";

function jwtClaims(token) {
  const part = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
  return JSON.parse(decodeURIComponent(escape(atob(part))));
}

function currentUser() {
  const token = LS.get("id_token");
  if (!token) return null;
  try {
    const c = jwtClaims(token);
    if (c.exp * 1000 < Date.now() + 30000) { LS.del("id_token"); return null; } // expired: sign in again
    return { token, email: c.email || "аккаунт" };
  } catch { LS.del("id_token"); return null; }
}

async function login() {
  const verifier = b64url(crypto.getRandomValues(new Uint8Array(32)));
  const challenge = b64url(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(verifier)));
  const state = b64url(crypto.getRandomValues(new Uint8Array(16)));
  SS.set("pkce_verifier", verifier);
  SS.set("pkce_state", state);
  SS.set("return_search", location.search);
  SS.set("return_tab", ($(".tab.active") || {}).dataset?.tab || "catalog");
  location.href = AUTH.cfg.domain + "/oauth2/authorize?" + new URLSearchParams({
    response_type: "code", client_id: AUTH.cfg.clientId, redirect_uri: redirectUri(),
    scope: "openid email profile", code_challenge: challenge, code_challenge_method: "S256", state,
  });
}

async function finishLogin(params) {
  const code = params.get("code"), state = params.get("state");
  history.replaceState(null, "", location.pathname + (SS.get("return_search") || ""));
  if (!code || state !== SS.get("pkce_state")) throw new Error("Вход не завершён, попробуйте ещё раз.");
  const res = await fetch(AUTH.cfg.domain + "/oauth2/token", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "authorization_code", client_id: AUTH.cfg.clientId, code,
      redirect_uri: redirectUri(), code_verifier: SS.get("pkce_verifier") || "",
    }),
  });
  SS.del("pkce_verifier");
  SS.del("pkce_state");
  if (!res.ok) throw new Error("Не удалось войти, попробуйте ещё раз.");
  LS.set("id_token", (await res.json()).id_token);
}

function logout() {
  LS.del("id_token");
  location.href = AUTH.cfg.domain + "/logout?" + new URLSearchParams({ client_id: AUTH.cfg.clientId, logout_uri: redirectUri() });
}

function renderAuth() {
  if (!AUTH.cfg) return;
  const user = currentUser();
  $("#auth-box").classList.remove("hidden");
  $("#user-email").textContent = user ? user.email : "";
  $("#login-btn").classList.toggle("hidden", !!user);
  $("#logout-btn").classList.toggle("hidden", !user);
}

/** true = the action must stop because the user is not signed in */
function needLogin(what) {
  if (!AUTH.cfg || currentUser()) return false;
  renderAuth();
  toast(`Войдите, чтобы ${what}`, true);
  $("#login-btn").focus();
  return true;
}

async function loadAuthConfig() {
  try {
    const res = await fetch("/config.json", { cache: "no-store" });
    if (res.ok) AUTH.cfg = (await res.json()).auth || null; // no config.json (local run) = auth off
  } catch { AUTH.cfg = null; }
}

async function api(path, options = {}) {
  const user = currentUser();
  const res = await fetch(API + path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(user ? { Authorization: "Bearer " + user.token } : {}),
      ...(options.headers || {}),
    },
  });
  const data = res.status === 204 ? null : await res.json().catch(() => ({}));
  if (res.status === 401) {
    LS.del("id_token");
    renderAuth();
    throw new Error((data && data.error) || "Войдите в аккаунт, чтобы выполнить это действие.");
  }
  if (!res.ok) throw new Error((data && data.error) || `Ошибка ${res.status}`);
  return data;
}

function toast(text, isError = false) {
  const t = $("#toast");
  t.textContent = text;
  t.className = "toast show" + (isError ? " err" : "");
  clearTimeout(t._h);
  t._h = setTimeout(() => (t.className = "toast"), 3500);
}

function formJSON(form) {
  const out = {};
  for (const el of form.elements) {
    if (!el.name) continue;
    if (el.type === "checkbox") out[el.name] = el.checked;
    else if (el.type === "number") { if (el.value !== "") out[el.name] = Number(el.value); }
    else if (el.value !== "") out[el.name] = el.value.trim();
  }
  return out;
}

/* ------------------------------------------------------------ tabs */
function openTab(name) {
  $$(".tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  $$(".panel").forEach((p) => p.classList.toggle("active", p.id === "tab-" + name));
  if (name === "stats") loadStats();
  if (name === "roommates" && !$("#match-list").children.length) $("#match-form").requestSubmit();
}
$$(".tab").forEach((b) => b.addEventListener("click", () => openTab(b.dataset.tab)));

/* ------------------------------------------------------------ filters */
function fillSelect(select, values, keepFirst = true) {
  const first = keepFirst ? select.options[0].outerHTML : "";
  select.innerHTML = first + values.map((v) => `<option value="${esc(v)}">${esc(v)}</option>`).join("");
}

function renderDistricts(selected = []) {
  const city = $("#filters [name=city]").value;
  const box = $("#f-districts");
  const list = city ? META.districts[city] || [] : [];
  box.innerHTML = list.length
    ? list.map((d) => `<label><input type="checkbox" name="district" value="${esc(d)}" ${selected.includes(d.toLowerCase()) ? "checked" : ""}>${esc(d)}</label>`).join("")
    : "<em>Выберите город</em>";
  const unis = city ? META.universities[city] || [] : [...new Set(Object.values(META.universities).flat())].sort();
  const sel = $("#filters [name=university]");
  const current = sel.value;
  fillSelect(sel, unis);
  if (unis.includes(current)) sel.value = current;
}

function readFilters() {
  const fd = new FormData($("#filters"));
  const p = new URLSearchParams();
  for (const k of ["q", "city", "min_price", "max_price", "rooms_min", "rooms_max", "area_min", "university", "available_by"]) {
    const v = String(fd.get(k) || "").trim();
    if (v) p.set(k, v);
  }
  const types = fd.getAll("type");
  if (types.length) p.set("type", types.join(","));
  const districts = fd.getAll("district");
  if (districts.length) p.set("district", districts.join(","));
  const walk = Number(fd.get("max_walk"));
  if (walk < 60) p.set("max_walk", walk);
  for (const k of ["furnished", "pets", "internet", "utilities_included"]) if (fd.get(k)) p.set(k, "1");
  const sort = $("#sort").value;
  if (sort !== "price_asc") p.set("sort", sort);
  return p;
}

function writeFilters(p) {
  const f = $("#filters");
  f.reset();
  for (const k of ["q", "city", "min_price", "max_price", "rooms_min", "rooms_max", "area_min", "available_by"]) f.elements[k].value = p.get(k) || "";
  const types = (p.get("type") || "").split(",");
  $$("[name=type]", f).forEach((c) => (c.checked = types.includes(c.value)));
  renderDistricts((p.get("district") || "").toLowerCase().split(","));
  f.elements.university.value = p.get("university") || "";
  f.elements.max_walk.value = p.get("max_walk") || 60;
  for (const k of ["furnished", "pets", "internet", "utilities_included"]) f.elements[k].checked = p.get(k) === "1";
  $("#sort").value = p.get("sort") || "price_asc";
  updateWalk();
}

function updateWalk() {
  const v = Number($("#filters [name=max_walk]").value);
  $("#walk-out").textContent = v >= 60 ? "любое" : `до ${v} мин`;
}

function renderChips(p) {
  const names = { q: "поиск", city: "город", district: "район", min_price: "от", max_price: "до", type: "тип", rooms_min: "комнат от",
    rooms_max: "комнат до", area_min: "площадь от", university: "рядом с", max_walk: "пешком до", available_by: "заезд до",
    furnished: "мебель", pets: "животные", internet: "интернет", utilities_included: "коммуналка вкл." };
  $("#chips").innerHTML = [...p.entries()].filter(([k]) => k !== "sort")
    .map(([k, v]) => `<span class="chip">${esc(names[k] || k)}${v === "1" ? "" : ": " + esc(k === "type" ? v.split(",").map((t) => TYPE[t]).join(", ") : v)}</span>`).join("");
}

function card(l) {
  const tags = [
    `<span class="tag">${esc(TYPE[l.type] || l.type)}</span>`,
    `<span class="tag">${l.rooms} комн · ${l.area_m2} м²</span>`,
    `<span class="tag">${l.walk_min} мин до ${esc(l.university)}</span>`,
    l.furnished ? '<span class="tag ok">мебель</span>' : "",
    l.pets ? '<span class="tag ok">животные</span>' : "",
    l.internet ? '<span class="tag ok">интернет</span>' : "",
    l.utilities_included ? '<span class="tag ok">коммуналка вкл.</span>' : "",
  ].join("");
  return `<article class="listing" data-id="${esc(l.id)}">
    <div class="price">${money(l.price)}<span class="muted small"> /мес</span></div>
    <div class="title">${esc(l.title)}</div>
    <div class="muted small">${esc(l.city)}, ${esc(l.district)} · с ${esc(l.available_from)} · <span class="id">${esc(l.id)}</span></div>
    <div class="tags">${tags}</div>
  </article>`;
}

async function loadListings(reset = true) {
  const p = readFilters();
  if (reset) {
    offset = 0;
    history.replaceState(null, "", p.toString() ? "?" + p : location.pathname);
    renderChips(p);
  }
  p.set("limit", PAGE);
  p.set("offset", offset);
  $("#res-count").textContent = "Загрузка…";
  try {
    const data = await api("/listings?" + p);
    const html = data.items.map(card).join("");
    if (reset) $("#grid").innerHTML = html || '<p class="muted">Ничего не найдено. Попробуйте ослабить фильтры или спросите ИИ-помощника.</p>';
    else $("#grid").insertAdjacentHTML("beforeend", html);
    offset += data.items.length;
    $("#res-count").textContent = `Найдено: ${data.total}` + (data.price_range ? ` · от ${money(data.price_range[0])} до ${money(data.price_range[1])}` : "");
    $("#more").classList.toggle("hidden", offset >= data.total);
  } catch (e) {
    $("#res-count").textContent = "";
    toast(e.message, true);
  }
}

function scheduleLoad() {
  clearTimeout(timer);
  timer = setTimeout(() => loadListings(true), 300);
}

$("#filters").addEventListener("input", (e) => {
  if (e.target.name === "max_walk") updateWalk();
  if (e.target.name === "city") renderDistricts();
  scheduleLoad();
});
$("#filters").addEventListener("reset", () => setTimeout(() => { renderDistricts(); updateWalk(); scheduleLoad(); }));
$("#filters").addEventListener("submit", (e) => e.preventDefault());
$("#sort").addEventListener("change", () => loadListings(true));
$("#more").addEventListener("click", () => loadListings(false));

/* ------------------------------------------------------------ listing dialog */
async function openListing(id) {
  try {
    const l = await api("/listings/" + encodeURIComponent(id));
    $("#dlg-body").innerHTML = `<h2>${esc(l.title)}</h2>
      <p class="price" style="font-size:22px;font-weight:700">${money(l.price)} <span class="muted small">/мес</span></p>
      <p>${esc(l.city)}, ${esc(l.district)} · ${esc(TYPE[l.type])} · ${l.rooms} комн · ${l.area_m2} м²</p>
      <p>${l.walk_min} мин пешком до ${esc(l.university)} · свободно с ${esc(l.available_from)}</p>
      <p>${esc(l.description)}</p>
      <p class="muted small">ID ${esc(l.id)}. Перед оплатой проверьте собственника и договор.</p>`;
    $("#inq-form").elements.listing_id.value = l.id;
    $("#dlg").showModal();
  } catch (e) { toast(e.message, true); }
}
document.addEventListener("click", (e) => {
  const c = e.target.closest(".listing");
  if (c) openListing(c.dataset.id);
});
$("#dlg-close").addEventListener("click", () => $("#dlg").close());
$("#inq-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (needLogin("отправить заявку")) return;
  const btn = e.submitter || e.target.querySelector("button:not([type=button])"); btn.disabled = true;
  try {
    await api("/inquiries", { method: "POST", body: JSON.stringify(formJSON(e.target)) });
    e.target.reset();
    $("#dlg").close();
    toast("Заявка отправлена владельцу");
  } catch (err) { toast(err.message, true); } finally { btn.disabled = false; }
});

/* ------------------------------------------------------------ AI */
let aiFilters = null;
const aiText = $("#ai-form textarea");
aiText.addEventListener("input", () => ($("#ai-count").textContent = `${aiText.value.length}/500`));
$$(".chip-btn").forEach((b) => b.addEventListener("click", () => { aiText.value = b.textContent; aiText.dispatchEvent(new Event("input")); }));
$("#ai-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (needLogin("спросить ИИ-помощника")) return;
  const btn = e.submitter || e.target.querySelector("button:not([type=button])"); btn.disabled = true; btn.textContent = "Думаю…";
  try {
    const r = await api("/ai", { method: "POST", body: JSON.stringify({ prompt: aiText.value.trim() }) });
    $("#ai-out").classList.remove("hidden");
    $("#ai-answer").textContent = r.answer;
    $("#ai-meta").textContent = `Модель ${r.model} · ${(r.latency_ms / 1000).toFixed(1)} с`;
    $("#ai-grid").innerHTML = r.listings.map(card).join("");
    aiFilters = r.filters && Object.keys(r.filters).length ? r.filters : null;
    $("#ai-apply").classList.toggle("hidden", !aiFilters);
  } catch (err) { toast(err.message, true); } finally { btn.disabled = false; btn.textContent = "Спросить"; }
});
$("#ai-apply").addEventListener("click", () => {
  const f = aiFilters, p = new URLSearchParams();
  if (f.city) p.set("city", f.city);
  if (f.districts) p.set("district", f.districts.join(","));
  if (f.types) p.set("type", f.types.join(","));
  for (const k of ["min_price", "max_price", "rooms_min", "max_walk"]) if (f[k] != null) p.set(k, f[k]);
  for (const k of ["pets", "furnished", "internet"]) if (f[k]) p.set(k, "1");
  writeFilters(p);
  openTab("catalog");
  loadListings(true);
});

/* ------------------------------------------------------------ roommates */
$("#match-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const p = new URLSearchParams();
  const fd = new FormData(e.target);
  for (const [k, v] of fd.entries()) if (v !== "") p.set(k, v);
  try {
    const rows = await api("/matches?" + p);
    $("#match-list").innerHTML = rows.map((r) => {
      const color = r.compatibility >= 75 ? "var(--ok)" : r.compatibility >= 50 ? "var(--warn)" : "var(--bad)";
      return `<div class="person"><div class="score" style="background:${color}">${r.compatibility}%</div><div>
        <b>${esc(r.name)}</b> <span class="muted small">· ${esc(r.city)} · бюджет ${money(r.budget)}</span>
        <div class="small">${esc(SLEEP[r.sleep])}, ${esc(CLEAN[r.cleanliness])}, ${esc(SOCIAL[r.social])}${r.smoking ? ", курит" : ""}${r.pets ? ", с питомцем" : ""}</div>
        <div class="muted small">${esc(r.bio)}</div>
        <div class="muted small">${r.reasons.map(esc).join(" · ")}</div></div></div>`;
    }).join("") || '<p class="muted">Анкет пока нет.</p>';
  } catch (err) { toast(err.message, true); }
});
$("#rm-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (needLogin("сохранить анкету")) return;
  try {
    await api("/roommates", { method: "POST", body: JSON.stringify(formJSON(e.target)) });
    e.target.reset();
    toast("Анкета сохранена");
    $("#match-form").requestSubmit();
  } catch (err) { toast(err.message, true); }
});

/* ------------------------------------------------------------ add listing */
$("#add-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (needLogin("опубликовать объявление")) return;
  const btn = e.submitter || e.target.querySelector("button:not([type=button])"); btn.disabled = true;
  try {
    const l = await api("/listings", { method: "POST", body: JSON.stringify(formJSON(e.target)) });
    e.target.reset();
    toast(`Опубликовано: ${l.id}`);
    await loadMeta();
    openTab("catalog");
    loadListings(true);
  } catch (err) { toast(err.message, true); } finally { btn.disabled = false; }
});

/* ------------------------------------------------------------ stats */
async function loadStats() {
  try {
    const s = await api("/stats");
    const max = Math.max(1, ...s.districts.map((d) => d.avg_price));
    const maxType = Math.max(1, ...s.types.map((t) => t.avg_price));
    $("#stats").innerHTML = `<h2>Статистика каталога</h2>
      <div class="kpis">
        <div class="kpi"><span class="muted small">Объявлений</span><b>${s.listings}</b></div>
        <div class="kpi"><span class="muted small">Средняя цена</span><b>${money(s.avg_price)}</b></div>
        <div class="kpi"><span class="muted small">Диапазон</span><b style="font-size:16px">${money(s.min_price)} – ${money(s.max_price)}</b></div>
        <div class="kpi"><span class="muted small">Анкет соседей</span><b>${s.roommates}</b></div>
        <div class="kpi"><span class="muted small">Заявок владельцам</span><b>${s.inquiries}</b></div>
      </div>
      <h3>Средняя цена по районам</h3>
      <div class="bars">${s.districts.map((d) => `<div class="bar"><span>${esc(d.city)}, ${esc(d.district)} (${d.count})</span>
        <div style="width:${(d.avg_price / max) * 100}%"></div><span>${money(d.avg_price)}</span></div>`).join("")}</div>
      <h3>По типу жилья</h3>
      <div class="bars">${s.types.map((t) => `<div class="bar"><span>${esc(TYPE[t.type] || t.type)} (${t.count})</span>
        <div style="width:${(t.avg_price / maxType) * 100}%"></div><span>${money(t.avg_price)}</span></div>`).join("")}</div>`;
  } catch (e) { $("#stats").innerHTML = `<p class="muted">${esc(e.message)}</p>`; }
}

/* ------------------------------------------------------------ init */
async function loadMeta() {
  META = await api("/meta");
  fillSelect($("#filters [name=city]"), META.cities);
  fillSelect($("#match-form [name=city]"), META.cities);
}

$("#login-btn").addEventListener("click", login);
$("#logout-btn").addEventListener("click", logout);

(async function init() {
  await loadAuthConfig();
  let returnTab = null;
  const params = new URLSearchParams(location.search);
  if (AUTH.cfg && (params.has("code") || params.has("error"))) {
    returnTab = SS.get("return_tab");
    try { await finishLogin(params); toast("Вы вошли в аккаунт"); } catch (e) { toast(e.message, true); }
  }
  renderAuth();
  try { await loadMeta(); } catch (e) { toast("API недоступно: " + e.message, true); }
  writeFilters(new URLSearchParams(location.search));
  loadListings(true);
  if (returnTab && returnTab !== "catalog") openTab(returnTab);
})();
