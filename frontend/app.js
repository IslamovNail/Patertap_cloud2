"use strict";
const API = (window.API_BASE || "") + "/api";
const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];
const typeName = (type) => t("type_" + type);
const PAGE = 12;
let META = { cities: [], districts: {}, universities: {} };
let offset = 0;
let timer = null;

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (n) => Number(n).toLocaleString(LOCALES[LANG]) + " ₸";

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
    return { token, email: c.email || t("account") };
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
  if (!code || state !== SS.get("pkce_state")) throw new Error(t("login_cancelled"));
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
  if (!res.ok) throw new Error(t("login_failed"));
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
function needLogin(messageKey) {
  if (!AUTH.cfg || currentUser()) return false;
  renderAuth();
  toast(t(messageKey), true);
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
      "Accept-Language": LANG, // the API answers in the language of the site
      ...(user ? { Authorization: "Bearer " + user.token } : {}),
      ...(options.headers || {}),
    },
  });
  const data = res.status === 204 ? null : await res.json().catch(() => ({}));
  if (res.status === 401) {
    LS.del("id_token");
    renderAuth();
    throw new Error((data && data.error) || t("need_login"));
  }
  if (!res.ok) throw new Error((data && data.error) || t("error_status", { status: res.status }));
  return data;
}

function toast(text, isError = false) {
  const box = $("#toast");
  box.textContent = text;
  box.className = "toast show" + (isError ? " err" : "");
  clearTimeout(box._h);
  box._h = setTimeout(() => (box.className = "toast"), 3500);
}

function formJSON(form) {
  const out = {};
  for (const el of form.elements) {
    if (!el.name) continue;
    if ("multi" in el.dataset) { out[el.name] ??= []; if (el.checked) out[el.name].push(el.value); }
    else if (el.type === "checkbox") out[el.name] = el.checked;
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
    : `<em>${t("choose_city")}</em>`;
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
  $("#walk-out").textContent = v >= 60 ? t("walk_any") : t("walk_up_to", { n: v });
}

function renderChips(p) {
  $("#chips").innerHTML = [...p.entries()].filter(([k]) => k !== "sort")
    .map(([k, v]) => `<span class="chip">${esc(t("chip_" + k))}${v === "1" ? "" : ": " + esc(k === "type" ? v.split(",").map(typeName).join(", ") : v)}</span>`).join("");
}

function card(l) {
  const tags = [
    `<span class="tag">${esc(typeName(l.type))}</span>`,
    `<span class="tag">${t("rooms_area", { rooms: l.rooms, area: l.area_m2 })}</span>`,
    `<span class="tag">${esc(t("walk_to", { n: l.walk_min, u: l.university }))}</span>`,
    l.furnished ? `<span class="tag ok">${t("chip_furnished")}</span>` : "",
    l.pets ? `<span class="tag ok">${t("chip_pets")}</span>` : "",
    l.internet ? `<span class="tag ok">${t("chip_internet")}</span>` : "",
    l.utilities_included ? `<span class="tag ok">${t("chip_utilities_included")}</span>` : "",
  ].join("");
  return `<article class="listing" data-id="${esc(l.id)}">
    <div class="price">${money(l.price)}<span class="muted small"> ${t("per_month")}</span></div>
    <div class="title">${esc(l.title)}</div>
    <div class="muted small">${esc(l.city)}, ${esc(l.district)} · ${esc(t("free_from", { date: l.available_from }))} · <span class="id">${esc(l.id)}</span></div>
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
  $("#res-count").textContent = t("loading");
  try {
    const data = await api("/listings?" + p);
    const html = data.items.map(card).join("");
    if (reset) $("#grid").innerHTML = html || `<p class="muted">${t("nothing")}</p>`;
    else $("#grid").insertAdjacentHTML("beforeend", html);
    offset += data.items.length;
    $("#res-count").textContent = data.price_range
      ? t("found_range", { n: data.total, min: money(data.price_range[0]), max: money(data.price_range[1]) })
      : t("found", { n: data.total });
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
      <p class="price" style="font-size:22px;font-weight:700">${money(l.price)} <span class="muted small">${t("per_month")}</span></p>
      <p>${esc(l.city)}, ${esc(l.district)} · ${esc(typeName(l.type))} · ${t("rooms_area", { rooms: l.rooms, area: l.area_m2 })}</p>
      <p>${esc(t("walk_to_long", { n: l.walk_min, u: l.university }))} · ${esc(t("free_from_long", { date: l.available_from }))}</p>
      <p>${esc(l.description)}</p>
      <p class="muted small">${esc(t("listing_warning", { id: l.id }))}</p>`;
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
  if (needLogin("need_login_inquiry")) return;
  const btn = e.submitter || e.target.querySelector("button:not([type=button])"); btn.disabled = true;
  try {
    await api("/inquiries", { method: "POST", body: JSON.stringify(formJSON(e.target)) });
    e.target.reset();
    $("#dlg").close();
    toast(t("inquiry_sent"));
  } catch (err) { toast(err.message, true); } finally { btn.disabled = false; }
});

