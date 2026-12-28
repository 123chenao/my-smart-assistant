"use strict";

const state = {
  mode: "none",
  aiAvailable: false,
  modelName: "",
  notes: [],
  todos: [],
  messages: [],
  lastUsed: [],
  extraction: null,
};

const MODE_LABELS = {
  model: "真实模型",
  demo: "离线演示",
  none: "未配置模型",
};

let toastTimer = null;

const $ = (id) => document.getElementById(id);

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined && text !== null) element.textContent = String(text);
  return element;
}

function formatDateTime(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString("zh-CN", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
}

function isOverdue(dateString) {
  if (!dateString) return false;
  const due = new Date(`${dateString}T23:59:59`);
  return !Number.isNaN(due.getTime()) && due.getTime() < Date.now();
}

function showToast(message, kind = "success") {
  const toast = $("toast");
  toast.textContent = message;
  toast.className = `toast ${kind === "error" ? "is-error" : "is-success"}`;
  toast.hidden = false;
  if (toastTimer) window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => {
    toast.hidden = true;
  }, 3600);
}

async function api(path, options = {}) {
  const headers = { Accept: "application/json" };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(path, { ...options, headers });
  let data = null;
  try {
    data = await response.json();
  } catch (_error) {
    data = null;
  }
  if (!response.ok) {
    const message = (data && data.error) || `请求失败（HTTP ${response.status}）`;
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return data;
}

function setButtonText(button, busy, busyText) {
  if (!button.dataset.idleText) {
    button.dataset.idleText = button.textContent;
  }
  button.textContent = busy ? busyText : button.dataset.idleText;
  button.disabled = busy;
}

/* ------------------------------------------------------------------ */
/* Mode and health                                                     */
/* ------------------------------------------------------------------ */

function renderMode() {
  const badge = $("mode-badge");
  badge.textContent = MODE_LABELS[state.mode] || "未知模式";
  badge.dataset.mode = state.mode;
  $("model-name").textContent =
    state.mode === "model" && state.modelName ? state.modelName : "";

  const notice = $("mode-notice");
  if (state.aiAvailable) {
    notice.hidden = true;
    notice.textContent = "";
  } else {
    notice.hidden = false;
    notice.textContent =
      "当前为无模型模式：笔记与待办完整可用；AI 对话和通知抽取需要配置 API Key，或在 .env 中设置 AI_DEMO_MODE=1 开启离线演示。";
  }
}

function setAiEnabled(enabled) {
  const chatSend = $("chat-send");
  const extractRun = $("extract-run");
  const chatInput = $("chat-input");
  const extractInput = $("extract-input");
  chatSend.disabled = !enabled;
  extractRun.disabled = !enabled;
  chatInput.disabled = !enabled;
  extractInput.disabled = !enabled;
  if (enabled) {
    setButtonText(chatSend, false, "");
    setButtonText(extractRun, false, "");
  }
}

async function loadHealth() {
  const data = await api("/api/health");
  state.mode = data.ai.mode;
  state.aiAvailable = Boolean(data.ai.available);
  state.modelName = data.ai.model || "";
  renderMode();
  setAiEnabled(state.aiAvailable);
  updateCounts(data.counts || {});
}

function updateCounts(counts) {
  if (typeof counts.notes === "number") {
    $("notes-count").textContent = `${counts.notes} 条`;
  }
  if (typeof counts.todos === "number") {
    $("todos-count").textContent = `${counts.todos} 项`;
  }
}

/* ------------------------------------------------------------------ */
/* Notes                                                               */
/* ------------------------------------------------------------------ */

function renderNotes() {
  const list = $("notes-list");
  list.replaceChildren();
  if (state.notes.length === 0) {
    list.append(node("p", "empty-state", "还没有笔记，先记下一条课程重点。"));
    return;
  }
  state.notes.forEach((note) => {
    const item = node("article", "note");
    const head = node("div", "item-head");
    head.append(node("h3", "note-title", note.title));

    const remove = node("button", "btn ghost", "删除");
    remove.type = "button";
    remove.setAttribute("aria-label", `删除笔记：${note.title}`);
    remove.addEventListener("click", () => deleteNote(note));
    head.append(remove);

    item.append(head);
    if (note.body) item.append(node("p", "note-body", note.body));
    item.append(node("p", "item-meta", `保存于 ${formatDateTime(note.created_at)}`));
    list.append(item);
  });
}

async function refreshNotes() {
  const data = await api("/api/notes");
  state.notes = data.notes || [];
  renderNotes();
  $("notes-count").textContent = `${state.notes.length} 条`;
}

async function createNote(event) {
  event.preventDefault();
  const titleInput = $("note-title");
  const bodyInput = $("note-body");
  const submit = $("note-submit");
  const title = titleInput.value.trim();
  const body = bodyInput.value.trim();
  if (!title) {
    showToast("请先填写笔记标题。", "error");
    titleInput.focus();
    return;
  }
  setButtonText(submit, true, "保存中…");
  try {
    await api("/api/notes", {
      method: "POST",
      body: JSON.stringify({ title, body }),
    });
    titleInput.value = "";
    bodyInput.value = "";
    await refreshNotes();
    showToast("笔记已保存。");
    titleInput.focus();
  } catch (error) {
    showToast(error.message || "笔记保存失败。", "error");
  } finally {
    setButtonText(submit, false, "");
  }
}

async function deleteNote(note) {
  if (!window.confirm(`删除笔记「${note.title}」？此操作不可撤销。`)) return;
  try {
    await api(`/api/notes/${note.id}`, { method: "DELETE" });
    await refreshNotes();
    showToast("笔记已删除。");
  } catch (error) {
    showToast(error.message || "笔记删除失败。", "error");
  }
}

/* ------------------------------------------------------------------ */
/* Todos                                                               */
/* ------------------------------------------------------------------ */

function renderTodoSection(host, todos, label) {
  if (todos.length === 0) return;
  host.append(node("p", "section-label", label));
  todos.forEach((todo) => {
    const done = Boolean(todo.done);
    const row = node("div", `todo-item${done ? " done" : ""}`);
    const checkLabel = node("label", "todo-check");
    const checkbox = node("input");
    checkbox.type = "checkbox";
    checkbox.checked = done;
    checkbox.setAttribute("aria-label", `标记待办：${todo.title}`);
    checkbox.addEventListener("change", () => toggleTodo(todo, checkbox.checked));
    checkLabel.append(checkbox);

    const main = node("div", "todo-main");
    main.append(node("p", "todo-title", todo.title));
    const meta = node("p", "todo-meta");
    if (todo.due_date) {
      const due = node(
        "span",
        !done && isOverdue(todo.due_date) ? "todo-overdue" : "",
        `截止 ${todo.due_date}`
      );
      meta.append(due);
      if (!done && isOverdue(todo.due_date)) {
        meta.append(document.createTextNode(" · 已逾期"));
      }
    } else {
      meta.append(document.createTextNode("无截止日期"));
    }
    main.append(meta);

    const remove = node("button", "btn ghost", "删除");
    remove.type = "button";
    remove.setAttribute("aria-label", `删除待办：${todo.title}`);
    remove.addEventListener("click", () => deleteTodo(todo));

    row.append(checkLabel, main, remove);
    host.append(row);
  });
}

function renderTodos() {
  const list = $("todos-list");
  list.replaceChildren();
  if (state.todos.length === 0) {
    list.append(node("p", "empty-state", "还没有待办，把接下来要做的事记下来。"));
    return;
  }
  const pending = state.todos.filter((todo) => !todo.done);
  const done = state.todos.filter((todo) => todo.done);
  renderTodoSection(list, pending, "待完成");
  renderTodoSection(list, done, "已完成");
}

async function refreshTodos() {
  const data = await api("/api/todos");
  state.todos = data.todos || [];
  renderTodos();
  $("todos-count").textContent = `${state.todos.length} 项`;
}

async function createTodo(event) {
  event.preventDefault();
  const titleInput = $("todo-title");
  const dueInput = $("todo-due");
  const submit = $("todo-submit");
  const title = titleInput.value.trim();
  const dueDate = dueInput.value || null;
  if (!title) {
    showToast("请先填写待办事项。", "error");
    titleInput.focus();
    return;
  }
  setButtonText(submit, true, "添加中…");
  try {
    await api("/api/todos", {
      method: "POST",
      body: JSON.stringify({ title, due_date: dueDate }),
    });
    titleInput.value = "";
    dueInput.value = "";
    await refreshTodos();
    showToast("待办已添加。");
    titleInput.focus();
  } catch (error) {
    showToast(error.message || "待办添加失败。", "error");
  } finally {
    setButtonText(submit, false, "");
  }
}

async function toggleTodo(todo, done) {
  try {
    await api(`/api/todos/${todo.id}`, {
      method: "PATCH",
      body: JSON.stringify({ done }),
    });
    await refreshTodos();
  } catch (error) {
    showToast(error.message || "待办状态更新失败。", "error");
    try {
      await refreshTodos();
    } catch (_ignored) {
      /* keep the old list if the refresh also fails */
    }
  }
}

async function deleteTodo(todo) {
  if (!window.confirm(`删除待办「${todo.title}」？`)) return;
  try {
    await api(`/api/todos/${todo.id}`, { method: "DELETE" });
    await refreshTodos();
    showToast("待办已删除。");
  } catch (error) {
    showToast(error.message || "待办删除失败。", "error");
  }
}

/* ------------------------------------------------------------------ */
/* Chat                                                                */
/* ------------------------------------------------------------------ */

function scrollChatToBottom() {
  const list = $("chat-messages");
  list.scrollTop = list.scrollHeight;
}

function renderMessages() {
  const list = $("chat-messages");
  list.replaceChildren();
  if (state.messages.length === 0) {
    list.append(node("p", "empty-state", "还没有对话。问一个你笔记里的问题吧。"));
    return;
  }
  state.messages.forEach((message) => {
    const row = node("div", `message ${message.role}`);
    row.append(node("div", "bubble", message.content));
    list.append(row);
  });
  scrollChatToBottom();
}

function renderUsedNotes(notes) {
  const host = $("chat-used");
  host.replaceChildren();
  if (!notes || notes.length === 0) {
    host.hidden = true;
    return;
  }
  host.hidden = false;
  host.append(node("span", "", "参考笔记："));
  notes.forEach((note) => {
    const chip = node("span", "used-chip", note.title);
    chip.title = `笔记 #${note.id}`;
    host.append(chip);
  });
}

async function refreshMessages() {
  const data = await api("/api/messages");
  state.messages = data.messages || [];
  state.lastUsed = [];
  renderMessages();
  renderUsedNotes([]);
}

async function sendMessage(event) {
  event.preventDefault();
  if (!state.aiAvailable) return;
  const input = $("chat-input");
  const send = $("chat-send");
  const message = input.value.trim();
  if (!message) {
    showToast("请先输入问题。", "error");
    input.focus();
    return;
  }
  setButtonText(send, true, "思考中…");
  try {
    const data = await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({ message }),
    });
    state.messages.push({ role: "user", content: message });
    state.messages.push({ role: "assistant", content: data.answer });
    state.lastUsed = data.used_notes || [];
    input.value = "";
    renderMessages();
    renderUsedNotes(state.lastUsed);
    showToast("已回答。");
    input.focus();
  } catch (error) {
    showToast(error.message || "助手暂时不可用。", "error");
  } finally {
    setButtonText(send, false, "");
  }
}

