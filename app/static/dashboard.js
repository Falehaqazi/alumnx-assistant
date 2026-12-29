// The dashboard: one request for all the numbers, then plain bars and tables.
const $ = (id) => document.getElementById(id);

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

const count = (n) => n.toLocaleString();
const money = (usd) => (usd === 0 ? "$0" : usd >= 1 ? "$" + usd.toFixed(2) : usd >= 0.01 ? "$" + usd.toFixed(3) : "$" + usd.toFixed(5));
const percent = (share) => Math.round(share * 100) + "%";
const day = (iso) => new Date(iso).toLocaleDateString([], { day: "numeric", month: "short" });
const time = (iso) => new Date(iso).toLocaleString([], { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

function tip(node, text) {
  const tipBox = $("tip");
  node.onmousemove = (event) => {
    tipBox.textContent = text;
    tipBox.hidden = false;
    tipBox.style.left = Math.min(event.clientX + 14, innerWidth - tipBox.offsetWidth - 8) + "px";
    tipBox.style.top = event.clientY + 16 + "px";
  };
  node.onmouseleave = () => (tipBox.hidden = true);
}

function tile(label, value, extra) {
  const box = el("div", "tile");
  box.append(el("p", "", label), el("b", "", value), el("span", "", extra));
  return box;
}

function bars(target, rows, kind = "") {
  target.replaceChildren();
  const total = rows.reduce((sum, [, n]) => sum + n, 0);
  if (!total) return target.append(el("p", "empty", "Nothing yet."));
  const largest = Math.max(...rows.map(([, n]) => n));
  for (const [name, n] of rows) {
    const row = el("div", `bar ${kind}`), track = el("div", "track"), fill = el("div", "fill");
    fill.style.width = `calc(${(n / largest) * 100}% - ${(n / largest) * 40}px)`;
    if (n) track.append(fill);
    track.append(el("span", "value", count(n)));
    row.append(el("span", "name", name), track);
    tip(row, `${name}: ${count(n)} of ${count(total)}, ${percent(n / total)}`);
    target.append(row);
  }
}

function columns(target, days) {
  target.replaceChildren();
  if (!days.length) return target.append(el("p", "empty", "Nothing yet."));
  const largest = Math.max(...days.map((d) => d.cost_usd)) || 1;
  const chart = el("div", "columns"), dates = el("div", "dates");
  days.forEach((d, i) => {
    const slot = el("div", "slot"), fill = el("div", "fill");
    fill.style.height = (d.cost_usd / largest) * 85 + "%";
    if (d.cost_usd === largest || i === days.length - 1) slot.append(el("span", "value", money(d.cost_usd)));
    slot.append(fill);
    tip(slot, `${day(d.day)}: ${money(d.cost_usd)} for ${count(d.questions)} replies`);
    chart.append(slot);
    dates.append(el("span", "", day(d.day)));
  });
  target.append(chart, dates);
}

function table(target, headings, rows, emptyText) {
  target.replaceChildren();
  if (!rows.length) {
    target.insertRow().append(el("td", "empty", emptyText));
    return;
  }
  const head = target.createTHead().insertRow();
  headings.forEach(([name, kind]) => {
    const th = el("th", kind, name);
    th.scope = "col";
    head.append(th);
  });
  const body = target.createTBody();
  for (const row of rows) {
    const tr = body.insertRow();
    row.forEach((value, i) => (value instanceof Node ? tr.insertCell().append(value) : tr.append(el("td", headings[i][1], value))));
  }
}

const tokenHeadings = [["Tokens in", "number"], ["Tokens out", "number"], ["Cost", "number"]];
const tokenCells = (x) => [count(x.input_tokens), count(x.output_tokens), money(x.cost_usd)];

function questionTable(chat) {
  const inner = el("table");
  const rows = [];
  chat.questions.forEach((q, i) => {
    rows.push([`${i + 1}. ${q.type}`, q.answered === false ? "No" : "Yes", q.feedback || "Not given", ...tokenCells(q)]);
    q.stages.forEach((s) => rows.push([`    ${s.stage}`, "", "", ...tokenCells(s)]));
  });
  table(inner, [["Question type and steps", ""], ["Answered", ""], ["Human provided", ""], ...tokenHeadings], rows, "No replies yet.");
  inner.querySelectorAll("td:first-child").forEach((td) => { if (td.textContent.startsWith("    ")) { td.style.paddingLeft = "22px"; td.style.color = "var(--soft)"; } });
  return inner;
}

function conversations(chats) {
  const target = $("conversations");
  table(target, [["Started", ""], ["Mostly about", ""], ["Questions", "number"], ["Human provided", ""], ["AI evaluated", ""], ["Why the AI thinks so", ""], ...tokenHeadings],
    chats.map((c) => {
      const button = el("button", "row-button", time(c.started));
      button.setAttribute("aria-expanded", "false");
      return [button, c.main_type || "", count(c.questions.length), c.human_feedback || "Not given", c.ai_mood || "Not judged", c.ai_mood_reason || "", ...tokenCells(c)];
    }), "No conversations yet.");
  [...(target.tBodies[0]?.rows || [])].forEach((row, i) => {
    if (!chats.length) return;
    row.className = "open-me";
    row.onclick = () => {
      const button = row.querySelector("button"), open = button.getAttribute("aria-expanded") === "true";
      button.setAttribute("aria-expanded", String(!open));
      if (open) return row.nextSibling.remove();
      const detail = el("tr", "detail"), cell = el("td");
      cell.colSpan = 9;
      cell.append(questionTable(chats[i]));
      detail.append(cell);
      row.after(detail);
    };
  });
}

async function load() {
  const reply = await fetch("/api/analytics");
  if (!reply.ok) return ($("updated").textContent = "The numbers didn't load. Press Refresh to try again.");
  const d = await reply.json(), t = d.totals;
  $("updated").textContent = "Updated " + new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  $("totals").replaceChildren(
    tile("Conversations", count(t.conversations), "all time"),
    tile("Questions", count(t.questions), "greetings not counted"),
    tile("Answered", t.answered_share === null ? "None yet" : percent(t.answered_share), "the rest got “I don't have that”"),
    tile("Tokens", count(t.input_tokens + t.output_tokens), `${count(t.input_tokens)} in, ${count(t.output_tokens)} out`),
    tile("Estimated cost", money(t.cost_usd), `${money(t.cost_per_question)} per reply`),
  );
  bars($("types"), d.question_types);
  bars($("human"), d.human_feedback);
  bars($("ai"), d.ai_mood, "ai");
  const a = d.agreement;
  $("agreement").textContent = a.chats_with_both
    ? `In ${a.chats_with_both} ${a.chats_with_both === 1 ? "chat" : "chats"} with both, the AI agreed with the person in ${a.same}.`
    : "The two sources are counted separately and never added together.";
  $("price").textContent = d.prices ? `${d.model}: $${d.prices[0].toFixed(2)} in and $${d.prices[1].toFixed(2)} out per 1 million tokens` : d.model;
  columns($("days"), d.days);
  table($("stages"), [["Step", ""], ["Calls", "number"], ...tokenHeadings], d.stages.map((s) => [s.stage, count(s.calls), ...tokenCells(s)]), "No model calls yet.");
  conversations(d.conversations);
  table($("unanswered"), [["Question", ""], ["Type", ""], ["Asked", ""]], d.unanswered.map((u) => [u.question, u.type, time(u.when)]), "None. Every question had an answer.");
}

$("refresh").onclick = load;
load();
