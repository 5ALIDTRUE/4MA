'use strict';
const $ = id => document.getElementById(id);
const MKEY = '4ma_member_token_v1', AKEY = '4ma_admin_token';   // نفس مفاتيح الموقع و /member و /admin
const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); kids.forEach(k => n.append(k)); return n; };
const get = (store, k) => { try { return store.getItem(k) || ''; } catch { return ''; } };
const put = (store, k, v) => { try { v ? store.setItem(k, v) : store.removeItem(k); } catch { /* ignore */ } };
const hdr = t => ({ Authorization: 'Bearer ' + t });
let systems = [], pendingCoach = null;

const isPrivate = s => !s.schedule.length;   // «مدرب خاص»: مفيش جدول عام، لازم تسجيل دخول

function renderSystem(sys) {
  const panel = $('sys-panel');
  const head = [el('h3', { textContent: sys.name + ' — ' + sys.ar }), el('p', { className: 'tagline', textContent: sys.tagline }),
    el('div', {}, el('span', { className: 'pill', textContent: sys.audience }),
      ...(sys.days_options.length ? [el('span', { className: 'pill', textContent: 'على ' + sys.days_options.join(' أو ') + ' أيام في الأسبوع' })] : [])),
    el('p', { className: 'desc', textContent: sys.description }),
    el('ul', { className: 'hl' }, ...sys.highlights.map(h => el('li', { textContent: h })))];
  let body;
  if (sys.schedule.length) {
    body = el('div', { className: 'week' }, ...sys.schedule.map(d => {
      const det = el('details', { className: 'dcard' + (d.rest ? ' rest' : '') }, el('summary', {}, d.title, el('small', { textContent: d.focus })));
      if (d.exercises.length) det.append(el('ol', {}, ...d.exercises.map(e => el('li', { textContent: e.name + (e.sets ? ' — ' + e.sets : '') }))));
      return det;
    }));
  } else {
    body = el('div', { className: 'steps' }, ...[['1', 'تقييم', 'الكوتش بيعرف هدفك ومستواك ومواعيدك وأي إصابات.'], ['2', 'برنامجك', 'تمرين وأكل مكتوبين مخصوص ليك.'],
      ['3', 'متابعة', 'بتسجّل تمارينك والكوتش بيتابع تقدمك.'], ['4', 'شات مباشر', 'كلّم الكوتش من صفحتك بالكود أو من تليجرام.']]
      .map(([n, t, p]) => el('div', { className: 'step' }, el('b', { textContent: n }), el('strong', { textContent: t }), el('div', { textContent: p }))));
  }
  panel.replaceChildren(...head, body); panel.hidden = false;
}

function select(sys, card) {
  document.querySelectorAll('.sys-card').forEach(c => c.classList.toggle('on', c === card));
  $('coach-gate').hidden = true;
  renderSystem(sys); $('sys-panel').scrollIntoView?.({ behavior: 'smooth', block: 'start' });
}

async function whoIs() {   // يرجّع 'member' | 'staff' | ''
  const mt = get(localStorage, MKEY), at = get(sessionStorage, AKEY);
  try {
    if (mt) { const r = await fetch('/api/member/me', { headers: hdr(mt) }); if (r.ok) return 'member'; if (r.status === 401) put(localStorage, MKEY, ''); }
    if (at) { const r = await fetch('/api/admin/whoami', { headers: hdr(at) }); if (r.ok) return 'staff'; if (r.status === 401) put(sessionStorage, AKEY, ''); }
  } catch { /* أوفلاين */ }
  return '';
}

async function openCoach(sys, card) {
  const who = await whoIs();
  if (who === 'member') { location.href = '/member'; return; }
  if (who === 'staff') { select(sys, card); return; }
  pendingCoach = { sys, card };
  document.querySelectorAll('.sys-card').forEach(c => c.classList.toggle('on', c === card));
  $('sys-panel').hidden = true; $('coach-gate').hidden = false; $('gate-status').textContent = '';
  $('coach-gate').scrollIntoView?.({ behavior: 'smooth', block: 'center' });
  setTimeout(() => $('gm-code').focus(), 300);
}

