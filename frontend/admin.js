'use strict';
const $ = id => document.getElementById(id);
const KEY = '4ma_admin_token';
let token = sessionStorage.getItem(KEY) || '';
let role = ''; 
const LABELS = { gym_name: 'اسم الجيم', location: 'العنوان', map_url: 'رابط الخريطة (Google Maps)', instagram: 'إنستجرام (بدون @)',
  facebook: 'رابط صفحة فيسبوك',telegram: 'يوزر تليجرام (بدون @)', hours: 'المواعيد', prices: 'الأسعار والاشتراكات', offers: 'العروض', phone: 'رقم الهاتف', whatsapp: 'رقم واتساب (بصيغة دولية 20100...)',
  payment_info: 'رقم التحويل (فودافون كاش) — بيظهر في «عايز أشترك»', instapay: 'إنستاباي — بيظهر في «عايز أشترك»' };

const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); kids.forEach(k => n.append(k)); return n; };
async function api(url, opts = {}) {
  opts.headers = { ...(opts.headers || {}), Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' };
  const r = await fetch(url, opts);
  if (!r.ok) { const d = await r.json().catch(() => ({})); throw Object.assign(new Error(typeof d.detail === 'string' ? d.detail : 'بيانات غير صحيحة'), { status: r.status }); }
  return r;
}
function doneBox(kind, id, after, checked = false) {
  const box = el('input', { type: 'checkbox', checked });
  box.onchange = guard(async () => {
    await api('/api/admin/done', { method: 'POST', body: JSON.stringify({ kind, id, done: box.checked }) });
    await after(); refreshInbox();
  });
  return el('label', { className: 'done-box', onclick: e => e.stopPropagation() }, box, ' تم');
}
function leadRows(list) {
  $('leads').replaceChildren(...(list.length ? list.map(x => {
    const tr = el('tr', {}, ...[x.name, x.phone, x.goal || '—', x.created_at].map(t => el('td', { textContent: t })));
    tr.append(el('td', {}, doneBox('lead', x.id, () => tr.remove())));
    return tr;
  }) : [el('tr', {}, el('td', { colSpan: 5, textContent: 'لا توجد طلبات تواصل حالياً.' }))]));
}
const json = async (url, opts) => (await api(url, opts)).json();
function logout(msg = '') {
  sessionStorage.removeItem(KEY); token = '';
  if (role) { sessionStorage.setItem('4ma_flash', msg); location.reload(); return; }  
  $('login-box').hidden = false; $('dashboard').hidden = true; $('logout').hidden = true; $('role-pill').hidden = true; $('login-status').textContent = msg;
}
$('logout').onclick = () => logout();

$('login-form').onsubmit = async e => {
  e.preventDefault(); $('login-status').textContent = 'جارٍ التحقق...';
  try {
    const r = await fetch('/api/admin/login', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: $('username').value, password: $('password').value }) });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || 'تعذر تسجيل الدخول');
    token = d.token; sessionStorage.setItem(KEY, token); $('password').value = ''; $('login-status').textContent = ''; load();
  } catch (x) { $('login-status').textContent = x.message; }
};

const activeTab = () => document.querySelector('.tab.on')?.dataset.tab;
const showTab = k => document.querySelector(`.tab[data-tab="${k}"]`)?.click();
function tabsInit() {
document.querySelectorAll('.tab').forEach(t => t.onclick = () => {
  document.querySelectorAll('.tab').forEach(x => x.classList.toggle('on', x === t));
  document.querySelectorAll('.pane').forEach(p => p.hidden = p.id !== 'pane-' + t.dataset.tab);
  t.scrollIntoView?.({ inline: 'center', block: 'nearest' });
  const k = t.dataset.tab;
  if (k === 'analytics') loadAnalytics(); if (k === 'cards') loadCards(); if (k === 'unanswered') loadUnanswered();
  if (k === 'convs') loadConvs(); if (k === 'members') loadMembers();
});
}
tabsInit();
const guard = fn => async (...a) => { try { return await fn(...a); } catch (e) { if (e.status === 401) logout('انتهت الجلسة، سجّل الدخول من جديد.'); else alert(e.message); } };
const quiet = fn => async (...a) => { try { return await fn(...a); } catch (e) { if (e.status === 401) logout('انتهت الجلسة، سجّل الدخول من جديد.'); } };

async function loadFaq() {
  const rows = await json('/api/admin/faq');
  $('faq-list').replaceChildren(...(rows.length ? rows.map(r => el('div', { className: 'item' },
    el('b', { textContent: r.question }), el('p', { textContent: r.answer }),
    el('small', { className: 'muted', textContent: r.keywords ? 'كلمات: ' + r.keywords : '' }),
    el('div', { className: 'row' },
      el('button', { className: 'mini', textContent: 'تعديل', onclick: () => editFaq(r) }),
      el('button', { className: 'mini', textContent: 'حذف', onclick: guard(async () => { if (confirm('حذف هذا السؤال؟')) { await api('/api/admin/faq/' + r.id, { method: 'DELETE' }); loadFaq(); } }) }))))
    : [el('p', { className: 'muted', textContent: 'لا توجد أسئلة بعد. أضف أول سؤال.' })]));
}
function editFaq(r) {
  $('faq-id').value = r.id; $('faq-q').value = r.question; $('faq-a').value = r.answer; $('faq-k').value = r.keywords || '';
  $('faq-cancel').hidden = false; $('faq-q').focus(); window.scrollTo({ top: 0, behavior: 'smooth' });
}
let pendingFrom = null; 
function resetFaq() { $('faq-form').reset(); $('faq-id').value = ''; $('faq-cancel').hidden = true; pendingFrom = null; $('faq-send-wrap').hidden = true; }
$('faq-cancel').onclick = resetFaq;
$('faq-form').onsubmit = guard(async e => {
  e.preventDefault();
  const id = $('faq-id').value, payload = { question: $('faq-q').value, answer: $('faq-a').value, keywords: $('faq-k').value };
  const fromUn = !id && pendingFrom;
  if (fromUn) { payload.from_message = pendingFrom; payload.send_to_customer = $('faq-send').checked; }
  await api('/api/admin/faq' + (id ? '/' + id : ''), { method: id ? 'PUT' : 'POST', body: JSON.stringify(payload) });
  resetFaq(); $('faq-status').textContent = 'تم الحفظ ✓'; loadFaq(); loadStats(); refreshInbox();
  if (fromUn) showTab('unanswered');  
});


const utc = t => new Date(String(t).replace(' ', 'T') + 'Z');
const hm = { hour: '2-digit', minute: '2-digit' };
const fmtWhen = t => { if (!t) return ''; const d = utc(t); return d.toDateString() === new Date().toDateString() ? d.toLocaleTimeString('ar-EG', hm) : d.toLocaleDateString('ar-EG', { day: 'numeric', month: 'short' }) + ' ' + d.toLocaleTimeString('ar-EG', hm); };
const CH_ICON = { website: '🌐', telegram: '✈️', whatsapp: '💬', facebook: '✉️', instagram: '📸' };
const chLabel = c => `${CH_ICON[c] || ''} ${CH_N[c] || c}`;
const convTitle = r => (r.name && r.name !== r.external_id) ? r.name : r.channel === 'website' ? 'زائر الموقع #' + r.id : (r.external_id || 'محادثة #' + r.id);
const setBadge = (id, n) => { const b = $(id); if (!b) return; b.hidden = !n; b.textContent = n; };