async function clearChat() {
  if (state.messages.length === 0) return;
  if (!window.confirm("清空本地对话记录？笔记和待办不会受影响。")) return;
  try {
    await api("/api/messages", { method: "DELETE" });
    state.messages = [];
    state.lastUsed = [];
    renderMessages();
    renderUsedNotes([]);
    showToast("对话已清空。");
  } catch (error) {
    showToast(error.message || "清空对话失败。", "error");
  }
}

/* ------------------------------------------------------------------ */
/* Extraction                                                          */
/* ------------------------------------------------------------------ */

function renderExtraction() {
  const result = $("extract-result");
  const summary = $("extract-summary");
  const itemsHost = $("extract-items");
  const save = $("extract-save");
  itemsHost.replaceChildren();

  if (!state.extraction) {
    result.hidden = true;
    return;
  }

  const items = state.extraction.items || [];
  const rejected = state.extraction.rejected || 0;
  result.hidden = false;

  if (items.length === 0) {
    summary.textContent =
      rejected > 0
        ? `没有可用条目：模型返回的 ${rejected} 条均未通过格式校验。`
        : "没有识别到待办。";
  } else if (rejected > 0) {
    summary.textContent = `共 ${items.length} 条可用，已忽略 ${rejected} 条不合规条目。请确认后保存。`;
  } else {
    summary.textContent = `共识别 ${items.length} 条待办。请确认后保存。`;
  }

  items.forEach((item, index) => {
    const row = node("label", "extract-item");
    const checkbox = node("input");
    checkbox.type = "checkbox";
    checkbox.checked = true;
    checkbox.dataset.index = String(index);

    const main = node("div", "extract-main");
    main.append(node("p", "extract-title", item.title));
    main.append(
      node(
        "p",
        `extract-date${item.due_date ? "" : " is-missing"}`,
        item.due_date ? `截止 ${item.due_date}` : "未识别到截止日期"
      )
    );
    row.append(checkbox, main);
    itemsHost.append(row);
  });

  save.disabled = items.length === 0;
}

