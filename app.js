const V = window.VACANCIES;
const NS = 'http://www.w3.org/2000/svg';

const median = (xs) => {
  const s = [...xs].sort((a, b) => a - b);
  const m = s.length >> 1;
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
};
const money = (n) => Math.round(n / 1000);
const fmt = (n) => new Intl.NumberFormat('ru-RU').format(n);
const el = (tag, attrs = {}, parent) => {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (parent) parent.appendChild(n);
  return n;
};
const svg = (w, h, parent) => el('svg', { viewBox: '0 0 ' + w + ' ' + h, role: 'img' }, parent);

// ---------- KPI ----------
const withSalary = V.filter((v) => v.salaryMin !== null);
const allSalary = withSalary.map((v) => (v.salaryMin + v.salaryMax) / 2);
const skillCount = new Map();
for (const v of V) for (const s of v.skills) skillCount.set(s, (skillCount.get(s) || 0) + 1);

const kpis = [
  { label: 'Вакансий', value: fmt(V.length), sub: '' },
  { label: 'Медианная зарплата', value: fmt(money(median(allSalary))), sub: 'тыс. ₽' },
  { label: 'Указали зарплату', value: Math.round((withSalary.length / V.length) * 100) + '%', sub: '' },
  { label: 'Ролей', value: new Set(V.map((v) => v.role)).size, sub: '' },
];
const kpiBox = document.getElementById('kpis');
for (const k of kpis) {
  const box = document.createElement('div');
  box.className = 'kpi';
  box.innerHTML = '<div class="label">' + k.label + '</div><div class="value">' + k.value + (k.sub ? ' <small>' + k.sub + '</small>' : '') + '</div>';
  kpiBox.appendChild(box);
}

// ---------- навыки ----------
{
  const items = [...skillCount.entries()].sort((a, b) => b[1] - a[1]).slice(0, 10);
  const W = 640, rowH = 30, padL = 96, padR = 52, H = items.length * rowH + 8;
  const s = svg(W, H, document.getElementById('skills'));
  const max = items[0][1];
  const barW = W - padL - padR;
  items.forEach(([name, n], i) => {
    const y = i * rowH + 4;
    el('text', { x: padL - 12, y: y + 19, 'text-anchor': 'end', fill: '#cbd5e1', 'font-size': 13 }, s).textContent = name;
    el('rect', { x: padL, y: y + 4, width: barW, height: 16, rx: 4, fill: '#1e2430' }, s);
    el('rect', { x: padL, y: y + 4, width: Math.max(4, (n / max) * barW), height: 16, rx: 4, fill: i < 3 ? '#6ee7b7' : '#3f4b63' }, s);
    el('text', { x: padL + Math.max(4, (n / max) * barW) + 10, y: y + 17, fill: '#8b95a7', 'font-size': 12 }, s).textContent = Math.round((n / V.length) * 100) + '%';
  });
}

// ---------- зарплаты по ролям ----------
{
  const roles = [...new Set(V.map((v) => v.role))];
  const data = roles.map((r) => ({
    role: r,
    m: median(V.filter((v) => v.role === r && v.salaryMin).flatMap((v) => [v.salaryMin, v.salaryMax])),
  })).sort((a, b) => b.m - a.m);
  const W = 420, H = 260, padB = 34, padT = 26;
  const s = svg(W, H, document.getElementById('roles'));
  const slot = W / data.length;
  const bw = slot * 0.5;
  const max = data[0].m;
  data.forEach((d, i) => {
    const h = ((d.m / max) * (H - padB - padT));
    const x = i * slot + (slot - bw) / 2;
    el('rect', { x, y: H - padB - h, width: bw, height: h, rx: 6, fill: '#7aa2f7', opacity: 0.85 }, s);
    el('text', { x: x + bw / 2, y: H - padB - h - 8, 'text-anchor': 'middle', fill: '#e7ecf3', 'font-size': 12 }, s).textContent = Math.round(d.m / 1000);
    const t = el('text', { x: x + bw / 2, y: H - padB + 18, 'text-anchor': 'middle', fill: '#8b95a7', 'font-size': 12 }, s);
    t.textContent = d.role;
  });
}

// ---------- месяцы ----------
{
  const buckets = new Map();
  for (const v of V) {
    const k = v.date.slice(0, 7);
    buckets.set(k, (buckets.get(k) || 0) + 1);
  }
  const keys = [...buckets.keys()].sort();
  const vals = keys.map((k) => buckets.get(k));
  const W = 1000, H = 200, padL = 44, padR = 44, padB = 26, padT = 12;
  const s = svg(W, H, document.getElementById('months'));
  const max = Math.max(...vals);
  const stepX = (W - padL - padR) / (keys.length - 1);
  const pts = vals.map((v, i) => [padL + i * stepX, H - padB - (v / max) * (H - padB - padT)]);
  el('polyline', { points: pts.map((p) => p.join(',')).join(' '), fill: 'none', stroke: '#6ee7b7', 'stroke-width': 2.5, 'stroke-linejoin': 'round' }, s);
  pts.forEach(([x, y], i) => {
    el('circle', { cx: x, cy: y, r: 3.5, fill: '#0f1115', stroke: '#6ee7b7', 'stroke-width': 2 }, s);
    el('text', { x, y: y - 12, 'text-anchor': 'middle', fill: '#cbd5e1', 'font-size': 12 }, s).textContent = vals[i];
    const [yy, mm] = keys[i].split('-');
    const months = ['янв', 'фев', 'мар', 'апр', 'май', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек'];
    el('text', { x, y: H - padB + 18, 'text-anchor': 'middle', fill: '#8b95a7', 'font-size': 12 }, s).textContent = months[Number(mm) - 1] + ' ' + yy.slice(2);
  });
}

document.getElementById('period').textContent =
  V.map((v) => v.date).sort()[0].slice(0, 7) + ' — ' + V.map((v) => v.date).sort().at(-1).slice(0, 7);