async function refreshInbox() {  
  if (role !== 'owner') return;
  await quiet(async () => {
    const d = await json('/api/admin/inbox-counts');
    setBadge('conv-badge', d.unread); setBadge('un-badge', d.pending); setBadge('fb-badge', d.fb); setBadge('pay-badge', d.pay);
    document.title = (d.unread + d.pending ? `(${d.unread + d.pending}) ` : '') + 'إدارة 4MA';
  })();
}

async function unansweredRender() {
  const rows = await json('/api/admin/unanswered');
  $('unanswered-list').replaceChildren(...(rows.length ? rows.map(r => el('div', { className: 'item' },
    el('p', { className: 'un-q', textContent: r.question || '—' }),
    el('div', { className: 'un-meta' }, el('span', { className: 'pill', textContent: chLabel(r.channel) }),
      ...(r.name ? [el('span', { className: 'pill', textContent: r.name })] : []), el('span', { className: 'pill', textContent: fmtWhen(r.created_at) })),
    el('div', { className: 'row gap' },
      el('button', { type: 'button', className: 'mini', textContent: '💬 رد على العميل', onclick: () => { showTab('convs'); openConv(r.conversation_id); } }),
      el('button', { type: 'button', className: 'mini', textContent: '📚 أضف كسؤال شائع', onclick: () => {
        showTab('faq'); resetFaq(); $('faq-q').value = r.question || ''; pendingFrom = r.id;
        $('faq-send-wrap').hidden = false; $('faq-send').checked = true; $('faq-cancel').hidden = false; $('faq-a').focus(); } }),
      doneBox('q', r.id, unansweredRender))))
    : [el('p', { className: 'muted', textContent: 'ممتاز! مفيش أسئلة مستنية ردك.' })]));
}
const loadUnanswered = guard(async () => { await unansweredRender(); refreshInbox(); });


let curConv = null;
const convUI = {};
async function convListRender() {
  const rows = await json('/api/admin/conversations');
  $('conv-list').replaceChildren(...(rows.length ? rows.map(r => {
    const unread = r.id === curConv && activeTab() === 'convs' ? 0 : r.unread;
    const it = el('div', { className: 'item conv' + (unread ? ' unread' : '') + (curConv === r.id ? ' sel' : '') },
      el('div', { className: 'top' }, el('b', { textContent: convTitle(r) }), el('time', { textContent: fmtWhen(r.last_at) })),
      el('div', { className: 'snip', textContent: r.last_user || '—' }),
      el('div', { className: 'tags' }, doneBox('conv', r.id, convListRender), el('span', { className: 'pill', textContent: chLabel(r.channel) }),
        ...(r.join_code ? [el('span', { className: 'pill warn', textContent: '🎫 اشتراك ' + r.join_code })] : []),
        ...(unread ? [el('span', { className: 'pill red', textContent: unread + ' جديد' })] : []),
        ...(r.pending ? [el('span', { className: 'pill warn', textContent: '⚠️ محتاج ردك' })] : []),
        ...(r.human ? [el('span', { className: 'pill ok', textContent: '👤 إنت ماسكها' })] : [])));
    it.onclick = () => openConv(r.id);
    return it;
  }) : [el('p', { className: 'muted', textContent: 'لسه مفيش محادثات.' })]));
}
const loadConvs = guard(convListRender);
$('conv-refresh').onclick = () => { loadConvs(); refreshInbox(); };
$('conv-clear').onclick = guard(async () => {
  if (!confirm('مسح كل المحادثات نهائياً؟ مش هتقدر ترجعها.')) return;
  await api('/api/admin/conversations', { method: 'DELETE' });
  curConv = null; $('inbox').classList.remove('chat-open'); await convListRender(); refreshInbox(); loadStats();
});

function buildConvView() {
  const title = el('b'), sub = el('small'), state = el('div', { className: 'ci-actions' });
  const back = el('button', { type: 'button', className: 'mini back-btn', textContent: '← كل المحادثات', onclick: () => { curConv = null; $('inbox').classList.remove('chat-open'); loadConvs(); } });
  const head = el('div', { className: 'ci-head' }, el('div', {}, title, sub), el('div', { className: 'ci-actions' }, back, state,
    el('button', { type: 'button', className: 'mini', textContent: '🗑 مسح المحادثة', onclick: guard(async () => {
      if (!curConv || !confirm('مسح المحادثة دي نهائياً؟')) return;
      await api('/api/admin/conversations/' + curConv, { method: 'DELETE' });
      curConv = null; $('inbox').classList.remove('chat-open'); await convListRender(); refreshInbox(); loadStats(); }) })));
  const log = el('div', { className: 'convo' }), note = el('div', { className: 'ci-note muted', role: 'status' });
  const input = el('textarea', { rows: 2, maxLength: 1500, placeholder: 'اكتب ردك للعميل…  (Enter للإرسال • Shift+Enter سطر جديد)', ariaLabel: 'ردك للعميل' });
  const sendBtn = el('button', { className: 'btn gold', textContent: 'إرسال' });
  const form = el('form', { className: 'ci-compose' }, input, sendBtn);
  input.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });
  form.onsubmit = guard(async e => {
    e.preventDefault();
    const text = input.value.trim(); if (!text || !curConv) return;
    sendBtn.disabled = true; note.className = 'ci-note muted'; note.textContent = 'جارٍ الإرسال…';
    try {
      const r = await json(`/api/admin/conversations/${curConv}/reply`, { method: 'POST', body: JSON.stringify({ content: text }) });
      input.value = ''; note.className = 'ci-note ' + (r.delivered === false ? 'err' : 'ok'); note.textContent = r.note;
      await drawConv(true); convListRender(); refreshInbox();
    } catch (err) { note.className = 'ci-note err'; note.textContent = err.message; throw err; }
    finally { sendBtn.disabled = false; input.focus(); }
  });
  Object.assign(convUI, { nodes: [head, log, note, form], title, sub, state, log, note, input, sig: '' });
}

