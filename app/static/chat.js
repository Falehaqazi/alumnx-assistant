// The chat screen. Messages are always added as text, never as HTML, so a message can't run code.
const $ = (id) => document.getElementById(id);
let chatId = localStorage.getItem("chat") || "";
let busy = false;

const SUGGESTIONS = ["What programs do you offer?", "How much is the AI FDE Accelerator?", "What is an FDE?", "Find jobs for my resume"];

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function api(path, options = {}) {
  let reply;
  try {
    reply = await fetch(path, options);
  } catch {
    throw new Error("I can't reach the server. Check your connection and try again.");
  }
  const data = await reply.json().catch(() => ({}));
  if (!reply.ok) {
    const error = new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Please try again.");
    error.status = reply.status;
    throw error;
  }
  return data;
}

const money = (usd) => "$" + (usd >= 0.01 ? usd.toFixed(3) : usd.toFixed(5));
const asDate = (iso) => (iso ? new Date(iso.endsWith("Z") ? iso : iso + "Z") : new Date());
const clock = (iso) => asDate(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

// ---- Drawing messages ----

// Handles **bold**, web links, emails and lists. Everything else stays plain text.
function addInline(parent, text) {
  const pattern = /\*\*(.+?)\*\*|(https?:\/\/[^\s)]+)|([\w.+-]+@[\w-]+\.[\w.-]*\w)|\b((?:www\.)?(?:alumnx|linkedin)\.com(?:\/[\w\-/]*)?)/g;
  let last = 0;
  for (const match of text.matchAll(pattern)) {
    parent.append(text.slice(last, match.index));
    const [whole, bold, link, email, site] = match;
    if (bold) {
      const strong = el("strong");
      addInline(strong, bold);
      parent.append(strong);
    } else {
      const a = el("a", "", whole);
      a.href = link || (email ? "mailto:" + email : "https://" + site);
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      parent.append(a);
    }
    last = match.index + whole.length;
  }
  parent.append(text.slice(last));
}

function addText(parent, text) {
  let list = null;
  for (const line of text.split("\n")) {
    const item = line.match(/^\s*(?:[-*•]|(\d+)[.)])\s+(.*)/);
    if (item) {
      const kind = item[1] ? "OL" : "UL";
      if (!list || list.tagName !== kind) parent.append((list = el(kind.toLowerCase())));
      const li = el("li");
      addInline(li, item[2]);
      list.append(li);
    } else {
      list = null;
      if (line.trim()) {
        const p = el("p");
        addInline(p, line);
        parent.append(p);
      }
    }
  }
}

function jobCard(job, number) {
  const card = el("div", "job");
  card.append(el("h3", "", `${number}. ${job.title}`));
  card.append(el("div", "place", [job.company, job.location].filter(Boolean).join(" · ")));
  card.append(el("p", "why", job.reason));
  const row = el("div", "row");
  if (/^https?:\/\//.test(job.link)) {
    const a = el("a", "", "View job");
    a.href = job.link;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    row.append(a);
  } else {
    row.append(el("span", "fit", "The portal gave no link"));
  }
  if (job.score !== null) row.append(el("span", "fit", `${job.fit} · ${job.score}/100`));
  card.append(row);
  return card;
}

function feedbackRow(message) {
  const row = el("div", "rate");
  row.setAttribute("role", "group");
  row.setAttribute("aria-label", "Rate this answer");
  for (const [face, rating] of [["🙂", "Happy"], ["😐", "Neutral"], ["🙁", "Not happy"]]) {
    const button = el("button", "", `${face} ${rating}`);
    button.setAttribute("aria-pressed", String(message.feedback === rating));
    button.onclick = async () => {
      try {
        await api("/api/feedback", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message_id: message.id, rating }),
        });
        for (const other of row.children) other.setAttribute("aria-pressed", String(other === button));
      } catch (error) { showNotice(error.message); }
    };
    row.append(button);
  }
  return row;
}

function costTable(usage) {
  const table = el("table", "stages");
  const head = table.insertRow();
  for (const name of ["Step", "Tokens in", "Tokens out", "Cost"]) head.append(el("th", "", name));
  for (const u of usage) {
    const row = table.insertRow();
    for (const value of [u.stage, u.input_tokens.toLocaleString(), u.output_tokens.toLocaleString(), money(u.cost_usd)]) row.append(el("td", "", value));
  }
  return table;
}

function drawMessage(message) {
  const bubble = el("div", `bubble ${message.role}`);
  addText(bubble, message.text);
  const extra = message.extra || {}, usage = message.usage || [];
  (extra.jobs || []).forEach((job, i) => bubble.append(jobCard(job, i + 1)));
  if (message.id && message.role === "assistant") bubble.append(feedbackRow(message));

  const meta = el("div", "meta");
  if (extra.sources?.length) meta.append(el("span", "sources", "From: " + extra.sources.join(", ")));
  if (usage.length) {
    const tokens = usage.reduce((sum, u) => sum + u.input_tokens + u.output_tokens, 0);
    const cost = usage.reduce((sum, u) => sum + u.cost_usd, 0);
    const button = el("button", "cost", `${tokens.toLocaleString()} tokens · ${money(cost)}`);
    const table = costTable(usage);
    table.hidden = true;
    button.setAttribute("aria-expanded", "false");
    button.onclick = () => {
      table.hidden = !table.hidden;
      button.setAttribute("aria-expanded", String(!table.hidden));
    };
    meta.append(button);
    bubble.append(table);
  }
  meta.append(el("span", "", clock(message.created_at)));
  if (message.role === "user") {
    meta.insertAdjacentHTML("beforeend", '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 13l4 4L15 7M11 16l1 1L22 7"/></svg>');
  }
  bubble.append(meta);
  $("messages").append(bubble);
  // Long replies start at their top, short ones sit at the bottom.
  bubble.scrollIntoView({ block: bubble.offsetHeight > $("messages").clientHeight ? "start" : "end" });
  return bubble;
}

