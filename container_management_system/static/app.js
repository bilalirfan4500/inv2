const state = { token: localStorage.getItem("nlc_token"), user: null, charts: [], lines: [], warehouses: [], containers: [], inventory: [], currentPage: "dashboard" };
const $ = (selector, root = document) => root.querySelector(selector);
const esc = value => String(value ?? "").replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
const dateText = value => value ? new Date(value).toLocaleDateString(undefined, { day: "2-digit", month: "short", year: "numeric" }) : "—";
const dateTimeText = value => value ? new Date(value).toLocaleString(undefined, { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—";
const n = value => Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: 3 });
const todayISO = () => new Date().toISOString().slice(0, 10);
const optionList = (items, valueKey = "id", labelKey = "name", selected = "") =>
  items.map(item => `<option value="${esc(item[valueKey])}" ${String(item[valueKey]) === String(selected) ? "selected" : ""}>${esc(item[labelKey])}</option>`).join("");
const statusClass = status => String(status || "").toLowerCase().replace(/\s+/g, "-");

async function api(path, options = {}) {
  const headers = { ...(options.body ? { "Content-Type": "application/json" } : {}), ...(state.token ? { Authorization: `Bearer ${state.token}` } : {}), ...options.headers };
  const response = await fetch(path, { ...options, headers });
  if (response.status === 204) return null;
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && state.token) logout();
    throw new Error(body.detail || `Request failed (${response.status})`);
  }
  return body;
}

function toast(message, error = false) {
  const node = $("#toast");
  node.textContent = message;
  node.style.background = error ? "#a94444" : "";
  node.classList.add("show");
  window.setTimeout(() => node.classList.remove("show"), 3000);
}

function showLogin() {
  $("#login-screen").classList.remove("hidden");
  $("#app-shell").classList.add("hidden");
}

function showApp() {
  $("#login-screen").classList.add("hidden");
  $("#app-shell").classList.remove("hidden");
  $("#user-name").textContent = state.user.username;
  $("#user-role").textContent = state.user.role;
  $("#user-avatar").textContent = state.user.username.slice(0, 1).toUpperCase();
  document.querySelectorAll(".admin-only").forEach(item => item.classList.toggle("hidden", state.user.role !== "Admin"));
  $("#today-date").textContent = new Date().toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
}

function logout() {
  localStorage.removeItem("nlc_token");
  state.token = null;
  state.user = null;
  showLogin();
}

function header(kicker, title, description, actions = "") {
  return `<div class="page-heading"><div><div class="eyebrow">${esc(kicker)}</div><h1>${esc(title)}</h1><p>${esc(description)}</p></div><div class="heading-actions">${actions}</div></div>`;
}

function table(headers, rows, empty = "Nothing to show yet.") {
  const rowMarkup = Array.isArray(rows) ? rows.join("") : rows;
  if (!rowMarkup) return `<div class="empty-state"><i class="fa-regular fa-folder-open"></i>${esc(empty)}</div>`;
  return `<div class="table-responsive"><table class="data-table"><thead><tr>${headers.map(item => `<th>${esc(item)}</th>`).join("")}</tr></thead><tbody>${rowMarkup}</tbody></table></div>`;
}

function pill(status) {
  return `<span class="status-pill ${statusClass(status)}">${esc(status)}</span>`;
}

function actionsButton(label, action, id, icon = "fa-ellipsis") {
  return `<button class="btn-icon row-action" data-action="${esc(action)}" data-id="${esc(id)}" aria-label="${esc(label)}" title="${esc(label)}"><i class="fa-solid ${icon}"></i></button>`;
}

function kpi(label, value, foot, icon, tone = "") {
  return `<div class="kpi-card"><div class="kpi-top"><span>${esc(label)}</span><span class="kpi-icon ${tone}"><i class="fa-solid ${icon}"></i></span></div><div class="kpi-value">${esc(n(value))}</div><div class="kpi-foot">${esc(foot)}</div></div>`;
}

function panel(title, subtitle, content, action = "") {
  return `<section class="panel"><div class="panel-heading"><div><h3>${esc(title)}</h3><p>${esc(subtitle)}</p></div>${action}</div>${content}</section>`;
}

function renderDashboard(data) {
  const k = data.kpis;
  return `${header("TERMINAL AT A GLANCE", "Good day, " + state.user.username, "Here’s what’s happening across your terminal today.", `<select class="date-filter" id="dashboard-range"><option value="month">This month</option><option value="week">This week</option><option value="today">Today</option><option value="custom">Custom range</option></select><button class="btn-icon" id="refresh-dashboard" title="Refresh"><i class="fa-solid fa-rotate"></i></button>`)}
    <div id="custom-range" class="heading-actions hidden" style="margin:-12px 0 15px auto;justify-content:flex-end"><input class="toolbar-filter" type="date" id="range-start"><input class="toolbar-filter" type="date" id="range-end"><button class="btn-light" id="apply-range">Apply dates</button></div>
    <div class="kpi-grid">
      ${kpi("Containers received", k.received, "In selected period", "fa-arrow-down-to-bracket")}
      ${kpi("Containers dispatched", k.dispatched, "In selected period", "fa-arrow-up-from-bracket", "green")}
      ${kpi("Inside terminal", k.inside, "Currently on site", "fa-box", "amber")}
      ${kpi("Awaiting gate-out", k.awaiting_gate_out, "Ready for dispatch", "fa-truck")}
      ${kpi("Pending destuffing", k.pending_destuffing, "Work awaiting start", "fa-hourglass-half", "amber")}
      ${kpi("Completed destuffing", k.completed_destuffing, "All-time completed", "fa-circle-check", "green")}
      ${kpi("Inventory items", k.inventory_items, "Tracked stock records", "fa-cubes")}
      ${kpi("Cargo quantity", k.cargo_quantity, "Total units in stock", "fa-boxes-stacked", "green")}
    </div>
    <div class="dashboard-grid">
      ${panel("Container movement", "Gate-in vs. gate-out · last 6 months", '<div class="chart-wrap"><canvas id="movement-chart"></canvas></div>')}
      ${panel("Recent arrivals", "Latest container gate-ins", '<div id="recent-arrivals" class="activity-list"></div>', '<button class="panel-link" data-page="containers">View all <i class="fa-solid fa-arrow-right"></i></button>')}
    </div>
    <div class="dashboard-grid bottom">
      ${panel("Shipping line activity", "Containers by shipping line", '<div class="chart-wrap short"><canvas id="shipping-chart"></canvas></div>')}
      ${panel("Container sizes", "Current terminal inventory", '<div class="chart-wrap short"><canvas id="size-chart"></canvas></div>')}
      ${panel("Destuffing status", "Progress across all records", '<div class="chart-wrap short"><canvas id="destuffing-chart"></canvas></div>')}
      ${panel("Cargo inventory movement", "Stock in, out and adjustments · last 6 months", '<div class="chart-wrap short"><canvas id="stock-movement-chart"></canvas></div>')}
    </div>`;
}

