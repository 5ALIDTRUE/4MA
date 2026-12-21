'use strict';
const $ = id => document.getElementById(id);
const KEY = '4ma_member_token_v1';
let token = localStorage.getItem(KEY) || '';
let view = null, selDay = 0, tab = '', lastMsg = 0, timer = null, cardsLoaded = false;

const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); kids.forEach(k => n.append(k)); return n; };
const when = s => { try { return new Date(s.replace(' ', 'T') + 'Z').toLocaleString('ar-EG', { dateStyle: 'short', timeStyle: 'short' }); } catch { return s; } };

async function api(url, opts = {}) {
  opts.headers = { ...(opts.headers || {}), Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' };
  const r = await fetch(url, opts);
  let d = {}; try { d = await r.json(); } catch { /* ignore */ }
  if (!r.ok) {
    let msg = typeof d.detail === 'string' ? d.detail : 'حصلت مشكلة. حاول تاني.';
    if (Array.isArray(d.detail)) msg = (d.detail[0]?.msg || msg).replace(/^Value error, /, '');
    throw Object.assign(new Error(msg), { status: r.status });
  }
  return d;
}
function logout(msg = '') {
  localStorage.removeItem(KEY); token = ''; view = null; clearInterval(timer); tab = '';
  document.querySelectorAll('[data-mtab]').forEach(x => x.classList.remove('on'));
  ['workout', 'meals', 'gym', 'coach'].forEach(t => $('mp-' + t).hidden = true);
  $('login-box').hidden = false; $('app').hidden = true; $('logout').hidden = true; $('login-status').textContent = msg;
}
$('logout').onclick = () => logout();

// ---------- الدخول بالكود ----------
$('login-form').onsubmit = async e => {
  e.preventDefault(); const st = $('login-status'); st.textContent = 'جارٍ التحقق...';
  try {
    const r = await fetch('/api/member/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code: $('code').value }) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'الكود غير صحيح.');
    token = d.token; localStorage.setItem(KEY, token); $('code').value = ''; st.textContent = ''; await load();
  } catch (x) { st.textContent = x.message; }
};

// ---------- العرض ----------
function renderHead() {
  $('m-sys').textContent = view.system_name + ' • ' + view.system_ar;
  $('m-name').textContent = 'أهلاً ' + view.name + ' 👋';
  $('m-sub').textContent = 'هدفك: ' + view.goal_ar;
  $('m-done').textContent = view.done_count;
  const n = $('m-notes'); n.hidden = !view.notes; n.textContent = view.notes ? '📝 ملاحظات الكوتش:\n' + view.notes : '';
  $('disclaimer').textContent = view.disclaimer;
  setBadge(view.coach_unread);
  renderSub();
}
const fmtDate = d => '\u2066' + d.slice(8) + '/' + d.slice(5, 7) + '/' + d.slice(0, 4) + '\u2069';  // معزول LTR عشان الأرقام ماتتعكسش جوه الجملة العربية
function renderSub() {  // حالة اشتراك المتدرب (بتتحدد من صاحب الجيم)
  const b = $('sub-banner'), s = view.subscription;
  $('acc-name').textContent = view.name;
  $('acc-code').textContent = view.code;
  $('acc-end').textContent = s && s.end ? fmtDate(s.end) : 'لسه مش متسجل';
  if (!s || s.state === 'none') { b.hidden = true; return; }
  const plan = s.plan ? ` (${s.plan})` : '';
  const msg = s.state === 'expired' ? `⚠️ اشتراكك${plan} انتهى يوم ${fmtDate(s.end)}. كلّم الإدارة للتجديد.`
    : s.state === 'soon' ? `⏰ اشتراكك${plan} ${s.days_left === 0 ? 'بينتهي النهارده' : 'بينتهي بعد ' + s.days_left + ' يوم'} (${fmtDate(s.end)}). جدّده مع الإدارة.`
    : `✅ اشتراكك${plan} ساري لحد ${fmtDate(s.end)} — باقي ${s.days_left} يوم.`;
  b.hidden = false; b.className = 'm-sub ' + (s.state === 'expired' ? 'bad' : s.state === 'soon' ? 'warn' : 'ok'); b.textContent = msg;
}
function renderSessions(v) {  // رسم باقة الحصص + حصص آخر 8 أسابيع
  const box = $('m-sessions'), s = v.sessions;
  const kids = [];
  if (s.state !== 'none') {
    const ring = el('div', { className: 'ring ' + s.state }, el('div', {}, el('b', { textContent: s.left }), el('span', { textContent: 'حصة فاضلة' })));
    ring.style.setProperty('--p', Math.round(s.left / s.total * 100) + '%');
    const note = s.state === 'done' ? 'حصصك خلصت، كلّم الإدارة للتجديد.' : s.state === 'low' ? 'قربت تخلص، جدّد مع الإدارة.' : 'كمّل يا بطل 💪';
    kids.push(el('div', { className: 'ses-top' }, ring, el('div', { className: 'ses-info' }, el('h4', { textContent: '🎟️ حصصك' }),
      el('p', { textContent: `الباقة: ${s.total} • حضرت: ${s.used} • فاضل: ${s.left}` }),
      el('p', { textContent: 'من يوم ' + fmtDate(s.start) }), el('p', { className: 'muted', textContent: note }))));
  }
  const max = Math.max(1, ...v.weekly.map(w => w.n));
  kids.push(el('h4', { textContent: '📊 حضورك في آخر 8 أسابيع' }), el('div', { className: 'chart' }, ...v.weekly.map(w => {
    const bar = el('i', { className: 'bar' }); bar.style.height = Math.round(w.n / max * 100) + '%';
    return el('div', { className: 'col' }, el('span', { className: 'val', textContent: w.n || '' }), el('div', { className: 'bar-wrap' }, bar),
      el('small', { textContent: w.from.slice(8) + '/' + w.from.slice(5, 7) }));
  })));
  kids.push(el('button', { type: 'button', className: 'btn outline ses-go', textContent: '🎫 شوف الاشتراكات' }));
  box.replaceChildren(...kids);
}
$('m-sessions').onclick = () => {  // الضغط على الحصص يفتح الاشتراكات
  document.querySelector('[data-mtab="gym"]').click();
  setTimeout(() => $('mp-gym').scrollIntoView({ behavior: 'smooth', block: 'start' }), 300);
};
function weightChart(points) {  // خط الوزن
  if (points.length < 2) return el('p', { className: 'muted', textContent: 'محتاجين وزنين على الأقل. خلّي الكوتش يسجّل وزنك مع الحضور.' });
  const NS = 'http://www.w3.org/2000/svg', kg = points.map(p => p.kg), lo = Math.min(...kg), span = Math.max(...kg) - lo || 1;
  const xy = points.map((p, i) => [10 + i * 280 / (points.length - 1), 90 - (p.kg - lo) / span * 75]);
  const node = (tag, attrs) => { const n = document.createElementNS(NS, tag); Object.entries(attrs).forEach(([k, v]) => n.setAttribute(k, v)); return n; };
  const svg = node('svg', { viewBox: '0 0 300 100', class: 'w-line', role: 'img', 'aria-label': 'رسم الوزن' });
  svg.append(node('polyline', { points: xy.join(' '), fill: 'none', stroke: '#ff4655', 'stroke-width': 3 }),
    ...xy.map(([cx, cy]) => node('circle', { cx, cy, r: 3.5, fill: '#fff' })));
  const diff = Math.round((kg.at(-1) - kg[0]) * 10) / 10;
  return el('div', {}, svg, el('p', { textContent: `من ${kg[0]} إلى ${kg.at(-1)} كجم (${diff > 0 ? 'زاد ' + diff : diff < 0 ? 'نزل ' + -diff : 'ثابت'})` }));
}
function renderClub(c) {
  $('c-top').replaceChildren(el('h4', { textContent: c.streak ? `🔥 إنت ملتزم ${c.streak} أسبوع ورا بعض` : '🔥 ابدأ سلسلة الالتزام بحصة الأسبوع ده' }),
    el('div', { className: 'badges' }, ...c.badges.map(b => el('span', { className: 'medal' + (b.earned ? ' on' : '') }, el('i', { textContent: b.earned ? b.icon : '🔒' }), el('small', { textContent: b.name })))));
  $('c-weight').replaceChildren(el('h4', { textContent: '⚖️ وزنك' }), weightChart(c.weights));
  $('c-leaders').replaceChildren(el('h4', { textContent: '🏆 أبطال الشهر' }), ...(c.leaders.length
    ? c.leaders.map((l, i) => el('div', { className: 'leader' + (l.me ? ' me' : '') }, el('span', { textContent: `${i + 1}. ${l.name}${l.me ? ' (إنت)' : ''}` }), el('b', { textContent: l.n + ' حصة' })))
    : [el('p', { className: 'muted', textContent: 'لسه مفيش حضور الشهر ده.' })]));
  $('c-best').replaceChildren(...Object.entries(c.lifts).map(([k, name]) => el('div', {}, el('b', { textContent: c.best[k] ? c.best[k] + ' كجم' : '—' }), el('small', { textContent: name }))));
  const sel = $('rec-lift');
  if (!sel.options.length) sel.append(...Object.entries(c.lifts).map(([value, textContent]) => el('option', { value, textContent })));
  $('c-records').replaceChildren(...c.records.map(r => el('div', { className: 'leader' }, el('span', { textContent: `${c.lifts[r.lift]} • ${r.kg} كجم • ${fmtDate(r.day)}` }),
    el('button', { type: 'button', className: 'mini', textContent: 'مسح', onclick: async () => {
      if (!confirm('تمسح الرقم ده؟')) return;
      try { renderClub(await api('/api/member/records/' + r.id, { method: 'DELETE' })); } catch (x) { $('rec-status').textContent = x.message; }
    } }))));
}
$('rec-form').onsubmit = async e => {
  e.preventDefault(); const st = $('rec-status'); st.textContent = '';
  try {
    renderClub(await api('/api/member/records', { method: 'POST', body: JSON.stringify({ lift: $('rec-lift').value, kg: +$('rec-kg').value }) }));
    $('rec-kg').value = ''; st.textContent = 'اتسجّل 💪';
  } catch (x) { if (x.status === 401) return logout('انتهت الجلسة، ادخل بالكود من جديد.'); st.textContent = x.message; }
};
async function loadCards() {  // الأسعار والاشتراكات والعروض والتدريب... اللي صاحب الجيم ضافها
  const d = await api('/api/member/cards'), box = $('gym-cards');
  const groups = Object.entries(d.categories).map(([k, label]) => {
    const rows = d.cards.filter(c => c.category === k);
    return rows.length ? el('section', { className: 'card-group' }, el('h3', { className: 'sec', textContent: label }),
      el('div', { className: 'price-grid' }, ...rows.map(c => el(['cafe', 'general'].includes(k) ? 'article' : 'a', { className: 'price-card', ...(['cafe', 'general'].includes(k) ? {} : { href: '/?sub=' + encodeURIComponent(c.title) + '#chat' }) }, el('h4', { textContent: c.title }),
        ...(c.price ? [el('div', { className: 'price', textContent: c.price })] : []), ...(c.content ? [el('p', { textContent: c.content })] : []), ...(['cafe', 'general'].includes(k) ? [] : [el('span', { className: 'sub-go', textContent: 'اشترك مع البوت ←' })]))))) : null;
  }).filter(Boolean);
  box.replaceChildren(...(groups.length ? groups : [el('p', { className: 'muted', textContent: 'الإدارة لسه ما أضافتش الأسعار والخدمات. اسأل الكوتش أو الإدارة.' })]));
  cardsLoaded = true;
}
function setBadge(n) { const b = $('coach-badge'); b.hidden = !(n > 0) || tab === 'coach'; b.textContent = n; }

function renderWorkout() {
  const tabs = $('day-tabs'), box = $('day-view'), btn = $('done-btn');
  if (!view.days.length) {
    tabs.replaceChildren(); btn.hidden = true;
    box.replaceChildren(el('div', { className: 'm-notes', textContent: 'برنامجك الخاص لسه قيد التجهيز من الكوتش 🙏\nابعتله رسالة من تبويب «الكوتش» وهيرد عليك.' }));
  } else {
    tabs.replaceChildren(...view.days.map((d, i) => {
      const b = el('button', { type: 'button', className: 'day-tab' + (i === selDay ? ' on' : '') + (i === view.next_index ? ' next' : ''), textContent: d.title.replace(/^اليوم \d+\s*—\s*/, `${i + 1}. `), role: 'tab' });
      b.onclick = () => { selDay = i; renderWorkout(); };
      return b;
    }));
    const d = view.days[selDay];
    box.replaceChildren(el('div', { className: 'day-head' }, el('h3', { textContent: d.title }), el('p', { textContent: d.focus })),
      ...(d.rest ? [el('div', { className: 'm-notes', textContent: '😴 يوم راحة: النوم والأكل الكويس والمشي الخفيف هم تمرينك النهارده.' })]
        : d.exercises.map((e, i) => el('div', { className: 'ex' }, el('i', { textContent: i + 1 }),
          el('div', {}, el('b', { textContent: e.name }), ...(e.note ? [el('small', { textContent: e.note })] : [])),
          ...(e.sets ? [el('span', { className: 'sets', textContent: e.sets })] : [])))),
      el('p', { className: 'fine', textContent: view.warmup }));
    const nxt = view.days[view.next_index];
    btn.hidden = !nxt; if (nxt) btn.textContent = '✅ خلّصت تمرين «' + nxt.title.replace(/^اليوم \d+\s*—\s*/, '') + '»';
  }
  $('goal-note').textContent = view.goal_note;
  $('logs').replaceChildren(...(view.recent_logs.length ? view.recent_logs.map(l => el('span', { textContent: l.day_title.replace(/^اليوم \d+\s*—\s*/, '') + ' • ' + when(l.created_at) }))
    : [el('span', { textContent: 'لسه ما سجلتش تمارين. أول تمرين النهارده؟ 💪' })]));
}
function renderMeals() {
  $('meals').replaceChildren(...view.meals.map(m => el('div', { className: 'meal' }, el('b', { textContent: m.title }), el('ul', {}, ...m.items.map(i => el('li', { textContent: i }))))));
  $('meal-note').textContent = view.meal_note;
}

$('done-btn').onclick = async () => {
  const st = $('done-status'), btn = $('done-btn'); btn.disabled = true; st.className = ''; st.textContent = '';
  try {
    view = await api('/api/member/workout/done', { method: 'POST' });
    selDay = view.next_index ?? 0; renderHead(); renderWorkout(); st.textContent = 'برافو! اتسجّل التمرين 🔥';
  } catch (e) { if (e.status === 401) return logout('انتهت الجلسة، ادخل بالكود من جديد.'); st.className = 'err'; st.textContent = e.message; }
  btn.disabled = false;
};

// ---------- شات الكوتش ----------
function addMsg(m) {
  const log = $('coach-log');
  if (log.dataset.empty) { log.replaceChildren(); delete log.dataset.empty; }
  log.append(el('div', { className: 'cm ' + (m.sender === 'member' ? 'user' : 'assistant') }, m.content, el('time', { textContent: when(m.created_at) })));
  lastMsg = Math.max(lastMsg, m.id); log.scrollTop = log.scrollHeight;
}
async function fetchMessages(reset = false) {
  if (reset) { lastMsg = 0; $('coach-log').replaceChildren(); }
  const d = await api('/api/member/messages?after=' + lastMsg);
  if (!lastMsg && !d.messages.length) { const log = $('coach-log'); log.replaceChildren(el('p', { className: 'muted', textContent: 'ابدأ المحادثة مع الكوتش: اسأل عن تمرين، أكل، أو عدّل برنامجك 💪' })); log.dataset.empty = '1'; }
  d.messages.forEach(addMsg);
}
$('coach-form').onsubmit = async e => {
  e.preventDefault(); const inp = $('coach-input'), st = $('coach-status'), text = inp.value.trim();
  if (!text) return; $('coach-send').disabled = true; st.textContent = '';
  try { await api('/api/member/messages', { method: 'POST', body: JSON.stringify({ content: text }) }); inp.value = ''; await fetchMessages(); }
  catch (x) { if (x.status === 401) return logout('انتهت الجلسة، ادخل بالكود من جديد.'); st.textContent = x.message; }
  $('coach-send').disabled = false; inp.focus();
};

// ---------- التبويبات والتحديث الدوري ----------
document.querySelectorAll('[data-mtab]').forEach(b => b.onclick = async () => {
  tab = b.dataset.mtab;
  document.querySelectorAll('[data-mtab]').forEach(x => x.classList.toggle('on', x === b));
  ['workout', 'meals', 'gym', 'coach'].forEach(t => $('mp-' + t).hidden = t !== tab);
  if (tab === 'gym') { try { await loadCards(); } catch (e) { if (e.status === 401) logout('انتهت الجلسة.'); } }
  if (tab === 'coach') { setBadge(0); try { await fetchMessages(true); } catch (e) { if (e.status === 401) logout('انتهت الجلسة.'); } $('coach-input').focus(); }
});
async function tick() {
  if (document.hidden || !token) return;
  try {
    if (tab === 'coach') await fetchMessages();
    else { const v = await api('/api/member/me'); setBadge(v.coach_unread); renderSessions(v); renderClub(v.club); }
  } catch (e) { if (e.status === 401) logout('انتهت الجلسة، ادخل بالكود من جديد.'); }
}

async function load() {
  try {
    view = await api('/api/member/me');
    $('login-box').hidden = true; $('app').hidden = false; $('logout').hidden = false;
    selDay = view.next_index ?? 0; renderHead(); renderWorkout(); renderMeals();
    const a = view.attendance, box = $('m-attend');
    const lines = [`📅 حضورك: ${a.week} آخر 7 أيام • ${a.month} آخر 30 يوم • ${a.total} الإجمالي`,
      a.last_weight ? `⚖️ وزنك: من ${a.first_weight} إلى ${a.last_weight} كجم` : '',
      ...a.recent.slice(0, 10).map(r => new Date(r.at.replace(' ', 'T') + 'Z').toLocaleString('ar-EG', { dateStyle: 'full', timeStyle: 'short' }))];
    box.replaceChildren(...lines.filter(Boolean).map(t => Object.assign(document.createElement('div'), { textContent: t })));
    box.hidden = false;
    renderSessions(view); renderClub(view.club);
    clearInterval(timer); timer = setInterval(tick, 10000);
  } catch (e) { logout(e.status === 401 ? 'سجّل الدخول بكودك.' : e.message); }
}
if (token) load().then(() => { const b = document.querySelector('[data-mtab="' + location.hash.slice(1) + '"]'); if (b && view) b.click(); });
