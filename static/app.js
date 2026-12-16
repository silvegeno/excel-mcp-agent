"use strict";
const $ = (selector) => document.querySelector(selector);
const messages = $("#messages"), pending = $("#pending"), logList = $("#log-list");
let busy = false;
let entries = [];
const time = (value, seconds = false) => {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : new Intl.DateTimeFormat("ru-RU", {hour: "2-digit", minute: "2-digit", ...(seconds ? {second: "2-digit"} : {})}).format(date);
};
function node(tag, text, className) {
  const el = document.createElement(tag);
  if (text !== undefined && text !== null) el.textContent = String(text);
  if (className) el.className = className;
  return el;
}
function errorText(status, data) {
  if (status === 503 && data.error === "llm_unavailable") return "Модель недоступна (нет связи с LLM). Попробуйте ещё раз.";
  if (status === 503 && data.error === "mcp_unavailable") return `MCP-сервер недоступен: ${data.detail || "нет связи"}`;
  if (status === 429 && data.error === "demo_limit") return "Лимит сообщений на демо-стенде исчерпан, нажмите «Сбросить демо».";
  const detail = data.detail || data.error || `Ошибка HTTP ${status}`;
  return typeof detail === "string" ? detail : JSON.stringify(detail);
}
async function api(url, options) {
  let response;
  try { response = await fetch(url, options); } catch { throw new Error("Ошибка сети. Проверьте, что сервер запущен (окно run.cmd), соединение и попробуйте ещё раз."); }
  let data;
  try { data = await response.json(); } catch { throw new Error(`Некорректный ответ сервера (HTTP ${response.status}).`); }
  if (!response.ok) throw new Error(errorText(response.status, data));
  return data;
}
const post = (url, body) => api(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
function message(text, role) {
  const item = node("div", undefined, `message ${role}`);
  item.append(node("div", text), node("time", time(Date.now())));
  messages.append(item); messages.scrollTop = messages.scrollHeight;
}
function setBusy(value) {
  busy = value; $("#send").disabled = value; $("#thinking").hidden = !value;
  pending.querySelectorAll("button").forEach(button => { button.disabled = value; });
}
function renderLog() {
  logList.replaceChildren(); $("#log-count").textContent = entries.length;
  for (const entry of entries) {
    const item = node("article", undefined, "log-entry"), meta = node("div", undefined, "log-meta");
    meta.append(node("time", time(entry.ts)), node("code", entry.tool), node("span", entry.ok ? "ok" : "ошибка", entry.ok ? "log-ok" : "log-error"), node("span", `${entry.duration_ms ?? 0} мс`));
    const details = node("details"), summary = node("summary", "параметры и результат");
    details.append(summary, node("strong", "Параметры"), node("pre", JSON.stringify(entry.args ?? {}, null, 2)), node("strong", "Результат"), node("pre", typeof entry.result_full === "string" ? entry.result_full : JSON.stringify(entry.result_full ?? "", null, 2)));
    if (entry.error) details.append(node("p", entry.error, "error"));
    item.append(meta, node("p", entry.result_summary || "", "log-summary"), details); logList.append(item);
  }
}
async function loadLog() {
  try { const data = await api("/api/log?limit=50"); entries = data.items || []; renderLog(); }
  catch (error) { message(error.message, "system"); }
}
async function loadRequests() {
  const errorEl = $("#requests-error"), body = $("#requests-table tbody");
  try {
    const data = await api("/api/requests"); body.replaceChildren(); errorEl.hidden = true;
    for (const row of data.rows) {
      const tr = node("tr");
      for (const key of ["ID", "Клиент", "Проблема", "Статус"]) {
        const td = node("td"), value = row[key] ?? "";
        if (key === "Статус") { const badge = node("span", value, "badge"); const classes = {"Новый": "new", "В работе": "progress", "Готово": "done"}; if (classes[value]) badge.classList.add(classes[value]); td.append(badge); }
        else td.textContent = String(value);
        tr.append(td);
      }
      body.append(tr);
    }
    $("#empty").hidden = data.rows.length !== 0;
    $("#read-at").textContent = `источник: MCP · прочитано в ${time(data.read_at, true)}`;
  } catch (error) { errorEl.textContent = error.message; errorEl.hidden = false; }
}
function showPending(data) {
  pending.replaceChildren(); pending.hidden = !data;
  if (!data) return;
  const list = node("ul");
  for (const line of data.preview || []) list.append(node("li", line));
  const approve = node("button", "Подтвердить"), reject = node("button", "Отклонить", "secondary");
  approve.addEventListener("click", () => confirmChange(data.id, true)); reject.addEventListener("click", () => confirmChange(data.id, false));
  pending.append(node("h3", "Требуется подтверждение"), list, approve, reject);
}
function handleReply(data) {
  if (data.tool_calls?.length) { entries.unshift(...data.tool_calls.slice().reverse()); renderLog(); }
  if (data.reply) message(data.reply, "agent");
  showPending(data.pending_confirmation);
}
async function finishRequest() { await loadRequests(); await loadLog(); setBusy(false); }
async function confirmChange(id, approve) {
  if (busy) return;
  setBusy(true);
  try {
    const data = await post("/api/chat/confirm", {pending_id: id, approve});
    showPending(null); message(approve ? "Изменение подтверждено" : "Изменение отклонено", "system"); handleReply(data);
  } catch (error) { showPending(null); message(error.message, "system"); }
  finally { await finishRequest(); }
}
$("#chat-form").addEventListener("submit", async event => {
  event.preventDefault(); const input = $("#message"), text = input.value.trim();
  if (!text || busy) return;
  showPending(null); message(text, "user"); input.value = ""; setBusy(true);
  try { handleReply(await post("/api/chat", {message: text})); }
  catch (error) { message(error.message, "system"); }
  finally { await finishRequest(); input.focus(); }
});
$("#message").addEventListener("keydown", event => { if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); $("#chat-form").requestSubmit(); } });
$("#refresh").addEventListener("click", async () => { await loadRequests(); await loadLog(); });
$("#reset").addEventListener("click", async () => {
  if (busy) return; setBusy(true);
  try { await post("/api/reset", {}); showPending(null); message("Демо-данные восстановлены.", "system"); }
  catch (error) { message(error.message, "system"); }
  finally { await finishRequest(); }
});
async function init() {
  try {
    const health = await api("/api/health");
    const n = health.mcp_tools, ending = n % 100 >= 11 && n % 100 <= 14 ? "ов" : n % 10 === 1 ? "" : n % 10 >= 2 && n % 10 <= 4 ? "а" : "ов";
    $("#health").textContent = health.status === "ok" && n ? `MCP: ${n} инструмент${ending}` : "MCP недоступен";
    $("#health").classList.toggle("unavailable", health.status !== "ok" || !health.mcp_tools);
    $("#reset").hidden = !health.demo_mode;
  } catch (error) { $("#health").textContent = "MCP недоступен"; $("#health").classList.add("unavailable"); message(error.message, "system"); }
  await loadRequests(); await loadLog();
}
init();