function drawCharts(data) {
  state.charts.forEach(chart => chart.destroy());
  state.charts = [];
  if (typeof Chart === "undefined") return;
  const common = { responsive: true, maintainAspectRatio: false, plugins: { legend: { labels: { usePointStyle: true, boxWidth: 7, boxHeight: 7, font: { family: "DM Sans", size: 10 }, color: "#7d8b98" } } } };
  const movement = $("#movement-chart");
  if (movement) state.charts.push(new Chart(movement, {
    type: "bar",
    data: { labels: data.monthly_movement.map(item => item.month), datasets: [
      { label: "Gate-in", data: data.monthly_movement.map(item => item.in), backgroundColor: "#193c5d", borderRadius: 3, maxBarThickness: 18 },
      { label: "Gate-out", data: data.monthly_movement.map(item => item.out), backgroundColor: "#8bc9a8", borderRadius: 3, maxBarThickness: 18 },
    ] },
    options: { ...common, scales: { x: { grid: { display: false }, border: { display: false }, ticks: { color: "#98a3ad", font: { size: 9 } } }, y: { beginAtZero: true, grid: { color: "#eef1f3" }, border: { display: false }, ticks: { precision: 0, color: "#98a3ad", font: { size: 9 } } } } },
  }));
  const shipping = $("#shipping-chart");
  if (shipping) state.charts.push(new Chart(shipping, {
    type: "bar", data: { labels: data.shipping_lines.map(item => item.name), datasets: [{ data: data.shipping_lines.map(item => item.count), backgroundColor: "#274d6b", borderRadius: 3, barThickness: 10 }] },
    options: { ...common, indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true, grid: { color: "#eef1f3" }, border: { display: false }, ticks: { precision: 0, font: { size: 8 } } }, y: { grid: { display: false }, border: { display: false }, ticks: { font: { size: 9 }, color: "#758391" } } } },
  }));
  const doughnut = (id, labels, values, colors) => {
    const canvas = $(id);
    if (canvas) state.charts.push(new Chart(canvas, { type: "doughnut", data: { labels, datasets: [{ data: values, backgroundColor: colors, borderWidth: 0, hoverOffset: 4 }] }, options: { ...common, cutout: "70%", plugins: { legend: { position: "bottom", labels: { ...common.plugins.legend.labels, padding: 14 } } } } }));
  };
  doughnut("#size-chart", Object.keys(data.container_sizes), Object.values(data.container_sizes), ["#193c5d", "#8bc9a8", "#d9c48b"]);
  doughnut("#destuffing-chart", Object.keys(data.destuffing_status), Object.values(data.destuffing_status), ["#d9c48b", "#6c9abd", "#56ae83"]);
  const stockMovement = $("#stock-movement-chart");
  if (stockMovement) state.charts.push(new Chart(stockMovement, {
    type: "line",
    data: { labels: data.inventory_movement.map(item => item.month), datasets: [
      { label: "Stock in", data: data.inventory_movement.map(item => item.in), borderColor: "#193c5d", backgroundColor: "#193c5d", tension: .3, pointRadius: 2 },
      { label: "Stock out", data: data.inventory_movement.map(item => item.out), borderColor: "#56ae83", backgroundColor: "#56ae83", tension: .3, pointRadius: 2 },
      { label: "Adjustments", data: data.inventory_movement.map(item => item.adjustments), borderColor: "#d0a451", backgroundColor: "#d0a451", tension: .3, pointRadius: 2 },
    ] },
    options: { ...common, scales: { x: { grid: { display: false }, border: { display: false }, ticks: { color: "#98a3ad", font: { size: 9 } } }, y: { beginAtZero: true, grid: { color: "#eef1f3" }, border: { display: false }, ticks: { color: "#98a3ad", font: { size: 8 } } } } },
  }));
}

async function loadDashboard(startDate, endDate) {
  const query = startDate && endDate ? `?start_date=${encodeURIComponent(startDate)}&end_date=${encodeURIComponent(endDate)}` : "";
  const [data, containers] = await Promise.all([
    api(`/api/dashboard${query}`),
    api("/api/containers?page_size=5"),
  ]);
  $("#page-content").innerHTML = renderDashboard(data);
  $("#inside-count").textContent = n(data.kpis.inside);
  const activity = containers.items.map(item => `<div class="activity-row"><span class="activity-icon"><i class="fa-solid fa-arrow-down-to-bracket"></i></span><div class="activity-copy"><b>${esc(item.number)} <span class="table-secondary" style="display:inline">${esc(item.shipping_line)}</span></b><small>${esc(item.size)} · ${esc(item.vessel || "Vessel not recorded")}</small></div><span class="activity-time">${esc(dateText(item.gate_in))}</span></div>`).join("");
  $("#recent-arrivals").innerHTML = activity || '<div class="empty-state">No container arrivals yet.</div>';
  drawCharts(data);
  $("#dashboard-range").addEventListener("change", handleDashboardRange);
  $("#refresh-dashboard").addEventListener("click", () => loadPage("dashboard"));
  $("#apply-range").addEventListener("click", () => loadDashboard($("#range-start").value, $("#range-end").value));
  $("#page-content").querySelectorAll("[data-page]").forEach(button => button.addEventListener("click", () => loadPage(button.dataset.page)));
}

function handleDashboardRange(event) {
  const range = event.target.value;
  const custom = $("#custom-range");
  custom.classList.toggle("hidden", range !== "custom");
  if (range === "custom") {
    $("#range-start").value = todayISO().slice(0, 8) + "01";
    $("#range-end").value = todayISO();
    return;
  }
  const end = new Date();
  const start = new Date(end);
  if (range === "week") start.setDate(end.getDate() - 6);
  if (range === "today") start.setTime(end.getTime());
  if (range === "month") start.setDate(1);
  loadDashboard(start.toISOString().slice(0, 10), end.toISOString().slice(0, 10));
}