function renderCards() {
  $('sys-cards').replaceChildren(...systems.map(s => {
    const priv = isPrivate(s);
    const card = el('article', { className: 'sys-card' + (priv ? ' private' : ''), tabIndex: 0, role: 'button' },
      el('span', { className: 'sc-badge', textContent: priv ? '🔒 للمسجّلين' : '✅ مفتوح للكل' }),
      el('h3', { textContent: s.name }), el('small', { className: 'sc-ar', textContent: s.ar }),
      el('p', { className: 'tagline', textContent: s.tagline }),
      el('ul', { className: 'hl' }, ...s.highlights.slice(0, 4).map(h => el('li', { textContent: h }))),
      el('span', { className: 'btn ' + (priv ? 'outline' : 'gold') + ' sc-go', textContent: priv ? 'سجّل دخول وادخل' : 'افتح النظام' }));
    const go = () => priv ? openCoach(s, card) : select(s, card);
    card.addEventListener('click', go);
    card.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
    return card;
  }));
}

// ---------- تسجيل الدخول (للمدرب الخاص فقط) ----------
document.querySelectorAll('[data-gm]').forEach(b => b.addEventListener('click', () => {
  document.querySelectorAll('[data-gm]').forEach(x => x.classList.toggle('on', x === b));
  $('gm-member').hidden = b.dataset.gm !== 'member'; $('gm-staff').hidden = b.dataset.gm !== 'staff'; $('gate-status').textContent = '';
}));
async function post(url, body) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'حصلت مشكلة. حاول تاني.');
  return d;
}
$('gm-member').addEventListener('submit', async e => {
  e.preventDefault(); const st = $('gate-status'); st.textContent = 'جارٍ التحقق...';
  try { const d = await post('/api/member/login', { code: $('gm-code').value }); put(localStorage, MKEY, d.token); location.href = '/member'; }
  catch (x) { st.textContent = x.message; }
});
$('gm-staff').addEventListener('submit', async e => {
  e.preventDefault(); const st = $('gate-status'); st.textContent = 'جارٍ التحقق...';
  try {
    const d = await post('/api/admin/login', { username: $('gm-user').value, password: $('gm-pass').value });
    put(sessionStorage, AKEY, d.token); $('gm-pass').value = ''; st.textContent = '';
    if (pendingCoach) select(pendingCoach.sys, pendingCoach.card);
  } catch (x) { st.textContent = x.message; }
});

// ---------- التحميل (كله عام، من غير تسجيل) ----------
fetch('/api/training/systems').then(r => r.ok ? r.json() : null).then(d => {
  if (!d || !d.systems || !d.systems.length) { $('sys-cards').replaceChildren(el('p', { className: 'muted', textContent: 'أنظمة التمرين هتتضاف قريب.' })); return; }
  systems = d.systems; renderCards();
  const want = location.hash.slice(1).toLowerCase();   // /explore#arnold مثلاً
  const i = systems.findIndex(s => want && (s.name + ' ' + s.ar).toLowerCase().includes(want));
  if (i >= 0 && !isPrivate(systems[i])) select(systems[i], $('sys-cards').children[i]);
}).catch(() => $('sys-cards').replaceChildren(el('p', { className: 'muted', textContent: 'تعذر تحميل الأنظمة. حدّث الصفحة.' })));

fetch('/api/cards').then(r => r.ok ? r.json() : null).then(d => {
  const groups = d ? Object.entries(d.categories).map(([k, label]) => {
    const rows = d.cards.filter(c => c.category === k);
    return rows.length ? el('div', { className: 'card-group' }, el('h3', { className: 'sec', textContent: label }),
      el('div', { className: 'price-grid' }, ...rows.map(c => el(['cafe', 'general'].includes(k) ? 'article' : 'a', { className: 'price-card', ...(['cafe', 'general'].includes(k) ? {} : { href: '/?sub=' + encodeURIComponent(c.title) + '#chat' }) }, el('h4', { textContent: c.title }),
        ...(c.price ? [el('div', { className: 'price', textContent: c.price })] : []), ...(c.content ? [el('p', { textContent: c.content })] : []), ...(['cafe', 'general'].includes(k) ? [] : [el('span', { className: 'sub-go', textContent: 'اشترك مع البوت ←' })]))))) : null;
  }).filter(Boolean) : [];
  $('pricing-groups').replaceChildren(...groups); $('no-cards').hidden = groups.length > 0;
}).catch(() => { $('no-cards').hidden = false; });

if ('serviceWorker' in navigator) window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}));
