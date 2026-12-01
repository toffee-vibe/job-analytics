const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const nf = new Intl.NumberFormat("ru-RU");
const money = (n) => (n == null ? "—" : nf.format(Math.round(n)));
const salaryText = (v) => {
  if (v.salary_min && v.salary_max) return money(v.salary_min) + " – " + money(v.salary_max);
  if (v.salary_min) return "от " + money(v.salary_min);
  if (v.salary_max) return "до " + money(v.salary_max);
  return "—";
};
const cur = (c) => ({ RUB: "₽", USD: "$", EUR: "€", RSD: "RSD", TRY: "₺" }[c] || "");
const safeUrl = (raw) => {
  try {
    const u = new URL(String(raw));
    return /^https?:$/.test(u.protocol) ? u.href : "#";
  } catch (e) {
    return "#";
  }
};

function snapshotFocus(root) {
  const el = document.activeElement;
  if (!el || !root.contains(el) || !el.dataset || !el.dataset.f) return null;
  return { f: el.dataset.f, value: el.value, start: el.selectionStart, end: el.selectionEnd };
}

function restoreFocus(root, snap) {
  if (!snap) return;
  const el = root.querySelector('[data-f="' + snap.f + '"]');
  if (!el) return;
  if (el.type !== "checkbox") el.value = snap.value;
  el.focus();
  try { el.setSelectionRange(snap.start, snap.end); } catch (e) {}
}

function syncHash() {
  const base = "#" + state.tab + (state.currentId ? "/" + state.currentId : "");
  const f = state.currentId ? state.filters[state.currentId] || {} : {};
  const qs = filterParams(f).toString();
  history.replaceState(null, "", base + (qs ? "?" + qs : ""));
}

const state = {
  tab: "collection",
  collections: [],
  currentId: null,
  sources: [],
  filters: {},          // фильтры анализа/ссылок по collection id
  poll: null,
};

async function api(path, opts) {
  const r = await fetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || ("HTTP " + r.status));
  return data;
}

/* ---------- роутинг по hash: #collection | #analysis/3 | #links/3 ---------- */
function parseHash() {
  const h = (location.hash || "#collection").slice(1);
  const [path, query] = h.split("?");
  const [tab, id] = path.split("/");
  state.tab = ["collection", "analysis", "links"].includes(tab) ? tab : "collection";
  state.currentId = id ? Number(id) : null;
  if (query && state.currentId) {
    const p = new URLSearchParams(query);
    const list = (name) => p.getAll(name).map((s) => s.trim()).filter(Boolean);
    state.filters[state.currentId] = {
      q: (p.get("q") || "").trim(),
      salary_from: p.get("salary_from") || "",
      salary_to: p.get("salary_to") || "",
      only_with_salary: p.get("only_with_salary") === "1",
      only_with_email: p.get("only_with_email") === "1",
      skills: list("skill"),
      no_skills: list("no_skill"),
      companies: list("company"),
      no_companies: list("no_company"),
    };
  }
}
function goto(tab, id) {
  state.tab = tab;
  state.currentId = id ?? null;
  history.replaceState(null, "", "#" + tab + (id ? "/" + id : ""));
  renderTabs();
  render();
}