async function pageData() {
  const [lines, warehouses, containers, inventory] = await Promise.all([
    api("/api/shipping-lines"), api("/api/warehouses"), api("/api/containers?page_size=100"), api("/api/inventory"),
  ]);
  state.lines = lines;
  state.warehouses = warehouses;
  state.containers = containers.items;
  state.inventory = inventory;
}

async function loadPage(name) {
  state.currentPage = name;
  document.querySelectorAll(".nav-link").forEach(link => link.classList.toggle("active", link.dataset.page === name));
  const labels = { dashboard: "Overview", containers: "Containers", gateout: "Gate-out", destuffing: "Destuffing", inventory: "Inventory", reconciliation: "Reconciliation", warehouses: "Locations", shipping: "Shipping lines", tracking: "Container tracking", reports: "Reports", users: "User access" };
  $("#page-title").textContent = labels[name] || "Overview";
  $("#sidebar").classList.remove("open");
  $("#page-content").innerHTML = '<div class="empty-state"><i class="fa-solid fa-circle-notch fa-spin"></i>Loading workspace data…</div>';
  try {
    if (name === "dashboard") return await loadDashboard();
    await pageData();
    if (name === "containers") return await renderContainers();
    if (name === "gateout") return await renderGateOut();
    if (name === "destuffing") return await renderDestuffing();
    if (name === "inventory") return await renderInventory();
    if (name === "reconciliation") return await renderReconciliation();
    if (name === "warehouses") return await renderWarehouses();
    if (name === "shipping") return await renderShipping();
    if (name === "tracking") return renderTracking();
    if (name === "reports") return await renderReports();
    if (name === "users") return await renderUsers();
  } catch (error) {
    $("#page-content").innerHTML = `${header("WORKSPACE", labels[name], "Unable to load current records.")}<div class="panel"><div class="empty-state"><i class="fa-solid fa-triangle-exclamation"></i>${esc(error.message)}<br><button class="btn-light" style="margin-top:12px" id="retry-page">Try again</button></div></div>`;
    $("#retry-page").addEventListener("click", () => loadPage(name));
  }
}

function containerRows(items, includeAction = true) {
  return items.map(item => `<tr><td><span class="table-primary">${esc(item.number)}</span><span class="table-secondary">${esc(item.vessel || "No vessel recorded")}</span></td><td>${esc(item.size)}</td><td>${esc(item.shipping_line)}</td><td>${esc(dateText(item.gate_in))}</td><td>${pill(item.status)}</td><td>${includeAction ? `<div class="d-flex gap-1">${actionsButton("Track", "track-container", item.id, "fa-route")}${item.status === "Inside" ? actionsButton("Gate out", "gate-out", item.id, "fa-arrow-up-from-bracket") : ""}${item.status === "Inside" ? actionsButton("Edit", "edit-container", item.id, "fa-pen") : ""}</div>` : ""}</td></tr>`).join("");
}

async function renderContainers(search = "") {
  const result = await api(`/api/containers?page_size=100&search=${encodeURIComponent(search)}`);
  $("#page-content").innerHTML = `${header("YARD OPERATIONS", "Container register", "Track registered units, arrival details and current terminal status.", `<button class="btn-light" id="export-excel"><i class="fa-solid fa-file-excel"></i> Excel</button><button class="btn-light" id="export-containers"><i class="fa-solid fa-download"></i> CSV</button><button class="btn-main" id="add-container"><i class="fa-solid fa-plus"></i> Register container</button>`)}
  <section class="panel table-panel"><div class="table-toolbar"><h3>All containers <span class="table-secondary" style="display:inline">(${n(result.total)} records)</span></h3><div class="table-controls"><div class="search-box"><i class="fa-solid fa-magnifying-glass"></i><input id="container-search" placeholder="Search number or vessel…" value="${esc(search)}"></div><select class="toolbar-filter" id="container-status"><option value="">All statuses</option><option>Inside</option><option>Dispatched</option></select></div></div>${table(["Container / vessel", "Size", "Shipping line", "Gate-in", "Status", "Actions"], containerRows(result.items))}</section>`;
  $("#add-container").addEventListener("click", () => openContainerForm());
  $("#export-containers").addEventListener("click", () => downloadCSV("containers.csv", result.items.map(item => ({ number: item.number, size: item.size, shipping_line: item.shipping_line, vessel: item.vessel, voyage: item.voyage, gate_in: item.gate_in, status: item.status }))));
  $("#export-excel").addEventListener("click", downloadExcel);
  const searchNode = $("#container-search");
  let timer;
  searchNode.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => renderContainers(searchNode.value), 250); });
  $("#container-status").addEventListener("change", async event => {
    const filtered = await api(`/api/containers?page_size=100&search=${encodeURIComponent(searchNode.value)}&status_filter=${encodeURIComponent(event.target.value)}`);
    $(".data-table tbody").innerHTML = containerRows(filtered.items);
    bindRowActions();
  });
  bindRowActions();
}

async function renderGateOut() {
  const rows = state.containers.filter(item => item.status === "Inside");
  $("#page-content").innerHTML = `${header("DISPATCH MANAGEMENT", "Gate-out register", "Record outbound movements for containers inside the terminal.", `<span class="status-pill inside">${rows.length} awaiting dispatch</span>`)}
  <section class="panel table-panel"><div class="table-toolbar"><h3>Containers currently inside</h3><div class="table-controls"><div class="search-box"><i class="fa-solid fa-magnifying-glass"></i><input id="gate-search" placeholder="Find a container…"></div></div></div>${table(["Container / vessel", "Size", "Shipping line", "Gate-in", "Status", "Action"], containerRows(rows))}</section>`;
  $("#gate-search").addEventListener("input", event => document.querySelectorAll(".data-table tbody tr").forEach(row => row.classList.toggle("hidden", !row.textContent.toLowerCase().includes(event.target.value.toLowerCase()))));
  bindRowActions();
}

