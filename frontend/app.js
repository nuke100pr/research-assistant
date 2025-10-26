const $ = (s) => document.querySelector(s);
function el(tag, text, attrs = {}) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  Object.assign(node, attrs);
  return node;
}
for (const id of document.querySelectorAll(".identity"))
  id.append($("#logo").content.cloneNode(true));
for (let i = 0; i < 65; i++) {
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute(
    "d",
    "M -10 " +
      (86 + i * 3.4) +
      " C 173 " +
      (70 + i * 4.4) +
      " 224 " +
      (267 + i * 1.35) +
      " 360 " +
      (274 + i * 1.55) +
      " C 470 " +
      (225 + i * 2.9) +
      " 544 " +
      (160 + i * 3.4) +
      " 738 " +
      (190 + i * 2.2) +
      " L738 420 L-10 420 Z",
  );
  path.setAttribute("stroke", "#b6ccac");
  path.setAttribute("fill", "#173f35");
  $("#land").append(path);
}
let register = false,
  w = "",
  cid = "",
  timer,
  notice,
  ready = false,
  busy = false;
const selected = new Set();
function error(message) {
  clearTimeout(notice);
  $("#alert").textContent = message;
  $("#alert").hidden = false;
  notice = setTimeout(() => ($("#alert").hidden = true), 6500);
}
window.addEventListener("unhandledrejection", (e) => error(e.reason.message));
async function api(path, method = "GET", body) {
  const form = body instanceof FormData;
  const r = await fetch(path, {
    method,
    headers: {
      "X-Folio": "1",
      ...(!form && body ? { "Content-Type": "application/json" } : {}),
    },
    body: form ? body : JSON.stringify(body),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    if (r.status === 401 && path != "/auth/login") {
      clearTimeout(timer);
      $("#desk").hidden = true;
      $("#gate").hidden = false;
    }
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Check the fields and try again.",
    );
  }
  return data;
}
$("#toggle").onclick = () => {
  register = !register;
  $("#title").textContent = register ? "Create an account" : "Welcome back";
  $("#subtitle").textContent = register
    ? "Start your private research library."
    : "Sign in to your private research workspace.";
  $("#submit").textContent = register ? "Create account →" : "Sign in →";
  $("#switch span").textContent = register
    ? "Already registered?"
    : "New to Folio?";
  $("#toggle").textContent = register ? "Sign in" : "Create an account";
  $("#auth input[type=password]").autocomplete = register
    ? "new-password"
    : "current-password";
};
$("#auth").onsubmit = async (e) => {
  e.preventDefault();
  $("#submit").disabled = true;
  try {
    await api(
      register ? "/auth/register" : "/auth/login",
      "POST",
      Object.fromEntries(new FormData(e.target)),
    );
    location.reload();
  } finally {
    $("#submit").disabled = false;
  }
};
$("#logout").onclick = async () => {
  await api("/auth/logout", "POST");
  location.reload();
};
async function enter(id) {
  const spaces = await api("/workspaces");
  $("#spaces").replaceChildren(
    ...spaces.map((x) => el("option", x.name, { value: x.id })),
  );
  w = id || spaces[0]?.id || "";
  $("#spaces").value = w;
  selected.clear();
  ready = false;
  $("#ask button").disabled = true;
  $("#cloud").checked = false;
  $("#mode").textContent = "Local excerpts";
  clearTimeout(timer);
  $("#remove").disabled = $("#new").disabled = $("#file").disabled = !w;
  $("#files").replaceChildren();
  $("#threads").replaceChildren();
  $("#count").textContent = "";
  await openThread();
  if (w) await Promise.all([files(), threads()]);
}
$("#add").onclick = async () => {
  const name = prompt("Workspace name")?.trim();
  if (name) await enter((await api("/workspaces", "POST", { name })).id);
};
$("#spaces").onchange = (e) => enter(e.target.value);
$("#remove").onclick = async () => {
  if (
    confirm("Permanently delete this workspace, its files and conversations?")
  ) {
    await api("/workspaces/" + w, "DELETE");
    await enter();
  }
};
$("#menu").onclick = () => $("#desk").classList.toggle("expanded");
$("#file").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const form = new FormData();
  form.append("file", file);
  e.target.value = "";
  if (file.size > 10000000) return error("Select a file up to 10 MB.");
  await api("/documents/upload?workspace=" + w, "POST", form);
  await files();
};
async function files() {
  clearTimeout(timer);
  const key = w,
    docs = await api("/documents?workspace=" + key);
  if (key !== w) return;
  $("#count").textContent = docs.length;
  ready = docs.some((x) => x.status === "ready");
  $("#ask button").disabled = busy || !ready;
  $("#ask textarea").placeholder = ready
    ? "Ask a question about your sources…"
    : docs.some((x) => ["indexing", "pending"].includes(x.status))
      ? "Indexing your sources…"
      : "Add a source to start asking questions";
  $("#files").replaceChildren(
    ...docs.map((d) => {
      const item = el("div"),
        box = el("input", undefined, {
          type: "checkbox",
          disabled: d.status !== "ready",
          checked: selected.has(d.id),
        });
      box.onchange = () =>
        box.checked ? selected.add(d.id) : selected.delete(d.id);
      const label = el("label");
      label.append(box, document.createTextNode(" " + d.name));
      const del = el("button", "Remove");
      del.onclick = async () => {
        if (confirm("Delete this file and the answers citing it?")) {
          await api("/documents/" + d.id, "DELETE");
          selected.delete(d.id);
          await files();
          await openThread(cid, $("#thread").textContent);
        }
      };
      item.append(
        label,
        el("small", d.error || d.status),
        el("a", "Original", { href: "/documents/" + d.id }),
        del,
      );
      return item;
    }),
  );
  if (docs.some((x) => ["pending", "indexing"].includes(x.status)))
    timer = setTimeout(files, 1250);
}
async function threads() {
  const key = w,
    items = await api("/conversations?workspace=" + key);
  if (w !== key) return;
  $("#threads").replaceChildren(
    ...items.map((t) =>
      el("button", t.name, {
        className: t.id === cid ? "active" : "",
        onclick: async () => {
          await openThread(t.id, t.name);
          await threads();
        },
      }),
    ),
  );
}
async function openThread(id = "", name = "New conversation") {
  cid = id;
  $("#desk").classList.remove("expanded");
  $("#thread").textContent = name;
  $("#rename").hidden = $("#delete").hidden = !cid;
  $("#ask").hidden = !w;
  $("#ask textarea").value = "";
  const reader = $("#reading");
  reader.replaceChildren();
  if (!id) {
    const intro = el("div", undefined, { className: "intro" });
    intro.append(
      $(".identity svg").cloneNode(true),
      el("h2", w ? "What are you studying?" : "Create a workspace"),
      el(
        "p",
        w
          ? "Add a source, then ask a question. Each excerpt links to its original passage."
          : "Use the + button in your library to get started.",
      ),
    );
    for (const q of [
      "What are the key findings?",
      "How was the study conducted?",
      "What limitations are reported?",
    ]) {
      if (w)
        intro.append(
          el("button", q, {
            onclick: () => {
              $("#ask textarea").value = q;
              $("#ask textarea").focus();
            },
          }),
        );
    }
    reader.append(intro);
  } else {
    const messages = await api("/conversations/" + id);
    if (cid !== id) return;
    reader.replaceChildren(...messages.map(turn));
    if (!messages.length)
      reader.append(el("p", "This conversation has no remaining answers."));
    reader.scrollTop = reader.scrollHeight;
  }
}
function turn(x) {
  const article = el("article");
  article.append(el("h3", x.question), el("small", x.model), el("p", x.answer));
  x.sources.forEach((s, i) => {
    const detail = el("details");
    detail.append(
      el(
        "summary",
        "[" + (i + 1) + "] " + s.name + (s.page ? " · Page " + s.page : ""),
      ),
      el("p", s.passage),
      el("a", "Download original", { href: "/documents/" + s.document }),
    );
    article.append(detail);
  });
  return article;
}
$("#new").onclick = () => {
  openThread();
  threads();
};
$("#rename").onclick = async () => {
  const name = prompt("Conversation name", $("#thread").textContent)?.trim();
  if (name) {
    await api("/conversations/" + cid, "PATCH", { name });
    $("#thread").textContent = name;
    await threads();
  }
};
$("#delete").onclick = async () => {
  if (confirm("Delete this conversation?")) {
    await api("/conversations/" + cid, "DELETE");
    await openThread();
    await threads();
  }
};
$("#cloud").onchange = (e) =>
  ($("#mode").textContent = e.target.checked
    ? "OpenAI · quote selection"
    : "Local excerpts");
$("#ask textarea").onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $("#ask").requestSubmit();
  }
};
$("#ask").onsubmit = async (e) => {
  e.preventDefault();
  if (busy) return;
  const button = $("#ask button"),
    question = $("#ask textarea").value,
    key = w,
    thread = cid;
  button.disabled = busy = true;
  button.textContent = "Reading…";
  try {
    const result = await api("/chat", "POST", {
      workspace: w,
      conversation: cid || null,
      documents: [...selected],
      question,
      cloud: $("#cloud").checked,
    });
    if (key === w && thread === cid)
      await openThread(
        result.conversation,
        cid ? $("#thread").textContent : question.slice(0, 70),
      );
    if (key === w) await threads();
  } finally {
    busy = false;
    button.disabled = !ready;
    button.textContent = "Ask ↑";
  }
};
const user = await api("/auth/me").catch(() => null);
if (user) {
  $("#gate").hidden = true;
  $("#desk").hidden = false;
  $("#email").textContent = user.email;
  $("#consent").hidden = !user.cloud;
  await enter();
} else $("#gate").hidden = false;