async function extractPreview(event) {
  event.preventDefault();
  if (!state.aiAvailable) return;
  const input = $("extract-input");
  const button = $("extract-run");
  const text = input.value.trim();
  if (!text) {
    showToast("请先粘贴要抽取的通知文本。", "error");
    input.focus();
    return;
  }
  setButtonText(button, true, "抽取中…");
  try {
    const data = await api("/api/extract", {
      method: "POST",
      body: JSON.stringify({ text }),
    });
    state.extraction = {
      items: data.items || [],
      rejected: data.rejected || 0,
    };
    renderExtraction();
    showToast("预览已生成，请确认后加入待办。");
  } catch (error) {
    showToast(error.message || "抽取失败。", "error");
  } finally {
    setButtonText(button, false, "");
  }
}

async function saveExtraction() {
  if (!state.extraction) return;
  const items = state.extraction.items || [];
  const chosen = Array.from(
    document.querySelectorAll("#extract-items input[type='checkbox']:checked")
  ).map((checkbox) => Number(checkbox.dataset.index));
  if (chosen.length === 0) {
    showToast("请至少勾选一条待办。", "error");
    return;
  }

  const button = $("extract-save");
  const idle = button.textContent;
  button.disabled = true;
  button.textContent = "保存中…";
  let saved = 0;
  const failed = new Set();
  for (const index of chosen) {
    const item = items[index];
    if (!item) continue;
    try {
      await api("/api/todos", {
        method: "POST",
        body: JSON.stringify({ title: item.title, due_date: item.due_date }),
      });
      saved += 1;
    } catch (_error) {
      failed.add(index);
    }
  }

  try {
    await refreshTodos();
  } catch (_ignored) {
    /* Saving succeeded; a failed list refresh should not undo or crash the action. */
  } finally {
    button.disabled = false;
    button.textContent = idle;
  }

  if (failed.size === 0) {
    state.extraction = null;
    $("extract-input").value = "";
    renderExtraction();
    showToast(`已将 ${saved} 条待办加入列表。`);
    return;
  }

  // Keep only items that were not successfully saved, so a retry cannot
  // accidentally create duplicates.
  state.extraction.items = items.filter(
    (_item, index) => !chosen.includes(index) || failed.has(index)
  );
  renderExtraction();
  showToast(`已加入 ${saved} 条，${failed.size} 条失败，请检查后重试。`, "error");
}