/* ------------------------------------------------------------ AI */
let aiFilters = null;
let aiResult = null;
const aiText = $("#ai-form textarea");
aiText.addEventListener("input", () => ($("#ai-count").textContent = `${aiText.value.length}/500`));
$$(".chip-btn").forEach((b) => b.addEventListener("click", () => { aiText.value = b.textContent; aiText.dispatchEvent(new Event("input")); }));
function renderAiResult() {
  $("#ai-meta").textContent = t("ai_meta", { model: aiResult.model, s: (aiResult.latency_ms / 1000).toFixed(1) });
  $("#ai-grid").innerHTML = aiResult.listings.map(card).join("");
}
$("#ai-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (needLogin("need_login_ai")) return;
  const btn = e.submitter || e.target.querySelector("button:not([type=button])"); btn.disabled = true; btn.textContent = t("thinking");
  try {
    const r = await api("/ai", { method: "POST", body: JSON.stringify({ prompt: aiText.value.trim() }) });
    $("#ai-out").classList.remove("hidden");
    $("#ai-answer").textContent = r.answer;
    aiResult = r;
    renderAiResult();
    aiFilters = r.filters && Object.keys(r.filters).length ? r.filters : null;
    $("#ai-apply").classList.toggle("hidden", !aiFilters);
  } catch (err) { toast(err.message, true); } finally { btn.disabled = false; btn.textContent = t("ask"); }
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
function traits(r) {
  return [
    t("sleep_" + r.sleep),
    t("traits_clean", { v: t("clean_" + r.cleanliness).toLowerCase() }),
    t("traits_social", { v: t("social_" + r.social).toLowerCase() }),
    r.smoking ? t("smokes") : "",
    r.pets ? t("has_pet") : "",
  ].filter(Boolean).join(", ");
}

$("#match-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const p = new URLSearchParams();
  const fd = new FormData(e.target);
  for (const k of new Set(fd.keys())) {
    const v = fd.getAll(k).filter(Boolean).join(",");
    if (v) p.set(k, v);
  }
  try {
    const rows = await api("/matches?" + p);
    $("#match-list").innerHTML = rows.map((r) => {
      const color = r.compatibility >= 75 ? "var(--ok)" : r.compatibility >= 50 ? "var(--warn)" : "var(--bad)";
      return `<div class="person"><div class="score" style="background:${color}">${r.compatibility}%</div><div>
        <b>${esc(r.name)}</b> <span class="muted small">· ${esc(r.city)} · ${t("budget_of", { sum: money(r.budget) })}</span>
        <div class="tags">${r.gender ? `<span class="tag ok">${t("gender")}: ${esc(t("gender_" + r.gender).toLowerCase())}</span>` : ""}
          ${(r.languages || []).map((code) => `<span class="tag">${esc(t("lang_" + code))}</span>`).join("")}</div>
        <div class="small">${esc(traits(r))}</div>
        <div class="muted small">${esc(r.bio)}</div>
        <div class="muted small">${r.reasons.map(esc).join(" · ")}</div></div></div>`;
    }).join("") || `<p class="muted">${t("no_profiles")}</p>`;
  } catch (err) { toast(err.message, true); }
});
$("#rm-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (needLogin("need_login_profile")) return;
  try {
    await api("/roommates", { method: "POST", body: JSON.stringify(formJSON(e.target)) });
    e.target.reset();
    toast(t("profile_saved"));
    $("#match-form").requestSubmit();
  } catch (err) { toast(err.message, true); }
});