async function renderDestuffing() {
  const records = await api("/api/destuffing");
  const rows = records.map(item => `<tr><td><span class="table-primary">${esc(item.container)}</span></td><td>${esc(item.items)}</td><td>${esc(dateTimeText(item.started_at))}</td><td>${esc(dateText(item.completed_at))}</td><td>${pill(item.status)}</td><td>${item.status !== "Completed" ? `<button class="btn-light row-action" data-action="progress-destuffing" data-id="${item.id}">${item.status === "Pending" ? "Start" : "Complete"}</button>` : "—"}</td></tr>`);
  $("#page-content").innerHTML = `${header("CARGO HANDLING", "Destuffing", "Record cargo received and follow work through to completion.", `<button class="btn-main" id="add-destuffing"><i class="fa-solid fa-plus"></i> New record</button>`)}
  <section class="panel table-panel"><div class="table-toolbar"><h3>Destuffing activity</h3><span class="table-secondary">${records.length} records</span></div>${table(["Container", "Cargo items", "Started", "Completed", "Status", "Action"], rows)}</section>`;
  $("#add-destuffing").addEventListener("click", () => openDestuffingForm());
  document.querySelectorAll('[data-action="progress-destuffing"]').forEach(button => button.addEventListener("click", async () => {
    try { await api(`/api/destuffing/${button.dataset.id}`, { method: "PATCH", body: JSON.stringify({ status: button.textContent.trim() === "Start" ? "In Progress" : "Completed" }) }); toast("Destuffing status updated"); await loadPage("destuffing"); }
    catch (error) { toast(error.message, true); }
  }));
}

async function renderInventory(search = "") {
  const items = await api(`/api/inventory?search=${encodeURIComponent(search)}`);
  state.inventory = items;
  const rows = items.map(item => `<tr><td><span class="table-primary">${esc(item.item_name)}</span><span class="table-secondary">${esc(item.item_code || "No item code")} · ${esc(item.category || "Uncategorized")}</span></td><td>${esc(item.container_number || "—")}</td><td>${esc(item.warehouse)}<span class="table-secondary">${esc([item.rack, item.shelf, item.row, item.pallet].filter(Boolean).join(" / ") || "Location not set")}</span></td><td>${esc(n(item.quantity))} ${esc(item.unit)}</td><td>${esc(n(item.damaged_quantity))} ${esc(item.unit)}</td><td>${esc(n(item.available_quantity))} ${esc(item.unit)}</td><td><div class="d-flex gap-1">${actionsButton("Stock in", "stock-in", item.id, "fa-arrow-down")}${actionsButton("Stock out", "stock-out", item.id, "fa-arrow-up")}</div></td></tr>`);
  $("#page-content").innerHTML = `${header("WAREHOUSE CONTROL", "Inventory", "Find cargo, verify available stock and pinpoint its storage location.", `<button class="btn-light" id="inventory-history"><i class="fa-solid fa-clock-rotate-left"></i> Transaction history</button>`)}
  <section class="panel table-panel"><div class="table-toolbar"><h3>Stock on hand <span class="table-secondary" style="display:inline">(${items.length} lines)</span></h3><div class="table-controls"><div class="search-box"><i class="fa-solid fa-magnifying-glass"></i><input id="inventory-search" placeholder="Search item or code…" value="${esc(search)}"></div><select id="inventory-warehouse" class="toolbar-filter"><option value="">All warehouses</option>${optionList(state.warehouses)}</select></div></div>${table(["Item / category", "Container", "Warehouse / location", "Quantity", "Damaged", "Available", "Adjust"], rows)}</section>`;
  let timer;
  $("#inventory-search").addEventListener("input", event => { clearTimeout(timer); timer = setTimeout(() => renderInventory(event.target.value), 250); });
  $("#inventory-warehouse").addEventListener("change", async event => {
    const result = await api(`/api/inventory?warehouse_id=${encodeURIComponent(event.target.value)}&search=${encodeURIComponent($("#inventory-search").value)}`);
    $(".data-table tbody").innerHTML = inventoryRows(result);
    bindRowActions();
  });
  $("#inventory-history").addEventListener("click", showTransactionHistory);
  bindRowActions();
}

function inventoryRows(items) {
  return items.map(item => `<tr><td><span class="table-primary">${esc(item.item_name)}</span><span class="table-secondary">${esc(item.item_code || "No item code")} · ${esc(item.category || "Uncategorized")}</span></td><td>${esc(item.container_number || "—")}</td><td>${esc(item.warehouse)}<span class="table-secondary">${esc([item.rack, item.shelf, item.row, item.pallet].filter(Boolean).join(" / ") || "Location not set")}</span></td><td>${esc(n(item.quantity))} ${esc(item.unit)}</td><td>${esc(n(item.damaged_quantity))} ${esc(item.unit)}</td><td>${esc(n(item.available_quantity))} ${esc(item.unit)}</td><td><div class="d-flex gap-1">${actionsButton("Stock in", "stock-in", item.id, "fa-arrow-down")}${actionsButton("Stock out", "stock-out", item.id, "fa-arrow-up")}</div></td></tr>`).join("");
}

async function renderReconciliation() {
  const [records, stock] = await Promise.all([api("/api/reconciliations"), api("/api/inventory")]);
  const rows = records.map(row => `<tr><td>${esc(dateText(row.reconciliation_date))}</td><td><span class="table-primary">${esc(row.item_name)}</span></td><td>${esc(n(row.system_quantity))}</td><td>${esc(n(row.physical_quantity))}</td><td>${esc(n(row.difference))}</td><td>${pill(row.status)}</td><td>${row.approved_by ? `Approved · ${esc(row.approved_by)}` : actionsButton("Approve adjustment", "approve-reconciliation", row.id, "fa-check")}</td></tr>`);
  $("#page-content").innerHTML = `${header("STOCK CONTROL", "Reconciliation", "Compare book stock with physical counts and review approved adjustments.", `<button class="btn-main" id="add-reconciliation"><i class="fa-solid fa-plus"></i> Record count</button>`)}
  <section class="panel table-panel"><div class="table-toolbar"><h3>Physical count records</h3><span class="table-secondary">${records.length} records</span></div>${table(["Count date", "Item", "System", "Physical", "Difference", "Status", "Approval"], rows)}</section>`;
  $("#add-reconciliation").addEventListener("click", () => openReconciliationForm(stock));
  document.querySelectorAll('[data-action="approve-reconciliation"]').forEach(button => button.addEventListener("click", async () => {
    try { await api(`/api/reconciliations/${button.dataset.id}/approve`, { method: "POST" }); toast("Adjustment approved and recorded"); await loadPage("reconciliation"); }
    catch (error) { toast(error.message, true); }
  }));
}

