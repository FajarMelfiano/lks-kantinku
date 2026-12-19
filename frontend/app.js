const C = window.KANTIN_CONFIG;
const rupiah = (n) => "Rp" + Number(n || 0).toLocaleString("id-ID");
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
let cart = {};
let menus = [];
let ws;

// ---------- Cognito Hosted UI (implicit grant, id_token in the URL fragment)
function readTokenFromUrl() {
  const hash = new URLSearchParams(location.hash.slice(1));
  if (hash.get("id_token")) {
    sessionStorage.setItem("id_token", hash.get("id_token"));
    history.replaceState(null, "", location.pathname);
  }
}
function token() { return sessionStorage.getItem("id_token"); }
function claims() {
  try { return JSON.parse(atob(token().split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))); } catch (_) { return null; }
}
function login() {
  const url = `${C.COGNITO_DOMAIN}/oauth2/authorize?response_type=token&client_id=${C.CLIENT_ID}` +
    `&redirect_uri=${encodeURIComponent(C.REDIRECT_URI)}&scope=openid+email+profile`;
  location.href = url;
}
function logout() {
  sessionStorage.removeItem("id_token");
  location.href = `${C.COGNITO_DOMAIN}/logout?client_id=${C.CLIENT_ID}&logout_uri=${encodeURIComponent(C.REDIRECT_URI)}`;
}

async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json" };
  if (token()) headers.Authorization = token();
  const res = await fetch(C.API_URL + path, { ...opts, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || (data.errors || []).join(", ") || data.message || res.statusText);
  return data;
}

// ---------- Menu & cart
async function loadMenus() {
  const cat = document.getElementById("category").value;
  const data = await api("/menus" + (cat ? `?category=${cat}` : ""));
  menus = data.items;
  document.getElementById("menus").innerHTML = menus.map((m) => `
    <div class="card"><h4>${esc(m.name)}</h4><div class="price">${rupiah(m.price)}</div>
    <div class="stock">${m.category} · stok ${m.stock}</div>
    <button data-add="${m.id}" ${m.stock < 1 ? "disabled" : ""}>Tambah</button></div>`).join("");
  document.querySelectorAll("[data-add]").forEach((b) => b.onclick = () => { const id = +b.dataset.add; cart[id] = Math.min((cart[id] || 0) + 1, 5); renderCart(); });
}
function renderCart() {
  let total = 0;
  document.getElementById("cart").innerHTML = Object.entries(cart).map(([id, qty]) => {
    const m = menus.find((x) => x.id === +id) || { name: "#" + id, price: 0 };
    total += m.price * qty;
    return `<li>${esc(m.name)} × ${qty} <a href="#" data-del="${id}">hapus</a></li>`;
  }).join("");
  document.getElementById("cart-total").textContent = rupiah(total);
  document.querySelectorAll("[data-del]").forEach((a) => a.onclick = (e) => { e.preventDefault(); delete cart[a.dataset.del]; renderCart(); });
}
async function checkout() {
  const msg = document.getElementById("checkout-msg");
  if (!token()) { msg.textContent = "Masuk dulu untuk memesan."; return; }
  try {
    const order = await api("/orders", { method: "POST", body: JSON.stringify({
      items: Object.entries(cart).map(([id, qty]) => ({ menu_id: +id, qty })),
      pickup_time: document.getElementById("pickup").value,
      note: document.getElementById("note").value,
    }) });
    msg.textContent = `Pesanan ${order.order_code} dibuat, total ${rupiah(order.total)}.`;
    cart = {}; renderCart(); loadMenus();
  } catch (e) { msg.textContent = e.message; }
}

// ---------- Orders & kitchen board
async function loadOrders() {
  if (!token()) return;
  const data = await api("/orders");
  document.getElementById("my-orders").innerHTML = data.items.map((o) =>
    `<tr><td>${o.order_code}</td><td>${o.pickup_time}</td><td>${rupiah(o.total)}</td><td>${o.status}</td></tr>`).join("");
}
const NEXT = { QUEUED: "PREPARING", PREPARING: "READY", READY: "PICKED_UP" };
async function loadBoard() {
  if (!token()) return;
  const data = await api("/orders");
  const cols = ["QUEUED", "PREPARING", "READY", "PICKED_UP"];
  document.getElementById("board").innerHTML = cols.map((s) => `<div class="col"><h4>${s}</h4>${
    data.items.filter((o) => o.status === s).map((o) => `<div class="ticket"><b>${o.order_code}</b> · ${o.pickup_time}<br>${esc(o.customer)}<br>
      ${NEXT[s] ? `<button data-move="${o.id}" data-to="${NEXT[s]}">→ ${NEXT[s]}</button>` : ""}</div>`).join("")}</div>`).join("");
  document.querySelectorAll("[data-move]").forEach((b) => b.onclick = async () => {
    try { await api(`/orders/${b.dataset.move}/status`, { method: "PATCH", body: JSON.stringify({ status: b.dataset.to }) }); }
    catch (e) { alert(e.message); }
    loadBoard();
  });
}

// ---------- WebSocket feed
function feed(line) { const f = document.getElementById("feed"); f.textContent = `[${new Date().toLocaleTimeString("id-ID")}] ${line}\n` + f.textContent; }
function connectWs() {
  if (!C.WS_URL || C.WS_URL.startsWith("__")) return;
  const groups = (claims() || {})["cognito:groups"] || [];
  ws = new WebSocket(`${C.WS_URL}?role=${groups.includes("kitchen") ? "kitchen" : "student"}`);
  const state = document.getElementById("ws-state");
  ws.onopen = () => { state.textContent = "WebSocket: terhubung"; feed("connected"); };
  ws.onclose = () => { state.textContent = "WebSocket: terputus"; feed("disconnected, reconnect in 3s"); setTimeout(connectWs, 3000); };
  ws.onmessage = (ev) => {
    feed(ev.data);
    try { const msg = JSON.parse(ev.data); if (msg.event && msg.event.startsWith("order")) { loadBoard(); loadOrders(); } } catch (_) { /* ignore */ }
  };
}

// ---------- Wiring
document.querySelectorAll("nav button").forEach((b) => b.onclick = () => {
  document.querySelectorAll("nav button").forEach((x) => x.classList.toggle("active", x === b));
  document.querySelectorAll(".tab").forEach((t) => t.hidden = t.id !== "tab-" + b.dataset.tab);
  if (b.dataset.tab === "orders") loadOrders();
  if (b.dataset.tab === "kitchen") loadBoard();
});
document.getElementById("category").onchange = loadMenus;
document.getElementById("checkout").onclick = checkout;
document.getElementById("login").onclick = login;
document.getElementById("logout").onclick = logout;
document.getElementById("ws-ping").onclick = () => ws && ws.readyState === 1 && ws.send(JSON.stringify({ action: "ping" }));
document.getElementById("ws-clear").onclick = () => (document.getElementById("feed").textContent = "");

(async function init() {
  readTokenFromUrl();
  document.getElementById("version").textContent = "versi " + C.APP_VERSION;
  const c = claims();
  if (c) {
    document.getElementById("who").textContent = c.email + ((c["cognito:groups"] || []).includes("kitchen") ? " (dapur)" : "");
    document.getElementById("login").hidden = true; document.getElementById("logout").hidden = false;
  }
  try { const h = await api("/health"); document.getElementById("api-health").textContent = "API " + h.status; } catch (_) { document.getElementById("api-health").textContent = "API tidak terhubung"; }
  loadMenus().catch((e) => (document.getElementById("menus").textContent = e.message));
  connectWs();
})();