/* ------------------------------------------------------------ add listing */
$("#add-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (needLogin("need_login_listing")) return;
  const btn = e.submitter || e.target.querySelector("button:not([type=button])"); btn.disabled = true;
  try {
    const l = await api("/listings", { method: "POST", body: JSON.stringify(formJSON(e.target)) });
    e.target.reset();
    toast(t("published", { id: l.id }));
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
    const maxType = Math.max(1, ...s.types.map((x) => x.avg_price));
    $("#stats").innerHTML = `<h2>${t("stats_title")}</h2>
      <div class="kpis">
        <div class="kpi"><span class="muted small">${t("st_listings")}</span><b>${s.listings}</b></div>
        <div class="kpi"><span class="muted small">${t("st_avg")}</span><b>${money(s.avg_price)}</b></div>
        <div class="kpi"><span class="muted small">${t("st_range")}</span><b style="font-size:16px">${money(s.min_price)} – ${money(s.max_price)}</b></div>
        <div class="kpi"><span class="muted small">${t("st_roommates")}</span><b>${s.roommates}</b></div>
        <div class="kpi"><span class="muted small">${t("st_inquiries")}</span><b>${s.inquiries}</b></div>
      </div>
      <h3>${t("st_by_district")}</h3>
      <div class="bars">${s.districts.map((d) => `<div class="bar"><span>${esc(d.city)}, ${esc(d.district)} (${d.count})</span>
        <div style="width:${(d.avg_price / max) * 100}%"></div><span>${money(d.avg_price)}</span></div>`).join("")}</div>
      <h3>${t("st_by_type")}</h3>
      <div class="bars">${s.types.map((x) => `<div class="bar"><span>${esc(typeName(x.type))} (${x.count})</span>
        <div style="width:${(x.avg_price / maxType) * 100}%"></div><span>${money(x.avg_price)}</span></div>`).join("")}</div>`;
  } catch (e) { $("#stats").innerHTML = `<p class="muted">${esc(e.message)}</p>`; }
}

/* ------------------------------------------------------------ language switch: redraw what app.js has rendered */
document.addEventListener("langchange", async () => {
  renderAuth();
  updateWalk();
  renderDistricts(new FormData($("#filters")).getAll("district").map((d) => d.toLowerCase()));
  loadListings(true);
  if ($("#match-list").children.length) $("#match-form").requestSubmit();
  if ($("#tab-stats").classList.contains("active")) loadStats();
  if (aiResult) {
    try { aiResult.listings = await Promise.all(aiResult.listings.map((l) => api("/listings/" + encodeURIComponent(l.id)))); } catch { /* keep the old texts */ }
    renderAiResult();
  }
});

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
    try { await finishLogin(params); toast(t("logged_in")); } catch (e) { toast(e.message, true); }
  }
  renderAuth();
  try { await loadMeta(); } catch (e) { toast(t("api_down", { error: e.message }), true); }
  writeFilters(new URLSearchParams(location.search));
  loadListings(true);
  if (returnTab && returnTab !== "catalog") openTab(returnTab);
})();
