import { writeFileSync, mkdirSync } from 'node:fs';

// детерминированный генератор: одинаковый вывод при каждом запуске
let seed = 20261130;
const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
const pick = (a) => a[Math.floor(rnd() * a.length)];
const between = (a, b) => a + Math.floor(rnd() * (b - a + 1));

const ROLES = {
  'Backend': ['Python', 'Go', 'PostgreSQL', 'Docker', 'Kubernetes', 'Redis', 'Kafka', 'REST', 'gRPC', 'Linux'],
  'Frontend': ['TypeScript', 'React', 'Vue', 'CSS', 'Vite', 'Next.js', 'Webpack', 'Figma', 'Jest', 'Node.js'],
  'Data': ['Python', 'SQL', 'Pandas', 'Spark', 'Airflow', 'dbt', 'ClickHouse', 'ML', 'Jupyter', 'Tableau'],
  'DevOps': ['Kubernetes', 'Terraform', 'AWS', 'Docker', 'Ansible', 'CI/CD', 'Linux', 'Prometheus', 'Bash', 'Nginx'],
  'QA': ['Python', 'Selenium', 'Playwright', 'Postman', 'SQL', 'Allure', 'JMeter', 'Pytest', 'REST', 'Docker'],
};
const TITLES = {
  'Backend': ['Python-разработчик', 'Go-разработчик', 'Backend-разработчик'],
  'Frontend': ['Frontend-разработчик', 'React-разработчик', 'Верстальщик'],
  'Data': ['Аналитик данных', 'Data Engineer', 'Data Scientist'],
  'DevOps': ['DevOps-инженер', 'SRE', 'Системный инженер'],
  'QA': ['QA-инженер', 'Тестировщик', 'QA Automation'],
};
const GRADES = { 'Junior': [0.55, 0.75], 'Middle': [1, 1.35], 'Senior': [1.6, 2.3] };
const BASE = { 'Backend': 220000, 'Frontend': 190000, 'Data': 240000, 'DevOps': 260000, 'QA': 150000 };
const CITIES = ['Москва', 'Москва', 'Москва', 'Санкт-Петербург', 'Санкт-Петербург', 'Удалённо', 'Удалённо', 'Новосибирск', 'Казань', 'Екатеринбург'];

const out = [];
let id = 1;
for (let month = 5; month >= 0; month--) {
  const date = new Date(Date.UTC(2026, 5 - month, between(1, 27)));
  const count = between(28, 52);
  for (let i = 0; i < count; i++) {
    const role = pick(Object.keys(ROLES));
    const grade = pick(['Junior', 'Middle', 'Middle', 'Middle', 'Senior', 'Senior']);
    const [lo, hi] = GRADES[grade];
    const base = BASE[role] * (lo + rnd() * (hi - lo));
    const hasSalary = rnd() > 0.18;
    const min = Math.round(base / 1000) * 1000;
    const max = Math.round((base * (1.15 + rnd() * 0.35)) / 1000) * 1000;
    const pool = [...ROLES[role]];
    const skills = [];
    const n = between(3, 5);
    while (skills.length < n) {
      const s = pick(pool);
      if (!skills.includes(s)) skills.push(s);
    }
    out.push({
      id: id++,
      title: pick(TITLES[role]),
      role, grade,
      city: pick(CITIES),
      salaryMin: hasSalary ? min : null,
      salaryMax: hasSalary ? max : null,
      skills,
      date: date.toISOString().slice(0, 10),
    });
  }
}

mkdirSync('data', { recursive: true });
writeFileSync('data/vacancies.js', 'window.VACANCIES = ' + JSON.stringify(out, null, 1) + ';\n');
console.log('вакансий:', out.length, '| с зарплатой:', out.filter(v => v.salaryMin).length);
