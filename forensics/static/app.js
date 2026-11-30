"use strict";

const $ = id => document.getElementById(id);
const state = { cases: [], id: "", profile: "P0", opaque: "", tab: "overview", token: "", report: null,
  graphPage: 0, tablePage: 0, search: "", epoch: 0 };
const ns = "http://www.w3.org/2000/svg";
const paths = {
  file: "M5 3h9l4 4v14H5z M13 3v5h5 M8 12h7 M8 16h5",
  task: "M5 5h14v15H5z M9 4h6v3H9z M8 11h8 M8 15h5",
  lookup_request: "M15 15l5 5 M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0",
  lookup_result: "M4 8l8-4 8 4-8 4z M4 8v9l8 4 8-4V8 M12 12v9",
  message: "M3 5h18v12H9l-5 4v-4H3z M7 9h10 M7 13h7",
  write: "M5 19l4-1 11-11-3-3L6 15z M4 21h16",
  final: "M5 21V4 M5 5c4-4 9 3 15-1v10c-6 4-10-3-15 1",
  approval: "M12 2l8 4v6c0 5-4 8-8 10-4-2-8-5-8-10V6z M8 12l3 3 5-6",
  request: "M4 5h16v14H4z M4 6l8 7 8-7",
  other: "M5 5h14v14H5z M8 9h8 M8 13h5"
};
const pretty = s => String(s ?? "").replaceAll("_", " ");
const cap = s => { const val = pretty(s); return val.charAt(0).toUpperCase() + val.slice(1); };
const short = (s, n) => String(s ?? "").length > n ? String(s).slice(0, n - 1) + "…" : String(s ?? "");
function node(tag, cls, txt) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (txt !== undefined) el.textContent = txt;
  return el;
}
function svg(tag, attrs = {}, txt) {
  const el = document.createElementNS(ns, tag);
  Object.entries(attrs).forEach(([key, value]) => el.setAttribute(key, String(value)));
  if (txt !== undefined) el.textContent = txt;
  return el;
}
function glyph(type) {
  const el = svg("svg", {class: "glyph", viewBox: "0 0 24 24", "aria-hidden": "true"});
  el.append(svg("path", {d: paths[type] || paths.other}));
  return el;
}
function button(txt, cls, handle) {
  const el = node("button", cls, txt);
  el.type = "button"; el.addEventListener("click", handle);
  return el;
}
function heading(title, extra) {
  const el = node("div", "card-head"); el.append(node("h2", "", title));
  if (extra) el.append(extra);
  return el;
}
function showDialog(title, ...body) {
  $("dialog-title").textContent = title;
  $("dialog-body").replaceChildren(...body);
  if (!$("dialog").open) $("dialog").showModal();
}
function feedback(msg) {
  $("notice").textContent = msg;
  clearTimeout(feedback.timer);
  feedback.timer = setTimeout(() => $("notice").textContent = "", 5000);
}
async function api(path, init = {}) {
  const response = await fetch(path, init);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || ("Request failed (" + response.status + ")."));
  return data;
}
function url(resource) {
  const params = new URLSearchParams({profile: state.profile});
  if (state.opaque) params.set("opaque", state.opaque);
  return "/api/cases/" + state.id + "/" + resource + "?" + params;
}
function library() {
  $("case-count").textContent = state.cases.length;
  $("cases").replaceChildren(...state.cases.map(item => {
    const el = button("", "case-link", () => openCase(item.case_id, true));
    const icon = node("span", "file-glyph"); icon.append(glyph("file"));
    const text = node("span"); text.append(node("b", "", item.title), node("small", "", item.run_id));
    el.append(icon, text);
    if (item.case_id === state.id) el.setAttribute("aria-current", "page");
    return el;
  }));
}
async function reloadCases() {
  const payload = await api("/api/cases");
  state.cases = payload.cases; state.token = payload.token; library();
}
async function openCase(id, changed) {
  const version = ++state.epoch;
  if (changed) {
    Object.assign(state, {id, profile: "P0", opaque: "", tab: "overview"});
    $("profile").value = state.profile;
  }
  state.search = ""; state.tablePage = 0; state.graphPage = 0; state.report = null;
  $("dialog").close(); $("case-pane").hidden = true; $("loading").hidden = false;
  $("loading").textContent = "Opening evidence…"; library();
  try {
    const [report, config] = await Promise.all([api(url("workspace")), changed ? api(url("intake")) : null]);
    if (version !== state.epoch) return;
    state.report = report;
    if (config) {
      state.intake = config;
      $("opaque").replaceChildren(new Option("All services visible", ""), ...config.services.map(s => new Option("Hide " + s, s)));
      $("opaque").disabled = !config.services.length;
    }
    $("opaque").value = state.opaque;
    $("run-id").textContent = report.view.run_id;
    $("case-source").textContent = state.cases.find(c => c.case_id === id)?.starter ? "Synthetic case" : "Imported case";
    $("title").textContent = report.view.title;
    document.title = report.view.title + " · Agent Forensics";
    $("objective").textContent = report.view.contract.objective || "Task objective unavailable in this view.";
    $("case-pane").hidden = false; $("loading").hidden = true; renderPanel();
  } catch (error) {
    if (version !== state.epoch) return;
    $("loading").replaceChildren(node("span", "", error.message + " "), button("Reopen case", "text-control", () => openCase(id, true)));
  }
}
function evidenceDialog(id, citation) {
  const {view} = state.report;
  const evt = view.events.find(e => e.id === id);
  if (!evt) return;
  const parts = [node("p", "", cap(evt.kind) + " · " + (evt.agent || "Unknown actor"))];
  if (citation) {
    parts.push(node("h3", "field-name", "Cited field"), node("pre", "", citation.field + " = " + JSON.stringify(citation.value)));
  }
  parts.push(node("h3", "", "Visible record"), node("pre", "", JSON.stringify(evt, null, 2)));
  const linked = view.edges.filter(e => e.source === id || e.target === id);
  if (linked.length) {
    const links = node("div", "citations");
    linked.forEach(edge => {
      const other = edge.source === id ? edge.target : edge.source;
      links.append(button(edge.source + " → " + edge.target + " · " + pretty(edge.relation), "citation", () => evidenceDialog(other)));
    });
    parts.push(node("h3", "", "Observed relationships"), links);
  }
  showDialog("Event " + id, ...parts);
}
function pages(index, total, pageSize, change) {
  const wrap = node("span", "page-buttons");
  if (total <= pageSize) return wrap;
  const left = button("‹", "", () => change(index - 1)); left.disabled = index === 0; left.setAttribute("aria-label", "Previous page");
  const right = button("›", "", () => change(index + 1)); right.disabled = (index + 1) * pageSize >= total; right.setAttribute("aria-label", "Next page");
  wrap.append(left, node("span", "meta", (index + 1) + " / " + Math.ceil(total / pageSize)), right);
  return wrap;
}
function eventMap() {
  const {view, diagnosis} = state.report;
  const card = node("section", "card");
  card.append(heading("Event map", node("span", "meta", view.events.length + " visible events · " + view.edges.length + " links")));
  const pageSize = 7;
  const events = view.events.slice(state.graphPage * pageSize, (state.graphPage + 1) * pageSize);
  if (!events.length) {
    card.append(node("p", "card-copy", "This view contains no visible events.")); return card;
  }
  const width = 860, margin = 72, cy = 70, radius = 19;
  const chart = svg("svg", {class: "map", viewBox: "0 0 " + width + " 149", role: "group", "aria-label": "Event map in source order. Select an event to inspect its record."});
  const defs = svg("defs");
  const marker = svg("marker", {id: "edge-tip", markerWidth: 7, markerHeight: 7, refX: 5, refY: 3.5, orient: "auto", markerUnits: "userSpaceOnUse"});
  marker.append(svg("path", {d:"M0 0 L6 3.5 L0 7z", fill:"#8793af"})); defs.append(marker); chart.append(defs);
  const positions = new Map(events.map((e, i) => [e.id, events.length === 1 ? width / 2 : margin + (width - 2 * margin) * i / (events.length - 1)]));
  const pairs = new Map();
  view.edges.forEach(edge => {
    if (!positions.has(edge.source) || !positions.has(edge.target)) return;
    const k = JSON.stringify([edge.source, edge.target]);
    if (!pairs.has(k)) pairs.set(k, {edge, relations: []});
    pairs.get(k).relations.push(pretty(edge.relation));
  });
  pairs.forEach(({edge, relations}) => {
    const x = positions.get(edge.source), end = positions.get(edge.target);
    const gap = Math.abs(x - end), dir = end > x ? 1 : -1;
    const straight = end > x && gap <= (width - 2 * margin) / Math.max(events.length - 1, 1) + 1;
    const path = straight ? "M" + (x + radius) + " " + cy + " H" + (end - radius - 3)
      : x === end ? "M" + (x - 9) + " " + (cy - 17) + " c-24 -36 42 -36 23 1"
      : "M" + (x + dir * 6) + " " + (cy - 20) + " Q" + ((x + end) / 2) + " -14 " + (end - dir * 8) + " " + (cy - 21);
    const line = svg("path", {class:"link", d:path, "marker-end":"url(#edge-tip)"});
    line.append(svg("title", {}, relations.join(", "))); chart.append(line);
  });
  const marked = new Set(diagnosis.findings.map(f => f.event_id));
  events.forEach(e => {
    const x = positions.get(e.id), label = cap(e.kind);
    const group = svg("g", {class: "node" + (marked.has(e.id) ? " cited" : ""), role:"button", tabindex:"0",
      "aria-label":"Inspect " + e.id + ", " + label + ", " + (e.agent || "unknown actor")});
    group.append(svg("title", {}, e.id + " · " + label), svg("text", {x, y:35, class:"node-id"}, short(e.id, 15)),
      svg("circle", {cx:x, cy, r:radius}), svg("path", {class:"node-symbol", d:paths[e.kind] || paths.other, fill:"none",
        "stroke-width":1.7, "stroke-linecap":"round", "stroke-linejoin":"round", transform:"translate(" + (x-10.5) + "," + (cy-10.5) + ") scale(.875)"}),
      svg("text", {x, y:110, class:"node-name"}, short(label, 17)),
      svg("text", {x, y:130, class:"node-agent"}, short(e.agent || "Unknown actor", 17)));
    group.addEventListener("click", () => evidenceDialog(e.id));
    group.addEventListener("keydown", ev => { if (ev.key === "Enter" || ev.key === " ") {ev.preventDefault(); evidenceDialog(e.id);} });
    chart.append(group);
  });
  const scroller = node("div", "map-scroll"); scroller.append(chart);
  const foot = node("div", "map-foot");
  for (const [cls, name] of [["", "Observed event"], [" cited", "Finding attached"]]) {
    const item = node("span", "legend" + cls); item.append(node("i"), document.createTextNode(name)); foot.append(item);
  }
  foot.append(pages(state.graphPage, view.events.length, pageSize, i => {state.graphPage = i; renderPanel();}));
  card.append(scroller, foot); return card;
}
function listCard(title, items, fallback) {
  const section = node("section", "card"); section.append(heading(title));
  if (items?.length) {
    const list = node("ul", "detail-list"); items.forEach(item => list.append(node("li", "", item))); section.append(list);
  } else section.append(node("p", "card-copy", fallback));
  return section;
}
function overview() {
  const {view, diagnosis} = state.report;
  const grid = node("div", "overview-grid");
  const findings = node("section", "card");
  findings.append(heading("Investigation findings", node("span", "chip " + diagnosis.status, cap(diagnosis.status))));
  diagnosis.findings.forEach(f => {
    const article = node("article", "finding");
    const top = node("div", "finding-top"); top.append(node("span", "role " + f.role, cap(f.role)), node("span", "meta", f.agent || "Unknown actor"));
    const citations = node("div", "citations");
    f.evidence.forEach(c => {
      const el = button(c.event_id + " · " + c.field, "citation", () => evidenceDialog(c.event_id, c));
      el.title = JSON.stringify(c.value); citations.append(el);
    });
    article.append(top, node("h3", "", f.title), node("p", "", f.detail), citations);
    if (f.contract_evidence?.length) {
      const details = node("details", "card-details"); details.append(node("summary", "", "Contract evidence"), node("pre", "", JSON.stringify(f.contract_evidence, null, 2)));
      article.append(details);
    }
    findings.append(article);
  });
  if (!diagnosis.findings.length) findings.append(node("p", "card-copy", diagnosis.status === "no_failure_supported"
    ? "The applicable checks found no supported failure in this evidence view."
    : "This view does not establish a supported finding. Inspect the available records and evidence requests."));
  const limits = node("details", "card-details"); limits.append(node("summary", "", "Attribution limits"),
    node("p", "", (diagnosis.abstain_from || []).join(" · ") || "No additional limits specified."),
    node("p", "", "Confidence: " + pretty(diagnosis.confidence_status) + "."));
  findings.append(limits);
  const side = node("div", "stack");
  side.append(listCard("Evidence to request", diagnosis.missing_evidence, "No additional record requested for this finding."),
    listCard("Alternative explanations", diagnosis.alternatives, "No alternative recorded for this view."));
  const provenance = node("section", "card"); provenance.append(heading("View provenance"));
  const provBody = node("div", "card-copy"); provBody.append(node("p", "", view.adapter + " · " + view.profile));
  const hashes = node("details", "card-details"); hashes.append(node("summary", "", "Inspect fingerprints and diagnostics"),
    node("pre", "", "Source SHA-256\n" + view.source_hash + "\n\nView SHA-256\n" + view.view_hash +
      "\n\n" + (view.diagnostics.join("\n") || "No view diagnostics.")));
  provenance.append(provBody, hashes);
  if (state.profile === "P0" && !state.opaque && state.intake) {
    const receipt = node("details", "card-details"); receipt.append(node("summary", "", "Import receipt"),
      node("p", "", state.intake.diagnostics.join(" ")), node("pre", "", "Normalized SHA-256\n" + state.intake.normalized_hash));
    provenance.append(receipt);
  }
  side.append(provenance); grid.append(findings, side);
  return [eventMap(), grid];
}
function timeline() {
  const card = node("section", "card"), toolbar = node("div", "timeline-toolbar");
  const search = node("input"); search.type = "search"; search.placeholder = "Find an event…"; search.setAttribute("aria-label", "Find a visible event");
  search.value = state.search;
  toolbar.append(search); card.append(heading("Evidence timeline", toolbar));
  const contents = node("div"); card.append(contents);
  function show() {
    const match = state.search.trim().toLocaleLowerCase();
    const events = state.report.view.events.filter(e => !match || JSON.stringify(e).toLocaleLowerCase().includes(match));
    const table = node("table"), row = table.createTHead().insertRow();
    ["Event", "Operation", "Actor", "Record locator"].forEach(col => row.append(node("th", "", col)));
    const body = table.createTBody(), size = 25;
    events.slice(state.tablePage * size, (state.tablePage + 1) * size).forEach(e => {
      const tr = body.insertRow(), id = tr.insertCell();
      id.append(button(e.id, "", () => evidenceDialog(e.id)));
      tr.insertCell().textContent = cap(e.kind); tr.insertCell().textContent = e.agent || "Unknown";
      tr.insertCell().textContent = e.source_ref;
    });
    const wrap = node("div", "table-wrap"); wrap.append(table);
    const foot = node("div", "timeline-foot"); foot.append(node("span", "meta", events.length + " matching events · source order"),
      pages(state.tablePage, events.length, size, page => {state.tablePage = page; show();}));
    contents.replaceChildren(wrap, foot);
  }
  search.addEventListener("input", () => {state.search = search.value; state.tablePage = 0; show();}); show();
  const details = node("details", "card-details"); details.append(node("summary", "", "Visible task contract"), node("pre", "", JSON.stringify(state.report.view.contract, null, 2)));
  card.append(details); return [card];
}
function labelled(title, control) {
  const label = node("label", "", title); label.append(control); return label;
}
function reviewPanel() {
  const layout = node("div", "review-layout"), card = node("section", "card");
  card.append(heading("Review this diagnosis"), node("p", "card-copy", "Your decision is saved with this evidence view and its diagnosis."));
  const form = node("form", "review-form"), decision = node("select");
  const decisions = {note:"Add a note", accept:"Accept diagnosis", amend:"Amend diagnosis", dispute:"Dispute diagnosis"};
  Object.entries(decisions).forEach(([value, label]) => decision.add(new Option(label, value)));
  const author = node("input"); author.maxLength = 100; author.autocomplete = "off";
  const note = node("textarea"); note.maxLength = 8000; note.required = true;
  decision.addEventListener("change", () => note.required = decision.value !== "accept");
  const save = node("button", "primary", "Save review"); save.type = "submit";
  const error = node("p", "error"); error.setAttribute("role","alert");
  form.append(labelled("Review decision", decision), labelled("Reviewer name (optional)", author), labelled("Review note", note), save, error);
  form.addEventListener("submit", async ev => {
    ev.preventDefault(); save.disabled = true; error.textContent = "";
    const epoch = state.epoch;
    try {
      await api(url("reviews"), {method:"POST", headers:{"Content-Type":"application/json","X-Workspace-Token":state.token},
        body:JSON.stringify({analysis_id:state.report.analysis_id, decision:decision.value, author:author.value, note:note.value})});
      if (epoch !== state.epoch) return;
      const next = await api(url("workspace"));
      if (epoch !== state.epoch) return;
      state.report = next; renderPanel(); feedback("Review saved.");
    } catch (err) { error.textContent = err.message; save.disabled = false; }
  });
  card.append(form);
  const history = node("section", "card"); history.append(heading("Review history", node("span", "count", state.report.reviews.length)));
  if (!state.report.reviews.length) history.append(node("p", "card-copy", "This diagnosis is awaiting its first review."));
  [...state.report.reviews].reverse().forEach(r => {
    const article = node("article", "review-entry");
    article.append(node("h3", "", ({note:"Reviewer note", accept:"Diagnosis accepted", amend:"Amendment", dispute:"Diagnosis disputed"})[r.decision]),
      node("small", "meta", (r.author || "Local reviewer") + " · " + new Date(r.created).toLocaleString()), node("p", "", r.note));
    history.append(article);
  });
  layout.append(card, history); return [layout];
}
function renderPanel() {
  for (const tab of $("tabs").querySelectorAll("button")) {
    if (tab.dataset.tab === state.tab) tab.setAttribute("aria-current","page"); else tab.removeAttribute("aria-current");
  }
  const body = state.tab === "overview" ? overview() : state.tab === "timeline" ? timeline() : reviewPanel();
  $("panel").replaceChildren(...body);
}
function openImport() {
  const form = node("form","intake-form"), file = node("input","file-input");
  file.type = "file"; file.accept = ".json,.jsonl,.ndjson,application/json"; file.required = true;
  const error = node("p","error"); error.setAttribute("role","alert");
  const submit = node("button","primary","Import and investigate"); submit.type = "submit";
  form.append(node("p","","Choose a native JSON case, a JSONL trace, or a Who&When record. Files up to 4 MiB are preserved in your local case library."),
    labelled("Evidence file",file), submit, error);
  form.addEventListener("submit",async ev => {
    ev.preventDefault(); const selection = file.files[0];
    if (!selection) return;
    if (selection.size > 4194304) {error.textContent = "Choose a file of at most 4 MiB."; return;}
    submit.disabled = true; error.textContent = "";
    try {
      const receipt = await api("/api/cases",{method:"POST",headers:{"Content-Type":"application/octet-stream","X-Workspace-Token":state.token},body:selection});
      await reloadCases(); await openCase(receipt.case_id,true); feedback("Trace imported.");
    } catch (err) {error.textContent = err.message; submit.disabled=false;}
  });
  showDialog("Import trace",form);
}
function openExport() {
  const intro = node("p","","Download the current evidence view, findings, and matching human reviews.");
  const links = [["txt","Download text report"],["json","Download investigation JSON"]].map(([fmt,label]) => {
    const a = node("a","export-link",label); a.href = url("report") + "&format=" + fmt; a.download = "investigation-" + state.profile + "." + fmt; return a;
  });
  showDialog("Export report",intro,...links);
}
$("dialog-close").addEventListener("click",() => $("dialog").close());
$("dialog").addEventListener("click",ev => {if(ev.target === $("dialog") && (ev.offsetX < 0 || ev.offsetY < 0 || ev.offsetX > $("dialog").clientWidth || ev.offsetY > $("dialog").clientHeight)) $("dialog").close();});
$("open-import").addEventListener("click",openImport);
$("export").addEventListener("click",openExport);
$("tabs").addEventListener("click",ev => {const target = ev.target.closest("button[data-tab]"); if(target) {state.tab = target.dataset.tab; renderPanel();}});
$("profile").addEventListener("change",() => {state.profile = $("profile").value; openCase(state.id,false);});
$("opaque").addEventListener("change",() => {state.opaque = $("opaque").value; openCase(state.id,false);});
(async function start() {
  try {
    await reloadCases();
    if (state.cases.length) await openCase(state.cases[0].case_id,true);
    else $("loading").textContent = "Your case library is empty. Import a trace to start an investigation.";
  } catch (err) { $("loading").textContent = err.message; }
})();