async function drawConv(forceScroll = false) {
  const id = curConv, u = convUI;
  if (!id || !u.log) return;
  const d = await json('/api/admin/conversations/' + id);
  if (id !== curConv) return;
  const c = d.conversation;
  u.title.textContent = convTitle(c); u.sub.textContent = `${chLabel(c.channel)} • بدأت ${fmtWhen(c.created_at)}`;
  u.state.replaceChildren(el('span', { className: 'pill ' + (c.human ? 'ok' : ''), textContent: c.human ? '👤 المساعد ساكت وإنت ماسك المحادثة' : '🤖 المساعد الآلي شغّال' }),
    ...(c.human ? [el('button', { type: 'button', className: 'mini', textContent: 'رجّع المساعد', onclick: guard(async () => {
      await api(`/api/admin/conversations/${id}/bot`, { method: 'POST', body: JSON.stringify({ on: true }) }); await drawConv(); convListRender(); }) })] : []));
  const sig = d.messages.length + ':' + (d.messages.length ? d.messages[d.messages.length - 1].id : 0);
  if (sig === u.sig) return;
  const stick = forceScroll || !u.sig || u.log.scrollHeight - u.log.scrollTop - u.log.clientHeight < 90;
  u.sig = sig;
  const WHO = { assistant: '🤖 المساعد', admin: '👤 فريق 4MA (إنت)' };
  u.log.replaceChildren(...d.messages.map(m => el('div', { className: 'cm ' + m.role },
    ...(WHO[m.role] ? [el('span', { className: 'who', textContent: WHO[m.role] })] : []),
    m.content + (m.rating > 0 ? ' 👍' : m.rating < 0 ? ' 👎' : '') + (m.role === 'assistant' && m.answered === 0 ? ' ⚠️ (مش متأكد — اتحوّل للإدارة)' : ''),
    el('time', { textContent: fmtWhen(m.created_at) }))));
  if (stick) u.log.scrollTop = u.log.scrollHeight;
}

async function openConv(id) {
  curConv = id;
  if (!convUI.log) buildConvView();
  $('conv-view').replaceChildren(...convUI.nodes);
  $('inbox').classList.add('chat-open');
  convUI.sig = ''; convUI.note.textContent = ''; convUI.input.value = '';
  await guard(() => drawConv(true))();
  convListRender().catch(() => {}); refreshInbox();
  if (!matchMedia('(max-width:800px)').matches) convUI.input.focus();
}


setInterval(() => {
  if (document.hidden || !token || $('dashboard').hidden) return;
  refreshInbox();
  const k = activeTab();
  if (k === 'convs') { quiet(convListRender)(); quiet(drawConv)(); }
  if (k === 'unanswered') quiet(unansweredRender)();
}, 8000);

async function loadStats() {  
  return json('/api/admin/stats');
}

function applyRole() {
  document.querySelectorAll(role === 'coach' ? '[data-role="owner"]' : '[data-role="coach"]').forEach(n => n.remove());
  const pill = $('role-pill'); pill.hidden = false; pill.textContent = role === 'coach' ? '🧢 الكوتش' : '👑 صاحب الجيم';
  document.querySelectorAll('.tab').forEach(x => x.classList.toggle('on', x.dataset.tab === 'analytics'));
  document.querySelectorAll('.pane').forEach(x => x.hidden = x.id !== 'pane-analytics');
}

async function load() {
  try {
    role = (await json('/api/admin/whoami')).role;
    $('login-box').hidden = true; $('dashboard').hidden = false; $('logout').hidden = false;
    applyRole();
    if (role === 'owner') {
      const d = await loadStats();
      $('settings').replaceChildren(...Object.keys(LABELS).map(k => {
        const area = el('textarea', { id: 'set-' + k, value: d.settings[k] ?? '', maxLength: 2000 });
        const btn = el('button', { type: 'button', className: 'btn outline', textContent: 'حفظ' });
        const note = el('small', { className: 'muted' });
        let timer;
        const save = async () => { clearTimeout(timer);
          try { await api('/api/admin/settings/' + k, { method: 'PUT', body: JSON.stringify({ value: area.value }) }); note.textContent = 'تم الحفظ ✓'; } catch (err) { note.textContent = err.message; } };
        area.oninput = () => { note.textContent = 'جاري الحفظ…'; clearTimeout(timer); timer = setTimeout(save, 800); };
        area.onchange = btn.onclick = save;
        return el('div', { className: 'setting' }, el('label', { htmlFor: 'set-' + k, textContent: LABELS[k] }), area, el('div', { className: 'row' }, btn, note));
      }));
      leadRows(d.recent_leads);
      await loadFaq();
    }
    loadAnalytics(); loadMembers(); refreshInbox();
  } catch (e) { logout(e.status === 401 ? 'انتهت الجلسة، سجّل الدخول من جديد.' : e.message); }
}

const SYS_N = { ppl: 'Push / Pull / Legs', arnold: 'Arnold Split', pt: 'مدرب خاص' };
const GOAL_N = { fat: 'تخسيس', muscle: 'تضخيم', fit: 'لياقة' };
const CH_N = { website: 'الموقع', whatsapp: 'واتساب', messenger: 'ماسنجر', facebook: 'ماسنجر', instagram: 'إنستجرام', telegram: 'تليجرام' };
const shortDay = d => d.slice(8) + '/' + d.slice(5, 7);
const statBox = (label, n, cls = '', go = '') => el(go ? 'button' : 'div', { className: 'stat ' + cls + (go ? ' link' : ''), ...(go ? { type: 'button', onclick: typeof go === 'function' ? go : () => showTab(go) } : {}) },
  el('b', { textContent: n }), el('span', { textContent: label }));
const statGroup = (title, ...tiles) => el('div', { className: 'stat-group' }, el('h4', { textContent: title }), el('div', { className: 'stats-grid' }, ...tiles));
const block = (title, ...kids) => el('div', { className: 'an-block' }, el('h4', { textContent: title }), ...kids);
const empty = t => el('p', { className: 'muted', textContent: t });