async function renderWarehouses() {
  const rows = state.warehouses.map(item => `<tr><td><span class="table-primary">${esc(item.name)}</span><span class="table-secondary">${esc(item.code)}</span></td><td>${esc(item.location || "—")}</td><td>${pill(item.active ? "Active" : "Inactive")}</td><td>${esc(state.inventory.filter(stock => stock.warehouse_id === item.id).length)} stock lines</td></tr>`);
  $("#page-content").innerHTML = `${header("WAREHOUSE DIRECTORY", "Locations", "Manage warehouses used for storing and locating cargo.", `<button class="btn-main" id="add-warehouse"><i class="fa-solid fa-plus"></i> Add warehouse</button>`)}
  <section class="panel table-panel"><div class="table-toolbar"><h3>Registered warehouses</h3><span class="table-secondary">${state.warehouses.length} locations</span></div>${table(["Warehouse", "Location", "Status", "Inventory"], rows, "Add your first warehouse to start receiving cargo.")}</section>`;
  $("#add-warehouse").addEventListener("click", openWarehouseForm);
}

async function renderShipping() {
  const rows = state.lines.map(item => `<tr><td><span class="table-primary">${esc(item.name)}</span><span class="table-secondary">${esc(item.code)}</span></td><td>${esc(item.contact || "—")}</td><td>${esc(item.container_count)}</td><td>${pill(item.active ? "Active" : "Inactive")}</td><td>${actionsButton("Edit shipping line", "edit-shipping", item.id, "fa-pen")}</td></tr>`);
  $("#page-content").innerHTML = `${header("PARTNER DIRECTORY", "Shipping lines", "Maintain carrier details and view associated terminal activity.", `<button class="btn-main" id="add-shipping"><i class="fa-solid fa-plus"></i> Add shipping line</button>`)}
  <section class="panel table-panel"><div class="table-toolbar"><h3>Shipping line directory</h3><span class="table-secondary">${state.lines.length} registered</span></div>${table(["Shipping line", "Contact", "Containers", "Status", "Actions"], rows, "No shipping lines registered yet.")}</section>`;
  $("#add-shipping").addEventListener("click", () => openShippingForm());
  document.querySelectorAll('[data-action="edit-shipping"]').forEach(button => button.addEventListener("click", () => openShippingForm(state.lines.find(line => line.id === Number(button.dataset.id)))));
}

async function renderUsers() {
  const users = await api("/api/auth/users");
  const rows = users.map(user => `<tr><td><span class="table-primary">${esc(user.username)}</span></td><td>${esc(user.email)}</td><td>${esc(user.role)}</td><td>${pill(user.active ? "Active" : "Inactive")}</td></tr>`);
  $("#page-content").innerHTML = `${header("ACCESS CONTROL", "User access", "Manage terminal accounts and assign least-privilege roles.", `<button class="btn-main" id="add-user"><i class="fa-solid fa-plus"></i> Add user</button>`)}
  <section class="panel table-panel"><div class="table-toolbar"><h3>Terminal accounts</h3><span class="table-secondary">${users.length} accounts</span></div>${table(["Username", "Email", "Role", "Status"], rows)}</section>`;
  $("#add-user").addEventListener("click", openUserForm);
}

function openUserForm() {
  const fields = field("username", "Username", "text", "", "", true) +
    field("email", "Email", "email", "", "", true) +
    field("password", "Temporary password (12+ characters)", "password", "", "", true) +
    field("role", "Role", "select", "", '<option>Operations Staff</option><option>Warehouse Staff</option><option>Management / Reporting</option><option>Admin</option>', true, true);
  openModal("Add terminal user", "ACCESS CONTROL", fields, "Create user", async form => {
    await api("/api/auth/users", { method: "POST", body: JSON.stringify(formValues(form)) });
  });
}

function renderTracking() {
  $("#page-content").innerHTML = `${header("CONTAINER JOURNEY", "Container tracking", "Search a container to see its complete terminal timeline.", `<form id="tracking-form" class="table-controls"><div class="search-box"><i class="fa-solid fa-magnifying-glass"></i><input id="tracking-number" placeholder="Enter container number…" required></div><button class="btn-main"><i class="fa-solid fa-route"></i> Track</button></form>`)}
  <div id="tracking-result"></div>`;
  $("#tracking-form").addEventListener("submit", async event => {
    event.preventDefault();
    const number = $("#tracking-number").value.trim();
    const result = $("#tracking-result");
    try {
      const { items } = await api(`/api/containers?search=${encodeURIComponent(number)}&page_size=100`);
      const item = items.find(row => row.number.toLowerCase() === number.toLowerCase());
      if (!item) { result.innerHTML = '<div class="panel empty-state"><i class="fa-solid fa-magnifying-glass"></i>No matching container found.</div>'; return; }
      const history = await api(`/api/containers/${item.id}/history`);
      result.innerHTML = `<section class="panel tracking-result"><div class="tracking-summary"><div><div class="eyebrow">CONTAINER ${esc(item.size)}</div><h3 style="font:700 17px Manrope;margin:5px 0">${esc(item.number)}</h3><span class="table-secondary" style="display:inline">${esc(item.shipping_line)} · ${esc(item.vessel || "Vessel not recorded")} ${esc(item.voyage)}</span></div>${pill(item.status)}</div><div class="timeline">${history.timeline.map(event => `<div class="timeline-item"><b>${esc(event.type)}</b><p>${esc(event.description)}</p><small>${esc(dateTimeText(event.date))}</small></div>`).join("")}</div></section>`;
    } catch (error) { toast(error.message, true); }
  });
}

async function renderReports() {
  $("#page-content").innerHTML = `${header("OPERATIONAL INSIGHTS", "Reports", "Review movement, carrier activity and current terminal status.", `<select class="toolbar-filter" id="report-type"><option value="movement">Container movement</option><option value="shipping">Shipping line</option><option value="sizes">Container size</option><option value="pending">Pending containers</option></select><input type="date" class="toolbar-filter" id="report-start" value="${todayISO().slice(0, 8)}01"><input type="date" class="toolbar-filter" id="report-end" value="${todayISO()}"><button class="btn-light" id="load-report"><i class="fa-solid fa-filter"></i> Apply</button><button class="btn-light" id="export-report"><i class="fa-solid fa-download"></i> Export CSV</button>`)}
  <div id="report-content"></div>`;
  $("#load-report").addEventListener("click", loadReport);
  $("#export-report").addEventListener("click", async () => {
    try {
      await loadReport();
      downloadCSV(`${$("#report-type").value}-report.csv`, state.reportRows || []);
    } catch (error) { toast(error.message, true); }
  });
  await loadReport();
}

