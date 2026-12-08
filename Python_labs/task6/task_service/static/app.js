const statuses = {
  new: "Новая", in_progress: "В работе", on_review: "На проверке",
  done: "Завершена", rejected: "Отклонена",
};
const priorities = {low: "Низкий", medium: "Средний", high: "Высокий", critical: "Критический"};
const actions = {
  task_created: "Задача создана", task_updated: "Задача изменена",
  task_transferred: "Задача передана", status_changed: "Статус изменён",
  comment_added: "Добавлен комментарий", deadline_near: "Приближается срок",
};
const transitions = {
  new: ["in_progress"], in_progress: ["on_review", "rejected"],
  on_review: ["done", "rejected"], done: [], rejected: [],
};
const views = {
  tasks: {title: "Задачи", list: "Все задачи", url: "/tasks"},
  notifications: {title: "Уведомления", list: "Входящие", url: "/workspace/notifications"},
  audit: {title: "Журнал аудита", list: "События", url: "/workspace/audit"},
};
const state = {view: "tasks", generation: 0};
const find = (selector) => document.querySelector(selector);
const dialog = find("#dialog");
const content = find("#dialog-content");
const filters = find("#filters");
const results = find("#results");
const metrics = find("#metrics");
const report = find("#report");

function escapeHTML(value) {
  const chars = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"};
  return String(value ?? "").replace(/[&<>"']/g, (char) => chars[char]);
}

function say(element, message = "") {
  element.textContent = message;
  element.hidden = !message;
}

async function api(url, method = "GET", data) {
  const response = await fetch(url, {
    method,
    headers: data === undefined ? undefined : {"Content-Type": "application/json"},
    body: data === undefined ? undefined : JSON.stringify(data),
  });
  const result = await response.json();
  if (!response.ok) {
    const details = Array.isArray(result.detail)
      ? result.detail.map((entry) => `${entry.loc.at(-1)}: ${entry.msg}`).join(" · ")
      : result.detail;
    throw new Error(details || "Не удалось выполнить запрос");
  }
  return result;
}

const formatDate = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
});

function date(value) {
  return value ? formatDate.format(new Date(value)) : "—";
}

function dateInput(value) {
  if (!value) return "";
  const time = new Date(value);
  time.setMinutes(time.getMinutes() - time.getTimezoneOffset());
  return time.toISOString().slice(0, 16);
}

function options(entries, active = "") {
  return Object.entries(entries).map(([key, label]) =>
    `<option value="${escapeHTML(key)}" ${key === active ? "selected" : ""}>${escapeHTML(label)}</option>`
  ).join("");
}

function field(label, input, wide = false) {
  return `<label class="form-label ${wide ? "wide" : ""}">${label}${input}</label>`;
}

function input(name, value = "", attributes = "") {
  return `<input name="${name}" value="${escapeHTML(value)}" ${attributes}>`;
}

function select(name, values, active = "") {
  return `<select name="${name}">${options(values, active)}</select>`;
}

function formValues(form) {
  return Object.fromEntries([...new FormData(form)].map(([key, value]) => [key, value.trim()]));
}

function filtersFor(view) {
  const department = field("Отдел", input("department", "", 'placeholder="Название отдела" maxlength="120"'));
  const actor = field("Сотрудник", input("actor", "", 'placeholder="Имя сотрудника" maxlength="120"'));
  if (view === "notifications") return department;
  if (view === "audit") {
    return field("Номер задачи", input("task_id", "", 'type="number" min="1"')) + actor;
  }
  return department + field("Статус", select("status", {"": "Все", ...statuses}))
    + field("Приоритет", select("priority", {"": "Все", ...priorities}))
    + field("Исполнитель", input("assignee", "", 'placeholder="Имя сотрудника" maxlength="120"'));
}