function renderTabs() {
  $$(".tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === state.tab));
  $$(".tabpane").forEach((p) => (p.hidden = p.id !== "tab-" + state.tab));
}

/* ---------- сбор ---------- */
const statusLabel = { new: "в очереди", running: "идёт", done: "готов", failed: "ошибка" };

function renderCollectionsList(target) {
  if (!state.collections.length) {
    target.innerHTML = '<p class="empty">Пока пусто.</p>';
    return;
  }
  target.innerHTML = state.collections.map((c) => {
    const active = state.tab !== "collection" && c.id === state.currentId ? " active" : "";
    return '<div class="crow' + active + '" data-id="' + c.id + '">' +
      '<div class="line1"><span class="name">' + esc(c.title) + '</span>' +
      '<span class="right"><span class="chip ' + c.status + '">' + (statusLabel[c.status] || c.status) + "</span>" +
      '<button class="del" data-del="' + c.id + '" title="удалить сбор и его вакансии">✕</button></span></div>' +
      '<div class="q">' + esc(c.query) + " · найдено: " + c.found + "</div>" +
      (c.progress && c.status === "running" ? '<div class="prog">' + esc(c.progress) + "</div>" : "") +
      (c.status === "failed" && c.error ? '<div class="prog" style="color:#f87171">' + esc(c.error.slice(0, 160)) + "</div>" : "") +
      "</div>";
  }).join("");
}

function renderRail(target) {
  const items = state.collections;
  target.innerHTML = items.length
    ? items.map((c) =>
      '<div class="item' + (c.id === state.currentId ? " active" : "") + '" data-id="' + c.id + '">' +
      "<span>" + esc(c.title) + "</span><small>" + c.found + "</small></div>").join("")
    : '<p class="empty">Сборов нет. Сначала собери.</p>';
}

function selectedRegions() {
  return $$("#f-regions .rchip.on, #f-cities .rchip.on").map((b) => ({
    country: b.dataset.country,
    area: b.dataset.area || null,
    name: b.dataset.name,
  }));
}

function syncSourcesToRegion() {
  const countries = new Set(selectedRegions().map((r) => r.country));
  $$("#f-sources label").forEach((lab) => {
    const ok = countries.has(lab.dataset.country);
    const input = lab.querySelector("input");
    input.disabled = !ok;
    if (!ok) input.checked = false;
    else if (!input.checked) input.checked = true;
    lab.classList.toggle("off", !ok);
  });
  const hint = $("#regions-hint");
  const list = selectedRegions().map((r) => r.name);
  hint.textContent = list.length ? list.join(", ") : "без фильтра — все площадки";
}

function leave(id) {
  if (state.tab === "collection") goto("analysis", id);
  else goto(state.tab, id);
}

/* ---------- анализ ---------- */
function filterParams(f) {
  const qs = new URLSearchParams();
  for (const k of ["salary_from", "salary_to", "q"]) if (f[k]) qs.set(k, f[k]);
  if (f.only_with_salary) qs.set("only_with_salary", "1");
  if (f.only_with_email) qs.set("only_with_email", "1");
  for (const s of f.skills || []) qs.append("skill", s);
  for (const s of f.no_skills || []) qs.append("no_skill", s);
  for (const c of f.companies || []) qs.append("company", c);
  for (const c of f.no_companies || []) qs.append("no_company", c);
  return qs;
}

function skillFilterBar(f, id) {
  const inc = (f.skills || []).map((s) =>
    '<button class="sf on" data-skill-del="' + esc(s) + '">' + esc(s) + " ×</button>").join("");
  const exc = (f.no_skills || []).map((s) =>
    '<button class="sf off" data-skill-del="' + esc(s) + '">без ' + esc(s) + " ×</button>").join("");
  return '<div class="skillbar" data-for="' + id + '">' +
    '<span class="lbl">навыки:</span>' + (inc + exc || '<span class="muted">любые</span>') +
    '<input type="text" class="skill-in" placeholder="навык" list="skill-opts">' +
    '<button class="btn-ghost" data-skill-add="1">+</button>' +
    '<button class="btn-ghost" data-skill-add="-1">−</button>' +
    "</div>";
}

function companyFilterBar(f, id) {
  const inc = (f.companies || []).map((c) =>
    '<button class="sf on" data-company-del="' + esc(c) + '">' + esc(c) + " ×</button>").join("");
  const exc = (f.no_companies || []).map((c) =>
    '<button class="sf off" data-company-del="' + esc(c) + '">без ' + esc(c) + " ×</button>").join("");
  return '<div class="chipbar" data-for="' + id + '">' +
    '<span class="lbl">компании:</span>' + (inc + exc || '<span class="muted">любые</span>') +
    '<input type="text" class="company-in" placeholder="например: Сбер">' +
    '<button class="btn-ghost" data-company-add="1">+</button>' +
    '<button class="btn-ghost" data-company-add="-1">−</button>' +
    "</div>";
}

function addCompany(f, name, include) {
  f.companies = f.companies || [];
  f.no_companies = f.no_companies || [];
  if (include) {
    f.no_companies = f.no_companies.filter((c) => c !== name);
    if (!f.companies.includes(name)) f.companies.push(name);
  } else {
    f.companies = f.companies.filter((c) => c !== name);
    if (!f.no_companies.includes(name)) f.no_companies.push(name);
  }
}

function bindCompanyBar(pane, f, rerender) {
  const bar = $(".chipbar", pane);
  if (!bar) return;
  $$("[data-company-del]", bar).forEach((b) => b.addEventListener("click", () => {
    const c = b.dataset.companyDel;
    f.companies = (f.companies || []).filter((x) => x !== c);
    f.no_companies = (f.no_companies || []).filter((x) => x !== c);
    rerender();
  }));
  const input = $(".company-in", bar);
  const commit = (sign) => () => {
    const c = input.value.trim();
    if (!c) return;
    addCompany(f, c, sign > 0);
    rerender();
  };
  $('[data-company-add="1"]', bar)?.addEventListener("click", commit(1));
  $('[data-company-add="-1"]', bar)?.addEventListener("click", commit(-1));
  input?.addEventListener("keydown", (e) => { if (e.key === "Enter") commit(1)(); });
}

function stat(k, v) {
  return '<div class="stat"><div class="k">' + k + '</div><div class="v">' + v + "</div></div>";
}

async function renderAnalysis() {
  const pane = $("#analysis-pane");
  renderRail($("#analysis-rail"));
  if (!state.currentId) {
    pane.innerHTML = '<p class="empty">Выбери сбор слева.</p>';
    return;
  }
  const snap = snapshotFocus(pane);
  const f = state.filters[state.currentId] || (state.filters[state.currentId] = {});
  const qs = filterParams(f);
  const data = await api("/api/collections/" + state.currentId + "?" + qs);
  const s = data.salary, c = data.collection;
  const tagMax = data.skills.length ? data.skills[0].count : 1;

  pane.innerHTML =
    '<div class="panel"><h3>' + esc(c.title) + '</h3>' +
    '<p class="sub">' + esc(c.query) + " · всего в сборе: " + data.collection.found +
    " · в анализе: " + data.count + " · с зарплатой: " + data.with_salary +
    (data.duplicates ? " · склеено дублей: " + data.duplicates : "") + "</p>" +
    '<div class="filters">' +
      '<span class="lbl">фильтры анализа</span>' +
      '<input type="number" data-f="salary_from" placeholder="зарплата от" value="' + esc(f.salary_from || "") + '">' +
      '<input type="number" data-f="salary_to" placeholder="зарплата до" value="' + esc(f.salary_to || "") + '">' +
      '<label class="inline"><input type="checkbox" data-f="only_with_salary"' + (f.only_with_salary ? " checked" : "") + "> только с зарплатой</label>" +
      '<input type="text" data-f="q" placeholder="поиск по названию" value="' + esc(f.q || "") + '">' +
      '<button class="btn-ghost" id="reset-f">сбросить</button>' +
    "</div>" +
    '<p class="hint" style="margin:0 0 14px">Фильтры влияют только на этот анализ: ничего не удаляется и не пересобирается.</p>' +
    '<div class="stats">' +
      stat("минимум", money(s.min) + " <small>₽</small>") +
      stat("медиана", money(s.median) + " <small>₽</small>") +
      stat("средняя", money(s.mean) + " <small>₽</small>") +
      stat("максимум", money(s.max) + " <small>₽</small>") +
    "</div>" +
    '<div class="stats" style="margin-top:12px">' +
      stat("p10", money(s.p10) + " <small>₽</small>") +
      stat("p25", money(s.p25) + " <small>₽</small>") +
      stat("p75", money(s.p75) + " <small>₽</small>") +
      stat("p90", money(s.p90) + " <small>₽</small>") +
    "</div></div>" +
    '<div class="panel"><h3>Навыки</h3>' +
    '<p class="sub">клик — ссылки с навыком (ctrl-клик — в новой вкладке); + оставить только с ним, − исключить</p>' +
    skillFilterBar(f, state.currentId) +
    (data.skills.length
      ? '<div class="tags">' + data.skills.map((t) => {
        const link = "#links/" + state.currentId + "?skill=" + encodeURIComponent(t.name);
        return '<div class="tagrow">' +
          '<span class="acts">' +
          '<button data-skill-inc="' + esc(t.name) + '" title="только с этим навыком">+</button>' +
          '<button data-skill-exc="' + esc(t.name) + '" title="исключить из анализа">−</button>' +
          "</span>" +
          '<a class="skilllink" href="' + link + '">' +
          '<span class="n">' + esc(t.name) + "</span>" +
          '<span class="bar"><i style="width:' + Math.max(2, (t.count / tagMax) * 100) + '%"></i></span>' +
          "</a>" +
          '<span class="s">' + t.count + "</span>" +
          "</div>";
      }).join("") + "</div>"
      : '<p class="empty">Навыков нет — сбор ещё не закончен или площадка их не отдала.</p>') +
    "</div>" +
    '<div class="panel"><h3>Компании</h3>' +
    '<p class="sub">клик — ссылки компании (ctrl-клик — в новой вкладке); + оставить только её, − исключить</p>' +
    companyFilterBar(f, state.currentId) +
    (data.companies.length
      ? '<div class="tags">' + data.companies.map((c) => {
        const link = "#links/" + state.currentId + "?company=" + encodeURIComponent(c.name);
        return '<div class="tagrow">' +
          '<span class="acts">' +
          '<button data-company-inc="' + esc(c.name) + '" title="только эта компания">+</button>' +
          '<button data-company-exc="' + esc(c.name) + '" title="исключить компанию">−</button>' +
          "</span>" +
          '<a class="skilllink" href="' + link + '">' +
          '<span class="n">' + esc(c.name) + "</span>" +
          '<span class="bar"><i style="width:' + Math.max(2, (c.count / data.companies[0].count) * 100) + '%"></i></span>' +
          "</a>" +
          '<span class="s">' + c.count + "</span>" +
          "</div>";
      }).join("") + "</div>"
      : '<p class="empty">Названий компаний нет.</p>') +
    "</div>";

  $$("[data-f]", pane).forEach((el) => {
    const handler = () => {
      const k = el.dataset.f;
      f[k] = el.type === "checkbox" ? el.checked : el.value;
      clearTimeout(state.timer);
      state.timer = setTimeout(renderAnalysis, 300);
    };
    el.addEventListener(el.type === "checkbox" ? "change" : "input", handler);
  });
  $("#reset-f", pane)?.addEventListener("click", () => {
    state.filters[state.currentId] = {};
    renderAnalysis();
  });
  bindSkillBar(pane, f, renderAnalysis);
  bindCompanyBar(pane, f, renderAnalysis);
  $$("[data-company-inc]", pane).forEach((b) => b.addEventListener("click", (e) => {
    e.stopPropagation();
    addCompany(f, b.dataset.companyInc, true);
    renderAnalysis();
  }));
  $$("[data-company-exc]", pane).forEach((b) => b.addEventListener("click", (e) => {
    e.stopPropagation();
    addCompany(f, b.dataset.companyExc, false);
    renderAnalysis();
  }));
  $$("[data-skill-inc]", pane).forEach((b) => b.addEventListener("click", (e) => {
    e.stopPropagation();
    addSkill(f, b.dataset.skillInc, true);
    renderAnalysis();
  }));
  restoreFocus(pane, snap);
  syncHash();
  $$("[data-skill-exc]", pane).forEach((b) => b.addEventListener("click", (e) => {
    e.stopPropagation();
    addSkill(f, b.dataset.skillExc, false);
    renderAnalysis();
  }));

}

function addSkill(f, skill, include) {
  f.skills = f.skills || [];
  f.no_skills = f.no_skills || [];
  if (include) {
    f.no_skills = f.no_skills.filter((s) => s !== skill);
    if (!f.skills.includes(skill)) f.skills.push(skill);
  } else {
    f.skills = f.skills.filter((s) => s !== skill);
    if (!f.no_skills.includes(skill)) f.no_skills.push(skill);
  }
}

function bindSkillBar(pane, f, rerender) {
  const bar = $(".skillbar", pane);
  if (!bar) return;
  $$("[data-skill-del]", bar).forEach((b) => b.addEventListener("click", () => {
    const s = b.dataset.skillDel;
    f.skills = (f.skills || []).filter((x) => x !== s);
    f.no_skills = (f.no_skills || []).filter((x) => x !== s);
    rerender();
  }));
  const input = $(".skill-in", bar);
  const commit = (sign) => () => {
    const s = input.value.trim();
    if (!s) return;
    addSkill(f, s, sign > 0);
    rerender();
  };
  const plus = $('[data-skill-add="1"]', bar);
  const minus = $('[data-skill-add="-1"]', bar);
  plus?.addEventListener("click", commit(1));
  minus?.addEventListener("click", commit(-1));
  input?.addEventListener("keydown", (e) => { if (e.key === "Enter") commit(1)(); });
}

/* ---------- ссылки ---------- */
async function renderLinks() {
  const pane = $("#links-pane");
  renderRail($("#links-rail"));
  if (!state.currentId) {
    pane.innerHTML = '<p class="empty">Выбери сбор слева.</p>';
    return;
  }
  const snap = snapshotFocus(pane);
  const f = state.filters[state.currentId] || (state.filters[state.currentId] = {});
  const qs = filterParams(f);
  const rows = await api("/api/collections/" + state.currentId + "/links?" + qs);

  pane.innerHTML =
    '<div class="panel"><h3>Ссылки для отклика</h3>' +
    '<p class="sub">' + rows.length + " вакансий в выборке</p>" +
    skillFilterBar(f, state.currentId) +
    companyFilterBar(f, state.currentId) +
    '<div class="filters">' +
      '<input type="number" data-f="salary_from" placeholder="зарплата от" value="' + esc(f.salary_from || "") + '">' +
      '<input type="number" data-f="salary_to" placeholder="зарплата до" value="' + esc(f.salary_to || "") + '">' +
      '<label class="inline"><input type="checkbox" data-f="only_with_salary"' + (f.only_with_salary ? " checked" : "") + "> только с зарплатой</label>" +
      '<label class="inline"><input type="checkbox" data-f="only_with_email"' + (f.only_with_email ? " checked" : "") + "> только с почтой</label>" +
      '<input type="text" data-f="q" placeholder="поиск" value="' + esc(f.q || "") + '">' +
      '<button class="btn-ghost" id="reset-l">сбросить</button>' +
    "</div>" +
    (rows.length
      ? '<table class="links"><thead><tr><th>Вакансия</th><th>Опубликована</th><th>Зарплата</th><th>Почта</th></tr></thead><tbody>' +
        rows.map((v) => {
          const sal = salaryText(v);
          return "<tr><td><a href=\"" + esc(safeUrl(v.url)) + "\" target=\"_blank\" rel=\"noopener noreferrer\">" +
            esc(v.title) + "</a><div class=\"meta\">" + esc(v.company || "") +
            (v.region ? " · " + esc(v.region) : "") + " · " + esc(v.source) + "</div></td>" +
            '<td class="num">' + (v.published_at ? esc(v.published_at.slice(0, 10)) : "—") + "</td>" +
            '<td class="num">' + (sal === "—" ? "—" : sal + " " + cur(v.currency)) + "</td>" +
            '<td class="mail' + (v.email ? "" : " none") + '">' + esc(v.email || "—") + "</td></tr>";
        }).join("") + "</tbody></table>"
      : '<p class="empty">Ничего не подходит под фильтры.</p>') +
    "</div>";

  $$("[data-f]", pane).forEach((el) => {
    el.addEventListener(el.type === "checkbox" ? "change" : "input", () => {
      f[el.dataset.f] = el.type === "checkbox" ? el.checked : el.value;
      clearTimeout(state.timer);
      state.timer = setTimeout(renderLinks, 300);
    });
  });
  $("#reset-l", pane)?.addEventListener("click", () => {
    state.filters[state.currentId] = {};
    renderLinks();
  });
  bindSkillBar(pane, f, renderLinks);
  bindCompanyBar(pane, f, renderLinks);
  restoreFocus(pane, snap);
  syncHash();
}

/* ---------- общий рендер ---------- */
async function render() {
  renderTabs();
  if (state.tab === "collection") {
    renderCollectionsList($("#collections"));
  } else if (state.tab === "analysis") {
    await renderAnalysis();
  } else {
    await renderLinks();
  }
}

async function loadCollections() {
  state.collections = await api("/api/collections");
  const running = state.collections.some((c) => c.status === "running" || c.status === "new");
  if (running && !state.poll) {
    state.poll = setInterval(async () => {
      await loadCollections();
      if (state.tab === "collection") renderCollectionsList($("#collections"));
      else renderRail($(state.tab === "analysis" ? "#analysis-rail" : "#links-rail"));
      if (!state.collections.some((c) => c.status === "running" || c.status === "new")) {
        clearInterval(state.poll);
        state.poll = null;
        if (state.tab !== "collection") render();
      }
    }, 1500);
  }
}

async function init() {
  parseHash();
  try {
    state.sources = await api("/api/sources");
  } catch (e) {
    $("#form-error").textContent = "Сервер недоступен: " + e.message;
    return;
  }
  const countryTitle = { RU: "Россия", RS: "Сербия", TR: "Турция" };
  $("#f-sources").innerHTML = state.sources.map((s) =>
    '<label data-country="' + s.country + '"><input type="checkbox" value="' + s.key + '" checked> ' +
    esc(s.name) + ' <span class="cc">' + (countryTitle[s.country] || s.country) + "</span></label>").join("");
  $("#f-regions").addEventListener("click", (e) => {
    const chip = e.target.closest(".rchip");
    if (!chip) return;
    chip.classList.toggle("on");
    syncSourcesToRegion();
  });
  $("#f-cities").addEventListener("click", (e) => {
    const chip = e.target.closest(".rchip");
    if (!chip) return;
    chip.classList.toggle("on");
    syncSourcesToRegion();
  });
  $("#regions-all").addEventListener("click", () => {
    $$(".rchip").forEach((c) => c.classList.add("on"));
    syncSourcesToRegion();
  });
  $("#regions-none").addEventListener("click", () => {
    $$(".rchip").forEach((c) => c.classList.remove("on"));
    syncSourcesToRegion();
  });
  $("#regions-cities-none").addEventListener("click", () => {
    $$("#f-cities .rchip").forEach((c) => c.classList.remove("on"));
    syncSourcesToRegion();
  });
  syncSourcesToRegion();
  try {
    await loadCollections();
  } catch (e) {
    $("#collections").innerHTML = '<p class="error">Не удалось загрузить сборы: ' + esc(e.message) + "</p>";
  }
  render();

  $$(".tab").forEach((b) => b.addEventListener("click", () => goto(b.dataset.tab, state.currentId)));
  document.body.addEventListener("click", async (e) => {
    const del = e.target.closest("[data-del]");
    if (del) {
      e.stopPropagation();
      const id = Number(del.dataset.del);
      if (!confirm("Удалить сбор и все его вакансии?")) return;
      const res = await fetch("/api/collections/" + id, { method: "DELETE" });
      if (!res.ok) {
        alert("Не удалось удалить сбор: " + res.status);
        return;
      }
      if (state.currentId === id) state.currentId = null;
      await loadCollections();
      render();
      return;
    }
    const row = e.target.closest("[data-id]");
    if (row && !e.target.closest("a")) leave(Number(row.dataset.id));
  });

  $("#run").addEventListener("click", async () => {
    const err = $("#form-error");
    err.textContent = "";
    const query = $("#f-query").value.trim();

    const salary = $("#f-salary").value.trim();
    const sources = $$("#f-sources input:checked").map((i) => i.value);
    const regions = selectedRegions();
    if (!query) { err.textContent = "Нужен текстовый запрос."; return; }
    if (!sources.length) { err.textContent = "Выбери хотя бы одну площадку."; return; }
    const btn = $("#run");
    btn.disabled = true;
    try {
      const res = await api("/api/collections", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query, salary_from: salary || null, regions,
          exclude_no_salary: $("#f-only-salary").checked, sources,
        }),
      });
      $("#f-query").value = "";
      await loadCollections();
      renderCollectionsList($("#collections"));
      goto("analysis", res.id);
    } catch (e) {
      err.textContent = e.message;
    } finally {
      btn.disabled = false;
    }
  });

  window.addEventListener("hashchange", () => { parseHash(); render(); });
}

init();