async function downloadExcel() {
  try {
    const response = await fetch("/api/containers/export.xlsx", { headers: { Authorization: `Bearer ${state.token}` } });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail || `Export failed (${response.status})`);
    }
    const link = document.createElement("a");
    link.href = URL.createObjectURL(await response.blob());
    link.download = "container-register.xlsx";
    link.click();
    URL.revokeObjectURL(link.href);
  } catch (error) { toast(error.message, true); }
}

async function fetchReport() {
  return api(`/api/reports/container-movement?start_date=${encodeURIComponent($("#report-start").value)}&end_date=${encodeURIComponent($("#report-end").value)}`);
}

async function loadReport() {
  const type = $("#report-type").value;
  if (type === "shipping") {
    const query = `?start_date=${encodeURIComponent($("#report-start").value)}&end_date=${encodeURIComponent($("#report-end").value)}`;
    const data = await api(`/api/reports/shipping-lines${query}`);
    state.reportRows = data.map(item => ({ shipping_line: item.shipping_line, code: item.code, total: item.total, inside: item.inside, dispatched: item.dispatched }));
    $("#report-content").innerHTML = `<section class="panel table-panel"><div class="table-toolbar"><h3>Shipping line movement</h3><span class="table-secondary">${data.length} lines</span></div>${table(["Shipping line", "Code", "Total", "Inside", "Dispatched"], data.map(item => `<tr><td>${esc(item.shipping_line)}</td><td>${esc(item.code)}</td><td>${esc(item.total)}</td><td>${esc(item.inside)}</td><td>${esc(item.dispatched)}</td></tr>`))}</section>`;
    return;
  }
  if (type === "sizes") {
    const data = await api("/api/reports/container-sizes");
    state.reportRows = data.map(item => ({ size: item.size, total: item.total, inside: item.inside, dispatched: item.dispatched }));
    $("#report-content").innerHTML = `<section class="panel table-panel"><div class="table-toolbar"><h3>Container size distribution</h3></div>${table(["Size", "Total", "Inside", "Dispatched"], data.map(item => `<tr><td>${esc(item.size)}</td><td>${esc(item.total)}</td><td>${esc(item.inside)}</td><td>${esc(item.dispatched)}</td></tr>`))}</section>`;
    return;
  }
  if (type === "pending") {
    const data = await api("/api/reports/pending-containers");
    state.reportRows = data.map(item => ({ container: item.number, size: item.size, shipping_line: item.shipping_line, vessel: item.vessel, gate_in: item.gate_in }));
    $("#report-content").innerHTML = `<section class="panel table-panel"><div class="table-toolbar"><h3>Containers awaiting gate-out</h3><span class="status-pill inside">${data.length} inside</span></div>${table(["Container", "Size", "Shipping line", "Vessel", "Gate-in"], data.map(item => `<tr><td>${esc(item.number)}</td><td>${esc(item.size)}</td><td>${esc(item.shipping_line)}</td><td>${esc(item.vessel || "—")}</td><td>${esc(dateTimeText(item.gate_in))}</td></tr>`))}</section>`;
    return;
  }
  const data = await fetchReport();
  state.reportRows = [
    ...data.received.map(item => ({ movement: "Gate-in", container: item.number, date: item.gate_in, shipping_line: item.shipping_line, status: item.status })),
    ...data.dispatched.map(item => ({ movement: "Gate-out", container: item.container, date: item.gate_out, destination: item.destination, transporter: item.transporter })),
  ];
  const arrivals = data.received.map(item => `<tr><td>${esc(item.number)}</td><td>${esc(item.shipping_line)}</td><td>${esc(item.size)}</td><td>${esc(dateTimeText(item.gate_in))}</td><td>${pill(item.status)}</td></tr>`);
  const dispatched = data.dispatched.map(item => `<tr><td>${esc(item.container)}</td><td>${esc(item.transporter || "—")}</td><td>${esc(item.truck_number || "—")}</td><td>${esc(item.destination || "—")}</td><td>${esc(dateTimeText(item.gate_out))}</td></tr>`);
  $("#report-content").innerHTML = `<div class="dashboard-grid"><section class="panel table-panel"><div class="table-toolbar"><h3>Daily / period container in</h3><span class="status-pill inside">${data.received.length} received</span></div>${table(["Container", "Shipping line", "Size", "Gate-in", "Status"], arrivals, "No arrivals in this period.")}</section><section class="panel table-panel"><div class="table-toolbar"><h3>Daily / period container out</h3><span class="status-pill dispatched">${data.dispatched.length} dispatched</span></div>${table(["Container", "Transporter", "Truck", "Destination", "Gate-out"], dispatched, "No dispatches in this period.")}</section></div>`;
}

function field(name, label, type = "text", value = "", options = "", required = false, full = false) {
  const cls = full ? "form-field full" : "form-field";
  const needed = required ? "required" : "";
  let control;
  if (type === "select") control = `<select class="form-control" name="${esc(name)}" ${needed}>${options}</select>`;
  else if (type === "textarea") control = `<textarea class="form-control" name="${esc(name)}" ${needed}>${esc(value)}</textarea>`;
  else control = `<input class="form-control" name="${esc(name)}" type="${esc(type)}" value="${esc(value)}" ${needed}>`;
  return `<div class="${cls}"><label>${esc(label)}${required ? " *" : ""}</label>${control}</div>`;
}

function openModal(title, eyebrow, fields, submitLabel, handler) {
  $("#modal-title").textContent = title;
  $("#modal-eyebrow").textContent = eyebrow;
  const form = $("#modal-form");
  form.innerHTML = `<div class="form-grid">${fields}</div><div class="form-actions"><button type="button" class="btn-light" id="cancel-modal">Cancel</button><button class="btn-main" type="submit">${esc(submitLabel)}</button></div>`;
  $("#cancel-modal").addEventListener("click", () => $("#modal").close());
  form.onsubmit = async event => {
    event.preventDefault();
    const submit = form.querySelector('[type="submit"]');
    submit.disabled = true;
    try { await handler(new FormData(form)); $("#modal").close(); toast("Changes saved successfully"); await loadPage(state.currentPage); }
    catch (error) { toast(error.message, true); }
    finally { submit.disabled = false; }
  };
  $("#modal").showModal();
}

function formValues(formData) {
  const values = Object.fromEntries(formData.entries());
  Object.keys(values).forEach(key => { if (values[key] === "") values[key] = null; });
  return values;
}