function drawWelcome() {
  $("messages").replaceChildren();
  drawMessage({ role: "assistant", text: "Hi! I'm the Alumnx Assistant. Ask me about our programs, fees, schedule or the FDE Talent Hunt. You can also send your resume and I'll find jobs that fit it.\n\nPlease leave out private details." });
  const box = el("div", "suggestions");
  for (const text of SUGGESTIONS) {
    const button = el("button", "", text);
    button.onclick = () => (text.includes("resume") ? $("file").click() : send(text));
    box.append(button);
  }
  $("messages").append(box);
}

function showNotice(text) {
  $("notice").textContent = text;
  $("notice").hidden = !text;
}

// ---- Sending ----

async function wait(task) {
  if (busy) return;
  busy = true;
  $("send").disabled = $("attach").disabled = true;
  $("status").textContent = "typing…";
  const dots = el("div", "bubble assistant typing");
  dots.setAttribute("aria-label", "Typing");
  dots.append(el("i"), el("i"), el("i"));
  $("messages").append(dots);
  dots.scrollIntoView({ block: "end" });
  try {
    const reply = await task();
    dots.remove();
    openChat(reply.conversation_id);
    drawMessage(reply);
  } catch (error) {
    dots.remove();
    drawMessage({ role: "assistant", text: error.message });
  } finally {
    busy = false;
    $("send").disabled = $("attach").disabled = false;
    $("status").textContent = "online";
    loadChats();
  }
}

function send(text) {
  text = text.trim();
  if (!text || busy) return;
  document.querySelector(".suggestions")?.remove();
  drawMessage({ role: "user", text });
  wait(() => api("/api/chat", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, conversation_id: chatId || null }),
  }));
}

function sendResume(file) {
  if (!file || busy) return;
  document.querySelector(".suggestions")?.remove();
  drawMessage({ role: "user", text: `Resume: ${file.name}` });
  if (file.size > 5 * 1024 * 1024) {
    drawMessage({ role: "assistant", text: "That file is over 5 MB. Please send a smaller one." });
    return;
  }
  const form = new FormData();
  form.append("file", file);
  form.append("conversation_id", chatId);
  wait(() => api("/api/resume", { method: "POST", body: form }));
}

// ---- Chats ----

function openChat(id) {
  chatId = id;
  localStorage.setItem("chat", id);
}

async function loadChats() {
  const chats = await api("/api/conversations").catch(() => []);
  const list = $("chat-list");
  list.replaceChildren();
  if (!chats.length) list.append(el("p", "", "Your chats will show here."));
  for (const chat of chats) {
    const button = el("button", chat.id === chatId ? "open" : "");
    button.append(el("b", "", chat.title));
    button.append(el("span", "", asDate(chat.updated_at).toLocaleString([], { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })));
    button.onclick = () => { openChat(chat.id); $("app").classList.add("in-chat"); showChat(); };
    list.append(button);
  }
}

async function showChat() {
  if (!chatId) return drawWelcome();
  try {
    const messages = await api(`/api/conversations/${chatId}`);
    $("messages").replaceChildren();
    messages.forEach(drawMessage);
  } catch (error) {
    if (error.status !== 404) return showNotice(error.message);
    openChat("");
    drawWelcome();
  }
  loadChats();
}

// ---- Buttons ----

$("composer").onsubmit = (event) => { event.preventDefault(); if (!busy) { send($("text").value); $("text").value = ""; $("text").style.height = ""; } };
$("text").onkeydown = (event) => { if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); $("composer").requestSubmit(); } };
$("text").oninput = () => { $("text").style.height = ""; $("text").style.height = $("text").scrollHeight + 2 + "px"; };
$("attach").onclick = () => $("file").click();
$("file").onchange = () => { sendResume($("file").files[0]); $("file").value = ""; };
$("new-chat").onclick = () => { openChat(""); $("app").classList.add("in-chat"); drawWelcome(); loadChats(); $("text").focus(); };
$("show-chats").onclick = () => $("app").classList.remove("in-chat");
$("close-memory").onclick = () => $("memory").close();
$("open-memory").onclick = async () => {
  const memory = await api("/api/memory").catch(() => ({ facts: [], skills: [], roles: [] }));
  const box = $("memory-text");
  box.replaceChildren();
  const list = el("ul");
  memory.facts.forEach((fact) => list.append(el("li", "", fact)));
  if (memory.skills.length) list.append(el("li", "", "Skills from your resume: " + memory.skills.join(", ")));
  if (memory.roles.length) list.append(el("li", "", "Roles that suit you: " + memory.roles.join(", ")));
  box.append(list.children.length ? list : el("p", "", "Nothing about you yet."));
  $("memory").showModal();
};
$("forget").onclick = async () => {
  if ($("forget").dataset.sure !== "yes") {
    $("forget").dataset.sure = "yes";
    $("forget").textContent = "Press again to delete everything";
    return;
  }
  await api("/api/me", { method: "DELETE" });
  localStorage.removeItem("chat");
  location.reload();
};

// ---- Start ----

api("/health").then((h) => {
  if (!h.model_connected) showNotice("Test mode: the AI model isn't connected, so answers are lines copied from the document.");
}).catch(() => {});
$("app").classList.add("in-chat");
showChat();
loadChats();