function barChart(title, series, onPick) {
  const max = Math.max(1, ...series.map(x => x.n));
  const cols = series.map(x => {
    const bar = el('i', { className: 'bar' }); bar.style.height = Math.round(x.n / max * 100) + '%';
    const col = el('div', { className: 'col' + (onPick ? ' pick' : ''), title: `${x.day}: ${x.n}` }, el('span', { className: 'val', textContent: x.n || '' }), el('div', { className: 'bar-wrap' }, bar), el('small', { textContent: shortDay(x.day) }));
    if (onPick) col.onclick = () => onPick(x);
    return col;
  });
  return block(title, el('div', { className: 'chart' }, ...cols));
}
function hbars(title, entries, onPick) {  // كل عنصر: [الاسم، العدد، قيمة للاختيار]
  const list = entries.filter(e => e[1] > 0), max = Math.max(1, ...list.map(e => e[1]));
  return block(title, ...(list.length ? list.map(([label, n, key]) => {
    const fill = el('i'); fill.style.width = Math.round(n / max * 100) + '%';
    const row = el('div', { className: 'hrow' + (onPick ? ' pick' : '') }, el('span', { textContent: label }), el('div', { className: 'track' }, fill), el('b', { textContent: n }));
    if (onPick) row.onclick = () => onPick(key ?? label, label);
    return row;
  }) : [empty('لا توجد بيانات بعد.')]));
}
const scrollToId = id => $(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
const goMember = async (id, focus) => { document.querySelector('[data-tab=members]').click(); await openMember(id); if (focus) scrollToId(focus); };
function nameList(rows, textOf, focus) {
  return rows.length ? el('div', { className: 'name-list' }, ...rows.map(r => el('button', { type: 'button', className: 'name-chip',
    onclick: () => focus || role !== 'owner' ? goMember(r.id, focus) : drillOne(r.id) },
    el('b', { textContent: r.name }), el('small', { textContent: textOf(r) })))) : null;
}
const daysAgo = s => { if (!s) return 'ما سجّلش تمرين لسه'; const d = Math.floor((Date.now() - new Date(s.replace(' ', 'T') + 'Z')) / 864e5); return d <= 0 ? 'النهارده' : `من ${d} يوم`; };

// ---------- تحليل أي رقم (لصاحب الجيم): أرقام + رسوم بيانية + الأشخاص ----------
const within = (s, days) => !!s && Date.now() - new Date(s.replace(' ', 'T') + 'Z') <= days * 864e5;
const M = {  // المقياس اللي بيترتب ويترسم بيه كل تحليل
  month: ['حصص آخر 30 يوم', r => r.month], total: ['إجمالي الحصص', r => r.total], streak: ['أسابيع الالتزام', r => r.streak],
  workouts: ['التمارين المسجّلة', r => r.workouts], unread: ['رسايل جديدة', r => r.unread], left: ['الحصص الفاضلة', r => r.sessions.left || 0],
  days: ['الأيام الباقية في الاشتراك', r => r.sub.days_left > 0 ? r.sub.days_left : 0],
};
const DRILLS = {
  active: ['متدربين نشطين', r => r.active, 'month'],
  fresh: ['متدربين جدد (30 يوم)', r => within(r.created_at, 30), 'month'],
  trained: ['متدربين تمرّنوا الأسبوع ده', r => within(r.last_workout, 7), 'workouts'],
  workouts: ['تمارين آخر 7 أيام: مين اتمرّن', r => within(r.last_workout, 7), 'workouts'],
  unread: ['متدربين بعتوا رسايل جديدة', r => r.unread > 0, 'unread'],
  subOk: ['اشتراكات سارية', r => r.active && r.sub.state === 'active', 'days'],
  subSoon: ['اشتراكات قاربت تخلص', r => r.active && r.sub.state === 'soon', 'days'],
  subEnd: ['اشتراكات منتهية', r => r.active && r.sub.state === 'expired', 'month'],
  subNone: ['بدون تاريخ اشتراك', r => r.active && r.sub.state === 'none', 'month'],
  sesAll: ['متدربين عندهم باقة حصص', r => r.active && r.sessions.total > 0, 'left'],
  sesLow: ['حصص قربت تخلص أو خلصت', r => r.active && ['low', 'done'].includes(r.sessions.state), 'left'],
};
const drillBox = el('dialog', { className: 'drill' });
document.body.append(drillBox);
drillBox.onclick = e => { if (e.target === drillBox) drillBox.close(); };
function personCard(r, lifts) {
  const act = (text, focus) => el('button', { type: 'button', className: 'mini', textContent: text, onclick: () => { drillBox.close(); goMember(r.id, focus); } });
  const best = Object.entries(r.best).map(([k, v]) => `${lifts[k]} ${v}`).join(' • ');
  const lines = [`🔑 الكود: \u2066${r.code_display}\u2069`, `📱 الموبايل: ${r.phone || 'مش مسجل'}`, `🏋️ ${SYS[r.system]} • ${GOALS[r.goal]} • ${r.workouts} تمرين`,
    `📅 الحضور: ${r.total} إجمالي • ${r.month} آخر 30 يوم • آخر مرة: ${r.last_visit ? fmtDate(r.last_visit) : 'لسه'}`, `🔥 الالتزام: ${r.streak} أسبوع ورا بعض`,
    `🎫 ${r.sub.plan || 'بدون نوع اشتراك'} — ${subText(r.sub)}`, `🎟️ ${sesText(r.sessions)}`,
    ...(r.weights.length ? [`⚖️ الوزن: من ${r.weights[0]} إلى ${r.weights.at(-1)} كجم`] : []), ...(best ? [`💪 ${best} (كجم)`] : []),
    ...(r.badges.length ? [`🏅 ${r.badges.join(' • ')}`] : [])];
  return el('div', { className: 'item' }, el('b', { textContent: r.name + (r.active ? '' : ' (موقوف)') }), el('p', { textContent: lines.join('\n') }),
    barChart('حضوره آخر 8 أسابيع', r.weekly.map(w => ({ day: w.from, n: w.n }))),
    el('div', { className: 'row' }, act('👤 بياناته', ''), act('💬 الشات', 'm-chat'), act('🎫 الاشتراك', 'm-sub-box'), act('🎟️ الحصص', 'm-ses')));
}
async function drill(title, filter, metric = 'month') {
  await guard(async () => {
    const d = await json('/api/admin/analysis'), rows = d.members.filter(filter), [label, get] = M[metric];
    rows.sort((a, b) => get(b) - get(a));
    const sum = f => rows.reduce((a, r) => a + f(r), 0), avg = f => rows.length ? Math.round(sum(f) / rows.length * 10) / 10 : 0;
    const group = rows.length ? rows[0].weekly.map((w, i) => ({ day: w.from, n: sum(r => r.weekly[i].n) })) : [];
    drillBox.replaceChildren(
      el('div', { className: 'row-between' }, el('h3', { className: 'sec', textContent: `${title} (${rows.length})` }),
        el('button', { type: 'button', className: 'mini', textContent: '✕ إغلاق', onclick: () => drillBox.close() })),
      ...(rows.length ? [
        el('div', { className: 'stats-grid' }, statBox('عدد الأشخاص', rows.length), statBox('حصص آخر 30 يوم', sum(r => r.month)),
          statBox('متوسط الحصص للفرد', avg(r => r.month)), statBox('متوسط أسابيع الالتزام', avg(r => r.streak))),
        el('div', { className: 'an-grid' }, barChart('حضورهم آخر 8 أسابيع', group), hbars(label + ' لكل شخص', rows.map(r => [r.name, get(r)]))),
        el('div', { className: 'drill-list' }, ...rows.map(r => personCard(r, d.lifts)))] : [empty('مفيش حد في القايمة دي.')]));
    if (!drillBox.open) drillBox.showModal();
    drillBox.scrollTop = 0;
  })();
}
const drillOne = (id, metric) => drill('تحليل متدرب', r => r.id === +id, metric);

async function loadAnalytics() {
  await guard(async () => {
    const a = await json('/api/admin/analytics'), box = $('analytics'), own = a.role === 'owner';
    const unread = a.coach_chat.unread_from_members;
    const d = k => own ? () => drill(...DRILLS[k]) : '';
    const parts = [statGroup('🏋️ المتدربين', statBox('متدربين نشطين', a.members.active, '', d('active')), statBox('متدربين جدد (30 يوم)', a.members.new_30d, '', d('fresh')),
      statBox('متدربين تمرّنوا الأسبوع ده', a.workouts.active_members_7d, '', d('trained')), statBox('تمارين آخر 7 أيام', a.workouts.last_7d, '', d('workouts')),
      statBox('رسائل متدربين جديدة', unread, unread ? 'hot' : '', own ? d('unread') : 'members'))];
    if (own) {
      const c = a.chat, sb = a.subscriptions;
      parts.push(statGroup('💬 العملاء والمساعد', statBox('محادثات فيها رسائل جديدة', c.unread_convs, c.unread_convs ? 'hot' : '', 'convs'),
        statBox('أسئلة تنتظر ردك', c.pending, c.pending ? 'hot' : '', 'unanswered'), statBox('محادثات (7 أيام)', c.conversations_7d),
        statBox('طلبات تواصل (7 أيام)', a.leads.last_7d, '', 'leads')));
      parts.push(statGroup('🎫 الاشتراكات', statBox('اشتراكات سارية', sb.active, '', d('subOk')), statBox('اشتراكات قاربت تخلص', sb.soon.length, sb.soon.length ? 'hot' : '', d('subSoon')),
        statBox('اشتراكات منتهية', sb.expired.length, sb.expired.length ? 'hot' : '', d('subEnd')), statBox('بدون تاريخ اشتراك', sb.none, '', d('subNone')),
        statBox('حصص قربت/خلصت', a.sessions.length, a.sessions.length ? 'hot' : '', d('sesLow')), statBox('باقات الحصص', '🎟️', '', d('sesAll'))));
    }
    const charts = [barChart('التمارين المسجّلة — آخر 14 يوم', a.workouts.daily,
      own ? x => drill(`اللي اتمرنوا يوم ${fmtDate(x.day)}`, r => r.workout_days.includes(x.day), 'workouts') : null)];
    if (own) charts.push(barChart('طلبات التواصل — آخر 14 يوم', a.leads.daily, () => showTab('leads')));
    parts.push(el('div', { className: 'an-grid' }, ...charts));

    if (own) {
      const s = a.subscriptions, subKids = [];
      const soon = nameList(s.soon, r => r.days_left === 0 ? 'ينتهي النهارده' : `باقي ${r.days_left} يوم`, 'm-sub-box');
      const exp = nameList(s.expired, r => `انتهى من ${-r.days_left} يوم`, 'm-sub-box');
      subKids.push(el('h5', { textContent: '🟠 قاربت تنتهي (7 أيام)' }), soon || empty('مفيش.'), el('h5', { textContent: '🔴 منتهية' }), exp || empty('مفيش.'));
      parts.push(el('div', { className: 'an-grid' }, block('الاشتراكات', ...subKids), block('🎟️ حصص قربت تخلص أو خلصت', nameList(a.sessions, r => r.left ? `فاضل ${r.left} من ${r.total}` : 'خلصت', 'm-ses') || empty('مفيش.')), hbars('المتدربين حسب الاشتراك', Object.entries(s.plans), plan => drill(`اشتراك: ${plan}`, r => r.active && r.sub.plan === plan, 'days'))));
    }
    parts.push(el('div', { className: 'an-grid' },
      block('🏆 الأكتر التزاماً (آخر 30 يوم)', nameList(a.top_members, r => r.n + ' تمرين') || empty('لسه مفيش تمارين مسجّلة.')),
      block('⏳ محتاجين متابعة (بدون تمرين 7 أيام+)', nameList(a.inactive_members, r => daysAgo(r.last_workout)) || empty('كله ملتزم 👏'))));
    parts.push(el('div', { className: 'an-grid' },
      hbars('المتدربين حسب النظام', Object.entries(a.systems).map(([k, v]) => [SYS_N[k] || k, v, k]),
        own ? (k, name) => drill(`نظام ${name}`, r => r.active && r.system === k) : null),
      hbars('المتدربين حسب الهدف', Object.entries(a.goals).map(([k, v]) => [GOAL_N[k] || k, v, k]),
        own ? (k, name) => drill(`هدف: ${name}`, r => r.active && r.goal === k) : null)));
    if (own) {
      const c = a.chat;
      parts.push(el('div', { className: 'an-grid' },
        hbars('المحادثات حسب القناة', Object.entries(c.channels).map(([k, v]) => [CH_N[k] || k, v]), () => showTab('convs')),
        block('جودة ردود المساعد', el('p', { className: 'muted', textContent: `نسبة الأسئلة اللي اتجاوبت: ${c.answer_rate === null ? '—' : c.answer_rate + '%'}` }),
          el('p', { className: 'muted', textContent: `👍 ${c.likes}  •  👎 ${c.dislikes}  •  بدون إجابة: ${c.unanswered}` }),
          el('p', { className: 'muted', textContent: `الخانات المعروضة: ${a.cards.visible} من ${a.cards.total}` }))));
    }
    if (own) {
      const k = a.club;
      const lifts = Object.entries(k.lifts).map(([key, label]) => {
        const rows = k.records.filter(r => r.lift === key).slice(0, 5);
        return el('div', {}, el('h5', { textContent: label }), nameList(rows, r => r.kg + ' كجم') || empty('لسه مفيش.'));
      });
      parts.push(el('h3', { className: 'sec', textContent: '🎯 تحفيز المتدربين' }),
        el('div', { className: 'an-grid' }, hbars('🔥 أسابيع الالتزام ورا بعض', k.streaks.map(p => [p.name, p.streak, p.id]), id => drillOne(id, 'streak')),
          el('div', {}, hbars('🏆 أبطال الشهر (حصص آخر 30 يوم)', k.leaders.map(p => [p.name, p.n, p.id]), id => drillOne(id, 'month')),
          el('button', { type: 'button', className: 'btn outline', textContent: '📊 تحليل كل الأبطال',
            onclick: () => drill('أبطال الشهر', r => k.leaders.some(p => p.id === r.id), 'month') }))),
        el('div', { className: 'an-grid' }, block('🏅 الأوسمة', hbars('', k.badges.map(b => [`${b.icon} ${b.name}`, b.count, b.name]), name => drill(`وسام: ${name}`, r => r.active && r.badges.includes(name), 'total')),
            nameList(k.badge_holders, p => p.badges.join(' ')) || empty('لسه مفيش.')),
          block('⚖️ تغيّر الوزن', nameList(k.weights, p => `من ${p.first} إلى ${p.last} كجم`) || empty('محتاج وزنين على الأقل لكل متدرب.'))),
        block('💪 الأرقام القياسية', ...lifts));
    }
    box.replaceChildren(...parts);
  })();
}
$('an-refresh').onclick = () => loadAnalytics();

let CARD_CATS = {};
const CAT_ICON = { prices: '💰', subscriptions: '🎫', training: '🏋️', offers: '🔥', cafe: '☕', general: 'ℹ️' };
const catSelOptions = () => Object.entries(CARD_CATS).map(([v, t]) => el('option', { value: v, textContent: t }));

function openCardForm(c, cat) {
  const f = $('card-form'); f.hidden = false;
  $('card-cat').replaceChildren(...catSelOptions());
  $('card-id').value = c ? c.id : '';
  $('card-cat').value = c ? c.category : (cat || 'general');
  $('card-title').value = c ? c.title : ''; $('card-price').value = c ? c.price : ''; $('card-content').value = c ? c.content : '';
  $('card-aud').value = c ? c.audience : 'public'; $('card-visible').checked = c ? c.visible : true;
  $('card-save').textContent = c ? 'حفظ التعديل' : 'إضافة الخانة'; $('card-status').textContent = '';
  f.scrollIntoView({ behavior: 'smooth', block: 'center' }); $('card-title').focus();
}
function closeCardForm() { $('card-form').hidden = true; $('card-form').reset(); $('card-id').value = ''; }
$('card-cancel').onclick = closeCardForm;
$('card-form').onsubmit = guard(async e => {
  e.preventDefault();
  const id = $('card-id').value, body = JSON.stringify({ category: $('card-cat').value, title: $('card-title').value, price: $('card-price').value,
    content: $('card-content').value, audience: $('card-aud').value, visible: $('card-visible').checked });
  await api('/api/admin/cards' + (id ? '/' + id : ''), { method: id ? 'PUT' : 'POST', body });
  closeCardForm(); $('card-status').textContent = ''; await loadCards();
});

async function loadCards() {
  await guard(async () => {
    const d = await json('/api/admin/cards'); CARD_CATS = d.categories;
    $('card-add-btns').replaceChildren(...Object.entries(CARD_CATS).map(([k, t]) => el('button', { type: 'button', className: 'btn outline add-card', textContent: `+ ${CAT_ICON[k] || ''} ${t}`, onclick: () => openCardForm(null, k) })));
    const act = (text, fn) => el('button', { type: 'button', className: 'mini', textContent: text, onclick: guard(fn) });
    const groups = Object.entries(CARD_CATS).map(([k, label]) => {
      const rows = d.cards.filter(c => c.category === k);
      if (!rows.length) return null;
      return el('section', { className: 'card-group' }, el('h3', { className: 'sec', textContent: `${CAT_ICON[k] || ''} ${label}` }),
        el('div', { className: 'card-grid' }, ...rows.map((c, i) => el('div', { className: 'info-item' + (c.visible ? '' : ' off') },
          el('div', { className: 'ii-head' }, el('b', { textContent: c.title }), ...(c.price ? [el('span', { className: 'price-tag', textContent: c.price })] : [])),
          ...(c.content ? [el('p', { textContent: c.content })] : []),
          el('div', { className: 'ii-tags' }, ...(c.audience === 'members' ? [el('span', { textContent: '👥 للمتدربين فقط' })] : []), ...(c.visible ? [] : [el('span', { textContent: '🙈 مخفية' })])),
          el('div', { className: 'row' },
            ...(i > 0 ? [act('▲', async () => { await api(`/api/admin/cards/${c.id}/move`, { method: 'POST', body: JSON.stringify({ direction: 'up' }) }); loadCards(); })] : []),
            ...(i < rows.length - 1 ? [act('▼', async () => { await api(`/api/admin/cards/${c.id}/move`, { method: 'POST', body: JSON.stringify({ direction: 'down' }) }); loadCards(); })] : []),
            el('button', { type: 'button', className: 'mini', textContent: 'تعديل', onclick: () => openCardForm(c) }),
            act(c.visible ? 'إخفاء' : 'إظهار', async () => { await api('/api/admin/cards/' + c.id, { method: 'PUT', body: JSON.stringify({ ...c, visible: !c.visible }) }); loadCards(); }),
            act('حذف', async () => { if (confirm('حذف الخانة «' + c.title + '»؟')) { await api('/api/admin/cards/' + c.id, { method: 'DELETE' }); loadCards(); } }))))));
    }).filter(Boolean);
    $('card-list').replaceChildren(...(groups.length ? groups : [el('p', { className: 'muted', textContent: 'لسه مفيش خانات. اضغط على «+ الأسعار» أو «+ الاشتراكات» فوق وابدأ.' })]));
  })();
}

const SYS = { ppl: 'Push / Pull / Legs', arnold: 'Arnold Split', pt: 'مدرب خاص' };
const GOALS = { fat: 'تخسيس', muscle: 'تضخيم', fit: 'لياقة' };
let curMember = null, memTimer = null;
const waLink = (phone, text) => {
  let d = (phone || '').replace(/\D/g, ''); if (d.startsWith('0')) d = '20' + d.slice(1);
  return 'https://wa.me/' + d + '?text=' + encodeURIComponent(text);
};
const sel = (opts, value) => { const s = el('select'); Object.entries(opts).forEach(([v, t]) => s.append(el('option', { value: v, textContent: t, selected: String(v) === String(value) }))); return s; };
const lab = (text, node, hint) => el('label', { textContent: text }, node, ...(hint ? [el('span', { className: 'hint', textContent: hint })] : []));

async function loadMembers() {
  await guard(async () => {
    const rows = await json('/api/admin/members');
    const unread = rows.reduce((a, r) => a + r.unread, 0);
    $('mem-badge').hidden = !unread; $('mem-badge').textContent = unread;
    $('mem-list').replaceChildren(...(rows.length ? rows.map(r => {
      const it = el('div', { className: 'item clickable' + (curMember === r.id ? ' sel' : '') }, el('b', { textContent: r.name + (r.active ? '' : ' (موقوف)') }),
        ...(r.unread ? [el('i', { className: 'badge', textContent: r.unread })] : []),
        ...(r.sub && r.sub.state === 'expired' ? [el('i', { className: 'sub-dot bad', title: 'الاشتراك منتهي', textContent: 'منتهي' })] : r.sub && r.sub.state === 'soon' ? [el('i', { className: 'sub-dot warn', title: 'الاشتراك قارب على الانتهاء', textContent: 'قارب' })] : []),
        el('small', { className: 'muted', textContent: `  ${SYS[r.system]} • ${GOALS[r.goal]} • ${r.workouts} تمرين` + (r.sessions && r.sessions.total ? ` • فاضل ${r.sessions.left}/${r.sessions.total} حصة` : '') + (r.code_display ? ' • ' + r.code_display : '') }));
      it.onclick = () => openMember(r.id);
      if (role === 'owner') it.append(el('button', { type: 'button', className: 'mini', textContent: '💬 الشات',
        onclick: async e => { e.stopPropagation(); await openMember(r.id); scrollToId('m-chat'); } }));
      return it;
    }) : [el('p', { className: 'muted', textContent: 'لا يوجد متدربين بعد.' })]));
  })();
}
$('mem-new').onclick = guard(async () => { curMember = null; clearInterval(memTimer); await renderMemberForm(null); });

async function openMember(id) {
  await guard(async () => {
    const m = await json('/api/admin/members/' + id);
    curMember = id; await renderMemberForm(m); loadMembers();
  })();
}

const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const addMonthsISO = (from, n) => { const d = new Date(from + 'T00:00:00'); d.setMonth(d.getMonth() + n); return iso(d); };
const fmtDate = d => '\u2066' + d.slice(8) + '/' + d.slice(5, 7) + '/' + d.slice(0, 4) + '\u2069';
const subText = sub => !sub || sub.state === 'none' ? 'مفيش تاريخ اشتراك' : sub.state === 'expired' ? `🔴 انتهى من ${-sub.days_left} يوم (${fmtDate(sub.end)})`
  : sub.state === 'soon' ? `🟠 ينتهي ${sub.days_left === 0 ? 'النهارده' : 'خلال ' + sub.days_left + ' يوم'} (${fmtDate(sub.end)})` : `🟢 ساري لحد ${fmtDate(sub.end)} (باقي ${sub.days_left} يوم)`;

const sesText = s => !s || s.state === 'none' ? 'مفيش باقة حصص' : `${s.state === 'done' ? '🔴' : s.state === 'low' ? '🟠' : '🟢'} فاضل ${s.left} من ${s.total} (حضر ${s.used})`;

async function renderMemberForm(m) {
  const box = $('mem-detail'); clearInterval(memTimer);
  const coach = role === 'coach';
  let planTitles = [];
  if (!coach) { try { planTitles = (await json('/api/admin/cards')).cards.filter(c => c.category === 'subscriptions').map(c => c.title); } catch { /* اختياري */ } }
  const f = {
    name: el('input', { value: m?.name || '', maxLength: 100, required: true, placeholder: 'اسم المتدرب' }),
    phone: el('input', { value: m?.phone || '', maxLength: 20, placeholder: '01xxxxxxxxx', type: 'tel', dir: 'ltr' }),
    system: sel(SYS, m?.system || 'ppl'), days: sel({ 6: '6 أيام', 3: '3 أيام' }, m?.days || 6), goal: sel(GOALS, m?.goal || 'fit'),
    sub_plan: el('input', { value: m?.sub_plan || '', maxLength: 100, placeholder: 'مثال: شهري' }),
    sub_end: el('input', { type: 'date', value: m?.sub_end || '', dir: 'ltr' }),
    notes: el('textarea', { value: m?.notes || '', maxLength: 1000, placeholder: 'ملاحظات تظهر للمتدرب أعلى صفحته (اختياري)' }),
    plan: el('textarea', { value: m?.plan_text || '', maxLength: 6000, placeholder: '# اليوم 1 — Push (صدر وكتف)\nضغط صدر بالبار | 4 × 8 | ملاحظة\n...' }),
    meals: el('textarea', { value: m?.meal_text || '', maxLength: 4000, placeholder: '# فطار\n- 3 بيضات\n- عيش بلدي' }),
    active: el('input', { type: 'checkbox', checked: m ? m.active : true }),
    ses_total: el('input', { type: 'number', min: 0, max: 500, value: m?.sessions_total || 0, dir: 'ltr' }),
    ses_start: el('input', { type: 'date', value: m?.sessions_start || '', dir: 'ltr' }),
  };
  f.sub_plan.setAttribute('list', 'sub-plans');
  const status = el('small', { className: 'muted' });
  const ownerBody = () => JSON.stringify({ name: f.name.value, phone: f.phone.value, system: f.system.value, days: +f.days.value, goal: f.goal.value,
    notes: f.notes.value, plan_text: f.plan.value, meal_text: f.meals.value, active: f.active.checked, sub_plan: f.sub_plan.value, sub_end: f.sub_end.value,
    sessions_total: +f.ses_total.value || 0, sessions_start: f.ses_start.value });
  const coachBody = () => JSON.stringify({ notes: f.notes.value, plan_text: f.plan.value, meal_text: f.meals.value });
  const tplBtn = (text, fn) => el('button', { type: 'button', className: 'mini', textContent: text, onclick: guard(fn) });
  const tplParams = () => coach ? { system: m.system, days: m.days, goal: m.goal } : { system: f.system.value, days: f.days.value, goal: f.goal.value };
  const loadTpl = which => async () => {
    const ta = which === 'plan' ? f.plan : f.meals;
    if (ta.value.trim() && !confirm('هيتبدل النص الحالي بالقالب. متأكد؟')) return;
    const q = tplParams();
    const t = await json(`/api/admin/training/template?system=${q.system === 'pt' ? 'ppl' : q.system}&days=${q.days}&goal=${q.goal}`);
    ta.value = which === 'plan' ? t.plan_text : t.meal_text;
  };
  const programFields = [
    lab('ملاحظات للمتدرب', f.notes),
    lab('برنامج التمرين (اتركه فاضي لاستخدام قالب النظام تلقائياً)', f.plan, '# يبدأ يوم جديد • كل سطر تمرين: الاسم | المجموعات | ملاحظة. في «مدرب خاص» لازم تكتب البرنامج بنفسك.'),
    el('div', { className: 'row' }, tplBtn('حمّل قالب التمرين للتعديل', loadTpl('plan'))),
    lab('نظام الأكل (اتركه فاضي لاستخدام وجبات حسب الهدف)', f.meals, '# اسم الوجبة ثم سطر لكل صنف يبدأ بـ -'),
    el('div', { className: 'row' }, tplBtn('حمّل قالب الأكل للتعديل', loadTpl('meals')))];
  const kids = [];
  let form;
  if (coach) {  
    form = el('form', { className: 'm-form' },
      el('div', { className: 'coach-info' }, el('b', { textContent: m.name }), el('small', { className: 'muted', textContent: `${SYS[m.system]} • ${GOALS[m.goal]} • ${m.days} أيام${m.active ? '' : ' • (حساب موقوف)'}` })),
      ...programFields,
      el('div', { className: 'row' }, el('button', { className: 'btn gold', textContent: 'حفظ التمرين والأكل' }), status));
    form.onsubmit = guard(async e => {
      e.preventDefault();
      const saved = await json(`/api/admin/members/${m.id}/program`, { method: 'PUT', body: coachBody() });
      await renderMemberForm(saved); loadMembers(); $('mem-detail').prepend(el('small', { className: 'muted', textContent: 'تم الحفظ ✓' }));
    });
  } else {
    const subStatus = el('small', { className: 'muted', textContent: m ? subText(m.sub) : '' });
    const renew = n => () => { const today = iso(new Date()); const base = f.sub_end.value && f.sub_end.value > today ? f.sub_end.value : today; f.sub_end.value = addMonthsISO(base, n); subStatus.textContent = 'تاريخ جديد: ' + fmtDate(f.sub_end.value) + ' (اضغط حفظ)'; };
    const sesStatus = el('small', { className: 'muted' });
    form = el('form', { className: 'm-form' },
      el('datalist', { id: 'sub-plans' }, ...planTitles.map(t => el('option', { value: t }))),
      el('div', { className: 'two' }, lab('الاسم', f.name), lab('الموبايل (لإرسال الكود واتساب)', f.phone)),
      el('div', { className: 'two' }, lab('النظام', f.system), lab('عدد الأيام (للقوالب)', f.days)),
      el('div', { className: 'two' }, lab('الهدف', f.goal), lab('الحساب نشط', f.active)),
      el('div', { className: 'sub-box', id: 'm-sub-box' }, el('b', { textContent: '🎫 الاشتراك' }),
        el('div', { className: 'two' }, lab('نوع الاشتراك', f.sub_plan, planTitles.length ? 'اختار من خانات الاشتراكات أو اكتب بنفسك' : ''), lab('ينتهي في', f.sub_end)),
        el('div', { className: 'row' }, el('button', { type: 'button', className: 'mini', textContent: '+ شهر', onclick: renew(1) }), el('button', { type: 'button', className: 'mini', textContent: '+ 3 شهور', onclick: renew(3) }),
          el('button', { type: 'button', className: 'mini', textContent: 'مسح التاريخ', onclick: () => { f.sub_end.value = ''; } }), subStatus)),
      el('div', { className: 'sub-box', id: 'm-ses' }, el('b', { textContent: '🎟️ باقة الحصص' }),
        el('div', { className: 'two' }, lab('عدد الحصص', f.ses_total, '0 = من غير باقة. كل «سجّل حضور» بيخصم حصة'), lab('بداية الباقة', f.ses_start)),
        el('div', { className: 'row' }, ...[8, 12, 20].map(n => el('button', { type: 'button', className: 'mini', textContent: `باقة ${n} حصة`,
          onclick: () => { f.ses_total.value = n; f.ses_start.value = iso(new Date()); sesStatus.textContent = 'باقة جديدة من النهارده، اضغط حفظ'; } })), sesStatus),
        el('small', { className: 'muted', textContent: m ? sesText(m.sessions) : '' })),
      ...programFields,
      el('div', { className: 'row' }, el('button', { className: 'btn gold', textContent: m ? 'حفظ التعديلات' : 'إنشاء المتدرب' }),
        ...(m ? [el('button', { type: 'button', className: 'btn outline', textContent: 'حذف', onclick: guard(async () => {
          if (!confirm('حذف المتدرب وكل رسائله وتمارينه؟')) return;
          await api('/api/admin/members/' + m.id, { method: 'DELETE' }); curMember = null; box.textContent = 'تم الحذف.'; loadMembers();
        }) })] : []), status));
    form.onsubmit = guard(async e => {
      e.preventDefault();
      const saved = await json('/api/admin/members' + (m ? '/' + m.id : ''), { method: m ? 'PUT' : 'POST', body: ownerBody() });
      curMember = saved.id; await renderMemberForm(saved); loadMembers(); $('mem-detail').prepend(el('small', { className: 'muted', textContent: 'تم الحفظ ✓' }));
    });
    if (m) {
      const msg = `أهلاً ${m.name} 👋 ده كودك في 4MA: ${m.code_display}\nادخل على ${location.origin}/member واكتب الكود تشوف تمرينك وأكلك واشتراكك وتكلّم الكوتش.\nأو في تليجرام ابعت للبوت: /code ${m.code_display}`;
      kids.push(el('div', { className: 'code-box' }, el('code', { textContent: m.code_display }),
        el('button', { type: 'button', className: 'btn gold', textContent: '💬 الشات', onclick: () => scrollToId('m-chat') }),
        el('button', { type: 'button', className: 'mini', textContent: 'نسخ', onclick: () => navigator.clipboard?.writeText(m.code_display) }),
        el('a', { className: 'mini', href: waLink(m.phone, msg), target: '_blank', rel: 'noopener noreferrer', textContent: 'إرسال واتساب' }),
        el('button', { type: 'button', className: 'mini', textContent: 'كود جديد', onclick: guard(async () => {
          if (!confirm('الكود القديم هيبطل ويتفصل حساب تليجرام المربوط. متأكد؟')) return;
          await renderMemberForm(await json(`/api/admin/members/${m.id}/regen-code`, { method: 'POST' }));
        }) }),
        el('small', { className: 'muted', textContent: (m.telegram_linked ? '✈️ مربوط بتليجرام' : 'غير مربوط بتليجرام') + ' • برنامج: ' + (m.plan_source === 'custom' ? 'مكتوب بالكوتش' : m.plan_source === 'pending' ? 'لسه ما اتكتبش' : 'قالب النظام') })));
    }
  }
  kids.push(form);
  if (m) {
    const log = el('div', { className: 'convo' }), input = el('input', { maxLength: 1000, placeholder: 'اكتب ردك للمتدرب...' });
    const send = el('form', { className: 'composer-lite' }, input, el('button', { className: 'btn gold', textContent: 'رد' }));
    const draw = async () => {
      const d = await json(`/api/admin/members/${m.id}/messages`);
      log.replaceChildren(...(d.messages.length ? d.messages.map(x => el('div', { className: 'cm ' + (x.sender === 'member' ? 'assistant' : 'user'), textContent: x.content }))
        : [el('p', { className: 'muted', textContent: 'لا توجد رسائل بعد.' })]));
      log.scrollTop = log.scrollHeight;
    };
    send.onsubmit = guard(async e => { e.preventDefault(); if (!input.value.trim()) return; await api(`/api/admin/members/${m.id}/messages`, { method: 'POST', body: JSON.stringify({ content: input.value }) }); input.value = ''; await draw(); });
    kids.push(el('h3', { className: 'sec', id: 'm-chat', textContent: '💬 المحادثة مع ' + m.name + (m.code_display ? ` — \u2066${m.code_display}\u2069` : '') }), log, send,
      el('h3', { className: 'sec', textContent: 'آخر تمارينه' }),
      el('div', { className: 'log-list' }, ...(m.logs.length ? m.logs.map(l => el('span', { textContent: l.day_title + ' • ' + l.created_at })) : [el('span', { textContent: 'لم يسجل تمارين بعد.' })])));
    guard(draw)(); memTimer = setInterval(() => { if (!document.hidden && !$('pane-members').hidden) guard(draw)(); }, 10000);
  }
  if (m?.attendance) kids.splice(1, 0, attendBox(m));
  box.className = ''; box.replaceChildren(...kids); box.scrollIntoView?.({ behavior: 'smooth', block: 'start' });
}

$('export').onclick = guard(async () => {
  const blob = await (await api('/api/admin/leads.csv')).blob();
  const a = el('a', { href: URL.createObjectURL(blob), download: '4ma-leads.csv' }); a.click(); URL.revokeObjectURL(a.href);
});
{ const f = sessionStorage.getItem('4ma_flash'); if (f !== null) { $('login-status').textContent = f; sessionStorage.removeItem('4ma_flash'); } }
if (token) load();

const when = s => new Date(s.replace(' ', 'T') + 'Z').toLocaleString('ar-EG', { dateStyle: 'full', timeStyle: 'short' });
function attendBox(m) {
  const a = m.attendance, note = el('small', { className: 'muted' });
  const w = el('input', { type: 'number', step: '0.1', placeholder: 'الوزن (اختياري)' });
  const btn = el('button', { type: 'button', className: 'btn gold', textContent: '✅ سجّل حضور' });
  btn.onclick = async () => { btn.disabled = true;
    try { await api(`/api/admin/members/${m.id}/attendance` + (w.value ? '?weight=' + w.value : ''), { method: 'POST' }); await openMember(m.id); }
    catch (e) { note.textContent = e.message; btn.disabled = false; } };
  return el('div', { className: 'setting' },
    el('b', { textContent: `📅 الحضور: ${a.week} آخر 7 أيام • ${a.month} آخر 30 يوم • ${a.total} الإجمالي` }),
    el('small', { textContent: a.last_weight ? `⚖️ الوزن: من ${a.first_weight} إلى ${a.last_weight} كجم` : '' }),
    el('div', { className: 'row' }, w, btn, note),
    ...a.recent.map(r => el('small', { textContent: when(r.at) + (r.weight ? ` — ${r.weight} كجم` : '') })));
}