function openContainerForm(item = null) {
  const option = optionList(state.lines.filter(line => line.active), "id", "name", item?.shipping_line_id);
  const fields = field("number", "Container number", "text", item?.number || "", "", true) +
    field("size", "Container size", "select", "", `<option value="20ft">20 ft</option><option value="40ft">40 ft</option><option value="Other">Other</option>`, true) +
    field("loaded", "Movement type", "select", "", `<option value="true">Loaded</option><option value="false">Empty</option>`, true) +
    field("shipping_line_id", "Shipping line", "select", "", `<option value="">Select shipping line</option>${option}`, true) +
    field("vessel", "Vessel name", "text", item?.vessel || "") + field("voyage", "Voyage number", "text", item?.voyage || "") +
    field("bill_of_lading", "Bill of lading", "text", item?.bill_of_lading || "") +
    field("arrival_date", "Arrival date", "date", item?.arrival_date || "") +
    field("gate_in", "Gate-in date & time", "datetime-local", item?.gate_in ? new Date(item.gate_in).toISOString().slice(0, 16) : new Date().toISOString().slice(0, 16)) +
    field("transporter", "Transporter", "text", item?.transporter || "") +
    field("truck_number", "Truck number", "text", item?.truck_number || "") + field("seal_number", "Seal number", "text", item?.seal_number || "") +
    field("remarks", "Remarks", "textarea", item?.remarks || "", "", false, true);
  openModal(item ? "Edit container" : "Register container", "IN-GATE REGISTRATION", fields, item ? "Save changes" : "Register container", async form => {
    const values = formValues(form);
    values.shipping_line_id = Number(values.shipping_line_id);
    values.arrival_date ||= null;
    values.gate_in ||= null;
    values.loaded = values.loaded === "true";
    await api(item ? `/api/containers/${item.id}` : "/api/containers", { method: item ? "PUT" : "POST", body: JSON.stringify(values) });
  });
  if (item) {
    $("#modal-form [name=size]").value = item.size;
    $("#modal-form [name=loaded]").value = String(item.loaded);
    $("#modal-form [name=shipping_line_id]").value = item.shipping_line_id;
  }
}

function openGateOutForm(item) {
  const fields = field("gate_out", "Gate-out date & time", "datetime-local", new Date().toISOString().slice(0, 16), "", true) +
    field("truck_number", "Truck number", "text", item.truck_number || "", "", true) +
    field("transporter", "Transporter", "text", item.transporter || "", "", true) +
    field("dispatch_reference", "Dispatch reference") + field("destination", "Destination") +
    field("remarks", "Remarks", "textarea", "", "", false, true);
  openModal(`Dispatch ${item.number}`, "OUT-GATE MOVEMENT", fields, "Confirm gate-out", async form => {
    await api(`/api/containers/${item.id}/gate-out`, { method: "POST", body: JSON.stringify(formValues(form)) });
  });
}

function openDestuffingForm() {
  const containerOptions = optionList(state.containers.filter(item => item.status === "Inside"), "id", "number");
  const warehouseOptions = optionList(state.warehouses.filter(item => item.active), "id", "name");
  const cargoFields = index => `<div class="cargo-entry" data-index="${index}"><div class="d-flex justify-content-between align-items-center mb-2"><b class="table-primary">Cargo item ${index + 1}</b><button type="button" class="btn-icon remove-cargo" aria-label="Remove cargo item"><i class="fa-solid fa-xmark"></i></button></div><div class="form-grid">` +
    field(`cargo[${index}][item_name]`, "Item name", "text", "", "", true) +
    field(`cargo[${index}][item_code]`, "Item code") +
    field(`cargo[${index}][quantity]`, "Total quantity", "number", "", "", true) +
    field(`cargo[${index}][damaged_quantity]`, "Damaged quantity", "number", "0") +
    field(`cargo[${index}][unit]`, "Unit", "text", "pcs") +
    field(`cargo[${index}][category]`, "Category") +
    field(`cargo[${index}][package_type]`, "Package type") +
    field(`cargo[${index}][warehouse_id]`, "Storage warehouse", "select", "", `<option value="">Select warehouse</option>${warehouseOptions}`, true) +
    field(`cargo[${index}][rack]`, "Rack") +
    field(`cargo[${index}][shelf]`, "Shelf") +
    field(`cargo[${index}][row]`, "Row") +
    field(`cargo[${index}][pallet]`, "Pallet") + "</div></div>";
  const fields = field("container_id", "Container", "select", "", `<option value="">Select container</option>${containerOptions}`, true) +
    field("status", "Initial status", "select", "", '<option>Pending</option><option>In Progress</option><option>Completed</option>', true) +
    field("remarks", "Work remarks", "textarea", "", "", false, true) +
    `<div class="form-field full"><div class="d-flex justify-content-between align-items-center mb-2"><label class="mb-0">Cargo items</label><button type="button" class="btn-light" id="add-cargo-item"><i class="fa-solid fa-plus"></i> Add item</button></div><div id="cargo-items">${cargoFields(0)}</div></div>`;
  openModal("Record destuffing", "CARGO RECEIPT", fields, "Save destuffing", async form => {
    const v = formValues(form);
    const cargo = [...form.querySelectorAll(".cargo-entry")].map(entry => {
      const read = key => v[`cargo[${entry.dataset.index}][${key}]`];
      return {
        item_name: read("item_name"), item_code: read("item_code") || "", description: "",
        category: read("category") || "", package_type: read("package_type") || "",
        quantity: Number(read("quantity")), damaged_quantity: Number(read("damaged_quantity") || 0),
        unit: read("unit") || "pcs", warehouse_id: Number(read("warehouse_id")),
        rack: read("rack") || "", shelf: read("shelf") || "", row: read("row") || "", pallet: read("pallet") || "",
      };
    });
    await api("/api/destuffing", { method: "POST", body: JSON.stringify({ container_id: Number(v.container_id), status: v.status, remarks: v.remarks || "", items: cargo }) });
  });
  let nextCargoIndex = 1;
  $("#add-cargo-item").addEventListener("click", () => {
    $("#cargo-items").insertAdjacentHTML("beforeend", cargoFields(nextCargoIndex++));
  });
  $("#cargo-items").addEventListener("click", event => {
    const remove = event.target.closest(".remove-cargo");
    if (remove && $("#cargo-items").querySelectorAll(".cargo-entry").length > 1) remove.closest(".cargo-entry").remove();
  });
}

