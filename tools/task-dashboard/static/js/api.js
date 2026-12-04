// Reads /api/tasks, one task's /api/tasks/<repo>/<id> and its docs. The server only answers GET; nothing here writes.

async function get(url, as = "json") {
  const resp = await fetch(url, {cache: "no-store"});
  if (!resp.ok) {
    const err = new Error(resp.status === 404 ? "not found" : `HTTP ${resp.status}`);
    err.status = resp.status;
    throw err;
  }
  return resp[as]();
}

// full: the server forgets every task it kept and reads them from their files (a full refresh).
const flag = full => full ? "?full=1" : "";

export const fetchTasks = ({full = false} = {}) => get(`/api/tasks${flag(full)}`);

// task is "<repo>/<id>", as the page's hash holds it.
function taskUrl(task) {
  const [repo, ...id] = task.split("/");
  return `/api/tasks/${encodeURIComponent(repo)}/${encodeURIComponent(id.join("/"))}`;
}

export const fetchTask = (task, {full = false} = {}) => get(`${taskUrl(task)}${flag(full)}`);

// One Markdown file the task lists, as text; path is relative to the task folder, with "/".
export const fetchDoc = (task, path) =>
  get(`${taskUrl(task)}/docs/${path.split("/").map(encodeURIComponent).join("/")}`, "text");