/* ------------------------------------------------------------------ */
/* Tabs and lifecycle                                                  */
/* ------------------------------------------------------------------ */

function switchTab(target) {
  const isChat = target === "chat";
  $("tab-chat").classList.toggle("is-active", isChat);
  $("tab-chat").setAttribute("aria-selected", String(isChat));
  $("tab-extract").classList.toggle("is-active", !isChat);
  $("tab-extract").setAttribute("aria-selected", String(!isChat));
  $("panel-chat").hidden = !isChat;
  $("panel-extract").hidden = isChat;
}

function bindEvents() {
  $("note-form").addEventListener("submit", createNote);
  $("todo-form").addEventListener("submit", createTodo);
  $("chat-form").addEventListener("submit", sendMessage);
  $("extract-form").addEventListener("submit", extractPreview);
  $("extract-save").addEventListener("click", saveExtraction);
  $("chat-clear").addEventListener("click", clearChat);
  $("tab-chat").addEventListener("click", () => switchTab("chat"));
  $("tab-extract").addEventListener("click", () => switchTab("extract"));

  $("chat-input").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      $("chat-form").requestSubmit();
    }
  });
  $("extract-input").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      $("extract-form").requestSubmit();
    }
  });
}

async function init() {
  bindEvents();
  try {
    await Promise.all([
      loadHealth(),
      refreshNotes(),
      refreshTodos(),
      refreshMessages(),
    ]);
  } catch (error) {
    showToast(error.message || "无法连接到本地服务。", "error");
  }
}

init();