function openStockMovement(item, direction) {
  const fields = `<div class="form-field full"><label>Item</label><div class="form-control">${esc(item.item_name)} · ${esc(item.warehouse)}</div></div>` +
    field("quantity", "Quantity", "number", "", "", true) +
    field("reference", "Reference") + field("note", "Note", "textarea", "", "", false, true);
  const route = direction === "in" ? "stock-in" : "stock-out";
  openModal(direction === "in" ? "Stock in" : "Stock out", "INVENTORY MOVEMENT", fields, "Record movement", async form => {
    const v = formValues(form);
    await api(`/api/inventory/${route}`, { method: "POST", body: JSON.stringify({ stock_id: item.id, quantity: Number(v.quantity), reference: v.reference || "", note: v.note || "" }) });
  });
}

function openReconciliationForm(stock) {
  const choices = stock.map(item => `<option value="${item.id}">${esc(item.item_name)} · ${esc(item.warehouse)} (${esc(n(item.quantity))} ${esc(item.unit)})</option>`).join("");
  const fields = field("stock_id", "Inventory item", "select", "", `<option value="">Select item</option>${choices}`, true) +
    field("physical_quantity", "Physical quantity", "number", "", "", true) +
    field("verified_by", "Verified by", "text", state.user.username) + field("reason", "Reason") +
    field("remarks", "Remarks", "textarea", "", "", false, true);
  openModal("Record physical count", "STOCK RECONCILIATION", fields, "Save count", async form => {
    const v = formValues(form);
    await api("/api/reconciliations", { method: "POST", body: JSON.stringify({ ...v, stock_id: Number(v.stock_id), physical_quantity: Number(v.physical_quantity), verified_by: v.verified_by || "", reason: v.reason || "", remarks: v.remarks || "" }) });
  });
}

function openWarehouseForm() {
  const fields = field("name", "Warehouse name", "text", "", "", true) +
    field("code", "Warehouse code", "text", "", "", true) + field("location", "Location", "text", "", "", false, true);
  openModal("Add warehouse", "WAREHOUSE DIRECTORY", fields, "Add warehouse", async form => {
    await api("/api/warehouses", { method: "POST", body: JSON.stringify(formValues(form)) });
  });
}

function openShippingForm(item = null) {
  const fields = field("name", "Shipping line name", "text", item?.name || "", "", true) +
    field("code", "Shipping line code", "text", item?.code || "", "", true) +
    field("contact", "Contact information", "text", item?.contact || "") +
    field("active", "Status", "select", "", `<option value="true" ${item?.active !== false ? "selected" : ""}>Active</option><option value="false" ${item?.active === false ? "selected" : ""}>Inactive</option>`);
  if (item) {
    openModal("Edit shipping line", "PARTNER DIRECTORY", fields, "Save changes", async form => {
      const v = formValues(form);
      v.active = v.active === "true";
      await api(`/api/shipping-lines/${item.id}`, { method: "PUT", body: JSON.stringify(v) });
    });
  } else openModal("Add shipping line", "PARTNER DIRECTORY", fields, "Add shipping line", async form => {
    const v = formValues(form);
    v.active = v.active === "true";
    await api("/api/shipping-lines", { method: "POST", body: JSON.stringify(v) });
  });
}

function bindRowActions() {
  document.querySelectorAll(".row-action").forEach(button => {
    button.addEventListener("click", async () => {
      const item = state.containers.find(row => row.id === Number(button.dataset.id));
      const stock = state.inventory.find(row => row.id === Number(button.dataset.id));
      if (button.dataset.action === "gate-out" && item) openGateOutForm(item);
      else if (button.dataset.action === "edit-container" && item) openContainerForm(item);
      else if (button.dataset.action === "stock-in" && stock) openStockMovement(stock, "in");
      else if (button.dataset.action === "stock-out" && stock) openStockMovement(stock, "out");
      else if (button.dataset.action === "track-container" && item) {
        await loadPage("tracking");
        $("#tracking-number").value = item.number;
        $("#tracking-form").requestSubmit();
      }
    });
  });
}

async function showTransactionHistory() {
  try {
    const records = await api("/api/inventory/transactions");
    const rows = records.map(tx => `<tr><td>${esc(dateTimeText(tx.created_at))}</td><td>${esc(tx.item_name)}</td><td>${esc(tx.type)}</td><td>${esc(n(tx.quantity))}</td><td>${esc(n(tx.balance_after))}</td><td>${esc(tx.reference || "—")}</td><td>${esc(tx.created_by)}</td></tr>`);
    $("#page-content").innerHTML = `${header("WAREHOUSE CONTROL", "Inventory transactions", "Auditable record of all stock movements.", `<button class="btn-light" id="back-inventory"><i class="fa-solid fa-arrow-left"></i> Back to inventory</button>`)}<section class="panel table-panel">${table(["Date", "Item", "Movement", "Quantity", "Balance", "Reference", "Recorded by"], rows)}</section>`;
    $("#back-inventory").addEventListener("click", () => loadPage("inventory"));
  } catch (error) { toast(error.message, true); }
}

function downloadCSV(filename, rows) {
  if (!rows.length) { toast("No records to export", true); return; }
  const columns = Object.keys(rows[0]);
  const quote = value => `"${String(value ?? "").replace(/"/g, '""')}"`;
  const content = [columns.map(quote).join(","), ...rows.map(row => columns.map(key => quote(row[key])).join(","))].join("\r\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([content], { type: "text/csv;charset=utf-8" }));
  link.download = filename;
  link.click();
  URL.revokeObjectURL(link.href);
}

$("#login-form").addEventListener("submit", async event => {
  event.preventDefault();
  $("#login-error").textContent = "";
  const button = event.currentTarget.querySelector('button[type="submit"]');
  button.disabled = true;
  try {
    const response = await fetch("/api/auth/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username: $("#login-username").value.trim(), password: $("#login-password").value }) });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Unable to sign in");
    state.token = data.access_token;
    localStorage.setItem("nlc_token", state.token);
    state.user = data.user;
    showApp();
    await loadPage("dashboard");
  } catch (error) { $("#login-error").textContent = error.message; }
  finally { button.disabled = false; }
});

document.querySelectorAll(".nav-link").forEach(link => link.addEventListener("click", () => loadPage(link.dataset.page)));
$("#logout-button").addEventListener("click", logout);
$("#mobile-menu").addEventListener("click", () => $("#sidebar").classList.toggle("open"));

async function initialize() {
  if (!state.token) return showLogin();
  try {
    state.user = await api("/api/auth/me");
    showApp();
    await loadPage("dashboard");
  } catch { logout(); }
}

initialize();
