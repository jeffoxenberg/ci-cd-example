const API = "/api/todos";

const listEl = document.getElementById("list");
const emptyEl = document.getElementById("empty");
const countEl = document.getElementById("count");
const formEl = document.getElementById("add-form");
const inputEl = document.getElementById("new-todo");

let todos = [];

async function request(method, url, body) {
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw new Error(`${method} ${url} -> ${res.status}`);
  return res.json();
}

async function load() {
  const data = await request("GET", API);
  todos = data.todos;
  render();
}

function render() {
  listEl.replaceChildren(...todos.map(itemEl));
  const remaining = todos.filter((t) => !t.done).length;
  countEl.textContent = todos.length ? `${remaining} left / ${todos.length}` : "";
  emptyEl.classList.toggle("hidden", todos.length > 0);
}

function itemEl(todo) {
  const li = document.createElement("li");
  li.className = "item" + (todo.done ? " done" : "");

  const box = document.createElement("input");
  box.type = "checkbox";
  box.checked = todo.done;
  box.setAttribute("aria-label", "Mark done");
  box.addEventListener("change", async () => {
    await request("PATCH", `${API}/${todo.id}`, { done: box.checked });
    await load();
  });

  const label = document.createElement("label");
  label.textContent = todo.text;

  const remove = document.createElement("button");
  remove.className = "remove";
  remove.textContent = "\u00d7";
  remove.setAttribute("aria-label", "Delete");
  remove.addEventListener("click", async () => {
    li.style.opacity = "0.4";
    await request("DELETE", `${API}/${todo.id}`);
    await load();
  });

  li.append(box, label, remove);
  return li;
}

formEl.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = inputEl.value.trim();
  if (!text) return;
  inputEl.value = "";
  await request("POST", API, { text });
  await load();
});

load().catch((err) => {
  emptyEl.textContent = "Could not load todos. " + err.message;
});