function setView(view) {
  state.view = view;
  find("#page-title").textContent = views[view].title;
  find("#list-title").textContent = views[view].list;
  find("#create-button").hidden = view !== "tasks";
  metrics.hidden = view !== "tasks";
  document.querySelectorAll("[data-view]").forEach((button) => {
    if (button.dataset.view === view) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  filters.innerHTML = filtersFor(view) + '<button class="quiet" type="submit">Применить</button>'
    + '<button class="quiet" type="reset">Сбросить</button>';
  say(report);
  load();
}

function taskMetrics(tasks = null) {
  const groups = [
    ["Всего", tasks?.length],
    ["В работе", tasks?.filter((task) => task.status === "in_progress").length],
    ["На проверке", tasks?.filter((task) => task.status === "on_review").length],
    ["Завершено", tasks?.filter((task) => task.status === "done").length],
  ];
  metrics.innerHTML = groups.map(([label, count]) =>
    `<div class="metric"><strong>${count ?? "—"}</strong><span>${label}</span></div>`
  ).join("");
}

function empty(title, body = "") {
  return `<div class="empty"><h3>${escapeHTML(title)}</h3>${body ? `<p>${escapeHTML(body)}</p>` : ""}</div>`;
}

function taskTable(tasks) {
  const rows = tasks.map((task) => `
    <tr>
      <td><button class="task-link" type="button" data-task="${task.id}">${escapeHTML(task.title)}</button>
        <span class="minor">№${task.id} · ${escapeHTML(task.from_department)}</span></td>
      <td>${escapeHTML(task.to_department)}<span class="minor">${escapeHTML(task.assignee || "Не назначен")}</span></td>
      <td><span class="status-pill ${["on_review", "done"].includes(task.status) ? "accent" : ""}">${statuses[task.status]}</span></td>
      <td class="priority">${priorities[task.priority]}</td>
      <td>${date(task.deadline)}</td>
    </tr>`).join("");
  return `<table><thead><tr><th>Задача</th><th>Отдел / исполнитель</th><th>Статус</th><th>Приоритет</th><th>Срок</th></tr></thead><tbody>${rows}</tbody></table>`;
}

function notificationList(items) {
  return items.map((item) => `
    <article class="list-item">
      <div><h3>${escapeHTML(item.text)}</h3>
        <p class="minor">${escapeHTML(item.department)}${item.recipient ? ` · ${escapeHTML(item.recipient)}` : ""} · ${date(item.created_at)}</p></div>
      ${item.is_read
        ? '<span class="status-pill">Прочитано</span>'
        : `<button type="button" class="quiet" data-read="${item.id}">Прочитано</button>`}
    </article>`).join("");
}

function auditList(items) {
  return items.map((item) => `
    <article class="list-item">
      <div>
        <h3>${actions[item.action]} · задача №${item.task_id}</h3>
        <p class="minor">${escapeHTML(item.actor)} · ${date(item.timestamp)}</p>
        <details><summary>Посмотреть изменения</summary><pre>${escapeHTML(
          JSON.stringify({до: item.old_value, после: item.new_value}, null, 2)
        )}</pre></details>
      </div>
    </article>`).join("");
}

async function load() {
  const generation = ++state.generation;
  const view = state.view;
  const params = new URLSearchParams(Object.entries(formValues(filters)).filter(([, value]) => value));
  find("#result-count").textContent = "";
  results.innerHTML = empty("Загрузка…");
  if (view === "tasks") taskMetrics();
  try {
    const url = views[view].url;
    const items = await api(params.size ? `${url}?${params}` : url);
    const allTasks = view === "tasks" && params.size ? await api("/tasks") : items;
    if (generation !== state.generation) return;
    find("#result-count").textContent = `Записей: ${items.length}`;
    if (view === "tasks") taskMetrics(allTasks);
    const renderers = {tasks: taskTable, notifications: notificationList, audit: auditList};
    results.innerHTML = items.length ? renderers[view](items) : empty(
      params.size ? "По этим фильтрам ничего не найдено" : "Пока нет записей",
      view === "tasks" && !params.size ? "Создайте задачу и назначьте отдел." : ""
    );
  } catch (error) {
    if (generation === state.generation) results.innerHTML = empty("Не удалось загрузить список", error.message);
  }
}

function taskFields(task = {}) {
  const description = `<textarea name="description" maxlength="5000">${escapeHTML(task.description)}</textarea>`;
  return field("Название", input("title", task.title, 'required maxlength="200"'), true)
    + field("Описание", description, true)
    + field("Приоритет", select("priority", priorities, task.priority || "medium"))
    + field("Срок", input("deadline", dateInput(task.deadline), 'type="datetime-local"'))
    + field("Исполнитель", input("assignee", task.assignee, 'maxlength="120"'));
}

function actorField() {
  return field("Ваше имя", input("actor", "", 'required maxlength="120"'));
}

function actionsFor(label) {
  return `<div class="form-actions"><button class="primary" type="submit">${label}</button></div>`;
}

function form(kind, fields, label) {
  return `<form data-kind="${kind}"><div class="form-grid">${fields}</div>${actionsFor(label)}</form>`;
}

function showDialog(title, body) {
  say(find("#dialog-error"));
  find("#dialog-title").textContent = title;
  content.innerHTML = body;
  if (!dialog.open) dialog.showModal();
}

function showCreate() {
  showDialog("Новая задача", form("create", taskFields()
    + field("Отдел-инициатор", input("from_department", "", 'required maxlength="120"'))
    + field("Отдел-исполнитель", input("to_department", "", 'required maxlength="120"'))
    + field("Автор", input("author", "", 'required maxlength="120"')), "Создать задачу"));
}

function section(title, body) {
  return `<details class="detail-section"><summary>${title}</summary>${body}</details>`;
}

function detailDialog(task, comments) {
  const available = transitions[task.status];
  const statusFields = field("Новый статус", select("status",
    Object.fromEntries(available.map((status) => [status, statuses[status]]))))
    + actorField() + field("Комментарий при отклонении",
      '<textarea name="comment" maxlength="2000"></textarea>', true);
  const transferFields = field("Новый отдел", input("to_department", "", 'required maxlength="120"')) + actorField();
  const commentFields = field("Комментарий", '<textarea name="text" required maxlength="2000"></textarea>', true) + actorField();
  const commentList = comments.map((comment) => `
    <div class="comment"><strong>${escapeHTML(comment.author)}</strong> <span class="status-pill">${date(comment.created_at)}</span>
      <p>${escapeHTML(comment.text)}</p></div>`).join("");
  showDialog(`№${task.id} · ${task.title}`, `<div data-current-task="${task.id}">
    <p class="task-description">${escapeHTML(task.description)}</p>
    <div class="task-meta">
      <span class="status-pill accent">${statuses[task.status]}</span>
      <span>${escapeHTML(task.from_department)} → ${escapeHTML(task.to_department)}</span>
      <span>Срок: ${date(task.deadline)}</span>
    </div>
    <p class="minor">Автор: ${escapeHTML(task.author)} · Исполнитель: ${escapeHTML(task.assignee || "Не назначен")}</p>
    ${section("Изменить задачу", form("edit", taskFields(task) + actorField(), "Сохранить"))}
    ${available.length ? section("Сменить статус", form("status", statusFields, "Обновить статус")) : ""}
    ${available.length ? section("Передать в другой отдел", form("transfer", transferFields, "Передать")) : ""}
    ${section(`Комментарии (${comments.length})`, commentList + form("comment", commentFields, "Добавить комментарий"))}
  </div>`);
}

async function openTask(id, keep = "") {
  const [task, comments] = await Promise.all([api(`/tasks/${id}`), api(`/tasks/${id}/comments`)]);
  detailDialog(task, comments);
  if (keep) content.querySelector(`[data-kind="${keep}"]`)?.closest("details")?.setAttribute("open", "");
}

filters.addEventListener("submit", (event) => {
  event.preventDefault();
  say(report);
  load();
});
filters.addEventListener("reset", () => { say(report); setTimeout(load, 0); });
find("#create-button").addEventListener("click", showCreate);
document.querySelectorAll("[data-view]").forEach((button) => {
  button.addEventListener("click", () => setView(button.dataset.view));
});

results.addEventListener("click", async (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  say(report);
  button.disabled = true;
  try {
    if (button.dataset.task) await openTask(button.dataset.task);
    if (button.dataset.read) {
      await api(`/workspace/notifications/${button.dataset.read}/read`, "POST");
      await load();
    }
  } catch (error) {
    say(report, error.message);
  } finally {
    button.disabled = false;
  }
});

content.addEventListener("submit", async (event) => {
  event.preventDefault();
  const kind = event.target.dataset.kind;
  if (!kind) return;
  const values = formValues(event.target);
  const id = content.querySelector("[data-current-task]")?.dataset.currentTask;
  const routes = {
    create: ["/tasks", "POST", "Задача создана"],
    edit: [`/tasks/${id}`, "PATCH", "Задача обновлена"],
    status: [`/tasks/${id}/status`, "PATCH", "Статус обновлён"],
    transfer: [`/tasks/${id}/transfer`, "POST", "Задача передана"],
    comment: [`/tasks/${id}/comments`, "POST", "Комментарий добавлен"],
  };
  if ("deadline" in values) values.deadline = values.deadline ? new Date(values.deadline).toISOString() : null;
  if ("assignee" in values) values.assignee ||= null;
  if ("comment" in values) values.comment ||= null;
  const [url, method, message] = routes[kind];
  const button = event.submitter || event.target.querySelector('button[type="submit"]');
  button.disabled = true;
  say(find("#dialog-error"));
  try {
    await api(url, method, values);
    if (kind === "create") dialog.close();
    else await openTask(id, kind);
    say(report, message);
    await load();
  } catch (error) {
    say(find("#dialog-error"), error.message);
  } finally {
    button.disabled = false;
  }
});

setView("tasks");
