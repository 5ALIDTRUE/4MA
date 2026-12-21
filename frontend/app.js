'use strict';
const $ = id => document.getElementById(id);
const panel = $('chat-panel'), launcher = $('chat-launcher'), messages = $('messages'), input = $('chat-input'),
  sendBtn = $('chat-send'), chips = $('chips');
const STORE = '4ma_chat_v2';
const WELCOME = 'أهلاً بيك في 4MA GYM & CAFFE 🔥\nأنا مساعد 4MA، بجاوبك على المواعيد والاشتراكات والعنوان والكافيه وأي استفسار. تحب تسأل عن إيه؟';
const DEFAULT_CHIPS = [['الاشتراكات', 'عايز أعرف أسعار الاشتراكات'], ['المواعيد', 'مواعيد الجيم إيه؟'], ['العنوان', 'عنوان الجيم فين؟'], ['الكافيه', 'فيه كافيه؟ إيه الخدمات؟']];
const CHIP_Q = { 'الاشتراكات': 'عايز أعرف أسعار الاشتراكات', 'المواعيد': 'مواعيد الجيم إيه؟', 'العنوان': 'عنوان الجيم فين؟', 'الكافيه': 'فيه كافيه؟ إيه الخدمات؟' };
let state = { cid: null, token: null, adminAfter: 0, log: [] }, busy = false, info = {};
try { state = { ...state, ...(JSON.parse(localStorage.getItem(STORE)) || {}) }; } catch { }
if (state.cid && !state.token) state = { cid: null, token: null, adminAfter: 0, log: state.log || [] };  
// محادثات المتصفح ده، عشان «ملفي» يعرض أكوادها حتى بعد شات جديد
const remember = () => { if (!state.cid) return; try {
  const a = JSON.parse(localStorage.getItem('4ma_chats') || '[]');
  if (!a.some(x => x.id === state.cid)) localStorage.setItem('4ma_chats', JSON.stringify([...a, { id: state.cid, token: state.token }].slice(-20)));
} catch { } };
remember();
const save = () => { remember(); try { localStorage.setItem(STORE, JSON.stringify({ cid: state.cid, token: state.token, adminAfter: state.adminAfter, log: state.log.slice(-40) })); } catch {  } };

const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); kids.forEach(k => n.append(k)); return n; };
const time = () => new Date().toLocaleTimeString('ar-EG', { hour: '2-digit', minute: '2-digit' });
function inline(parent, text) { 
  text.split(/(\*\*[^*]+\*\*|https?:\/\/[^\s]+)/g).forEach(p => {
    if (!p) return;
    if (p.startsWith('**')) parent.append(el('b', { textContent: p.slice(2, -2) }));
    else if (/^https?:\/\//.test(p)) parent.append(el('a', { href: p, target: '_blank', rel: 'noopener noreferrer', textContent: p.length > 40 ? p.slice(0, 38) + '…' : p }));
    else parent.append(p);
  });
}
async function postJSON(url, body) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  let d = {}; try { d = await r.json(); } catch { }
  if (!r.ok) {
    let msg = typeof d.detail === 'string' ? d.detail : 'البيانات غير صحيحة، راجعها وحاول تاني.';
    if (Array.isArray(d.detail)) msg = (d.detail[0]?.msg || msg).replace(/^Value error, /, '');
    throw new Error(msg);
  }
  return d;
}
const scrollDown = () => { messages.scrollTop = messages.scrollHeight; };

function render(role, text, opts = {}) {
  const bubble = el('div', { className: 'bubble' + (opts.human ? ' human' : '') });
  const wrap = el('div', { className: 'msg ' + role }, ...(opts.human ? [el('span', { className: 'who', textContent: '👤 فريق 4MA' })] : []), bubble);
  messages.append(wrap);
  const write = t => { bubble.replaceChildren(); inline(bubble, t); };
  const meta = el('div', { className: 'meta' }, el('span', { textContent: opts.time || time() }));
  const finish = () => {
    if (role === 'bot' && opts.mid && state.cid) {
      [['👍', 1], ['👎', -1]].forEach(([ico, rating]) => {
        const b = el('button', { className: 'rate' + (opts.rating === rating ? ' on' : ''), textContent: ico, type: 'button', title: rating > 0 ? 'مفيد' : 'غير مفيد' });
        b.onclick = async () => {
          try { await postJSON('/api/chat/feedback', { conversation_id: state.cid, message_id: opts.mid, rating }); meta.querySelectorAll('.rate').forEach(x => x.classList.remove('on')); b.classList.add('on'); } catch {  }
        };
        meta.append(b);
      });
    }
    wrap.append(meta); scrollDown();
  };
  if (opts.animate) { 
    let i = 0; const step = Math.max(1, Math.ceil(text.length / 90));
    const tick = () => { i = Math.min(text.length, i + step); bubble.textContent = text.slice(0, i); scrollDown(); if (i < text.length) setTimeout(tick, 16); else { write(text); finish(); } };
    tick();
  } else { write(text); finish(); }
  return wrap;
}
function setChips(list) {
  chips.replaceChildren(...list.map(([label, q]) => el('button', { type: 'button', textContent: label, onclick: () => send(q) })));
}
function showLeadForm() {
  const status = el('small', { role: 'status' });
  const name = el('input', { name: 'name', placeholder: 'اسمك', maxLength: 100, required: true, autocomplete: 'name', ariaLabel: 'اسمك' });
  const phone = el('input', { name: 'phone', type: 'tel', inputMode: 'tel', placeholder: 'رقم الموبايل', maxLength: 20, required: true, autocomplete: 'tel', ariaLabel: 'رقم الموبايل' });
  const btn = el('button', { className: 'btn gold', textContent: 'تواصلوا معايا' });
  const form = el('form', { className: 'inline-lead' }, name, phone, btn, status);
  form.onsubmit = async e => {
    e.preventDefault(); btn.disabled = true; status.className = ''; status.textContent = 'جارٍ الإرسال...';
    try {
      const d = await postJSON('/api/leads', { name: name.value, phone: phone.value, goal: 'من الشات' });
      form.replaceChildren(el('small', { textContent: '✓ ' + d.message })); state.log.push({ role: 'bot', text: '✓ ' + d.message }); save();
    } catch (err) { status.className = 'err'; status.textContent = err.message; btn.disabled = false; }
  };
  messages.append(form); scrollDown(); name.focus();
}

async function send(text) {
  text = (text || '').trim();
  if (!text || busy) return;
  busy = true; sendBtn.disabled = true; chips.replaceChildren();
  render('user', text); state.log.push({ role: 'user', text, time: time() }); input.value = '';
  const typing = el('div', { className: 'msg bot' }, el('div', { className: 'bubble' }, el('span', { className: 'typing-dots' }, el('span'), el('span'), el('span'))));
  messages.append(typing); scrollDown();
  try {
    const [d] = await Promise.all([postJSON('/api/chat', { message: text, conversation_id: state.cid, token: state.token }), new Promise(r => setTimeout(r, 450))]);
    if (d.conversation_id !== state.cid) state.adminAfter = 0;
    state.cid = d.conversation_id; state.token = d.token; typing.remove();
    if (d.silent) { 
      const note = 'وصلت رسالتك لفريق 4MA ✅ هيردّوا عليك هنا في الشات.';
      if (state.log.length && state.log[state.log.length - 2]?.text !== note) { render('bot', note); state.log.push({ role: 'bot', text: note, time: time() }); }
    } else {
      render('bot', d.reply, { animate: true, mid: d.message_id });
      state.log.push({ role: 'bot', text: d.reply, time: time(), mid: d.message_id });
      setChips((d.suggestions || []).map(s => [s, CHIP_Q[s] || s]));
      if (d.action === 'lead') showLeadForm();
      if (d.action === 'calc') showCalc();
    }
  } catch (e) {
    typing.remove(); render('bot', e.message || 'حصلت مشكلة في الاتصال. حاول تاني بعد شوية.');
    setChips(DEFAULT_CHIPS);
  } finally { busy = false; sendBtn.disabled = false; save(); if (!panel.hidden) input.focus(); }
}


function calcForm(kind) {
  const f = {};
  const num = (key, label, ph, min, max) => { f[key] = el('input', { type: 'number', inputMode: 'decimal', placeholder: ph, min, max, step: 'any', ariaLabel: label }); return el('label', {}, label, f[key]); };
  const sel = (key, label, opts) => { f[key] = el('select', {}, ...opts.map(([v, t]) => el('option', { value: v, textContent: t }))); f[key].setAttribute('aria-label', label); return el('label', {}, label, f[key]); };
  const out = el('div', { className: 'calc-out', role: 'status' });
  const kids = [num('w', 'الوزن (كجم)', '80', 30, 300), num('h', 'الطول (سم)', '175', 120, 230)];
  const wantCal = kind !== 'bmi';
  if (wantCal) kids.push(num('a', 'العمر', '25', 12, 90), sel('s', 'النوع', [['m', 'ذكر'], ['f', 'أنثى']]),
    sel('act', 'مستوى النشاط', [['1.2', 'قليل الحركة'], ['1.375', 'تمرين 1-3 أيام'], ['1.55', 'تمرين 3-5 أيام'], ['1.725', 'تمرين 6-7 أيام']]),
    sel('g', 'الهدف', [['0.85', 'تنشيف / تخسيس'], ['1', 'ثبات الوزن'], ['1.1', 'زيادة / تضخيم']]));
  const btn = el('button', { type: 'button', className: 'btn gold full', textContent: 'احسب' });
  btn.onclick = () => {
    const w = +f.w.value, h = +f.h.value, a = wantCal ? +f.a.value : 25;
    if (!(w >= 30 && w <= 300 && h >= 120 && h <= 230 && a >= 12 && a <= 90)) { out.textContent = 'راجع الأرقام: الوزن 30–300 كجم، الطول 120–230 سم، العمر 12–90.'; return; }
    const bmi = w / ((h / 100) ** 2), cat = bmi < 18.5 ? 'نحافة' : bmi < 25 ? 'وزن طبيعي' : bmi < 30 ? 'زيادة وزن' : 'سمنة';
    let t = `BMI ≈ ${bmi.toFixed(1)} → ${cat}`;
    if (wantCal) {
      const bmr = 10 * w + 6.25 * h - 5 * a + (f.s.value === 'm' ? 5 : -161), tdee = bmr * +f.act.value, goal = tdee * +f.g.value;
      t += `\nالحرق اليومي التقريبي: ${Math.round(tdee / 10) * 10} سعر\nالمناسب لهدفك: ≈ ${Math.round(goal / 10) * 10} سعر/يوم`;
    }
    out.textContent = t + '\n(تقدير عام — استشر مدرباً أو طبيباً قبل أي نظام)';
  };
  return Object.assign(el('div', { className: 'calc' }, ...kids, btn, out, el('small', { className: 'fine full', textContent: 'تقدير عام فقط.' })), {});
}
function showCalc() { const box = el('div', { className: 'inline-lead' }, el('b', { textContent: 'حاسبة سريعة' }), calcForm('both')); messages.append(box); scrollDown(); }
$('calc-bmi').replaceWith(Object.assign(calcForm('bmi'), { id: 'calc-bmi' }));
$('calc-cal').replaceWith(Object.assign(calcForm('cal'), { id: 'calc-cal' }));

let polling = false;
async function pollAdmin() {
  if (polling || !state.cid || !state.token || document.hidden) return;
  polling = true;
  try {
    const r = await fetch(`/api/chat/poll?conversation_id=${state.cid}&token=${encodeURIComponent(state.token)}&after=${state.adminAfter || 0}`);
    if (r.status === 404) return; 
    if (!r.ok) return;
    const d = await r.json();
    d.messages.forEach(m => {
      state.adminAfter = Math.max(state.adminAfter || 0, m.id);
      state.log.push({ role: 'bot', text: m.content, time: time(), human: true });
      if (messages.childElementCount) render('bot', m.content, { human: true });
    });
    if (d.messages.length) { save(); if (panel.hidden) launcher.classList.add('has-new'); else scrollDown(); }
  } catch {  } finally { polling = false; }
}
setInterval(() => pollAdmin(), 6000);

const DEFAULT_WA = '201010696916', DEFAULT_FB = 'https://www.facebook.com/profile.php?id=61577718734188', DEFAULT_IG = 'https://www.instagram.com/gym_4ma/';
function renderChannels(i) {
  const list = [];
  const wa = (i.whatsapp || '').replace(/[^\d]/g, '') || DEFAULT_WA;
  list.push(['wa', '💬', 'واتساب', 'ابعتلنا رسالة', 'https://wa.me/' + wa]);
  const fb = (i.facebook || '').trim() || DEFAULT_FB;
  list.push(['fb', '📘', 'فيسبوك', 'صفحة 4MA على فيسبوك', /^https?:\/\//i.test(fb) ? fb : 'https://' + fb]);
  const link = (v, base) => /^https?:\/\//i.test(v) ? v : base + v.replace(/^@/, '');
  const ig = (i.instagram || '').trim() || DEFAULT_IG, tgm = (i.telegram || '').trim();
  list.push(['ig', '📸', 'إنستجرام', 'تابعنا على إنستجرام', link(ig, 'https://instagram.com/')]);
  if (tgm) list.push(['tg', '✈️', 'تليجرام', 'كلمنا على تليجرام', link(tgm, 'https://t.me/')]);
  $('channels').replaceChildren(...list.map(([cls, ico, name, sub, href]) => el('a', { className: 'chan ' + cls, href, target: '_blank', rel: 'noopener noreferrer' },
    el('i', { textContent: ico }), el('div', {}, el('b', { textContent: name }), el('small', { textContent: sub })))));
  $('channels-sec').hidden = false;
}

function openChat() {
  panel.hidden = false; launcher.hidden = true; launcher.classList.remove('has-new'); launcher.setAttribute('aria-expanded', 'true');
  if (!messages.childElementCount) {
    if (state.log.length) { state.log.forEach(m => render(m.role, m.text, { time: m.time, mid: m.mid, human: m.human })); setChips(DEFAULT_CHIPS); }
    else { render('bot', WELCOME); setChips(DEFAULT_CHIPS); }
  }
  scrollDown(); input.focus(); pollAdmin();
}
function closeChat() { panel.hidden = true; launcher.hidden = false; launcher.setAttribute('aria-expanded', 'false'); launcher.focus(); }
launcher.onclick = openChat; $('chat-close').onclick = closeChat;
document.addEventListener('keydown', e => { if (e.key === 'Escape' && !panel.hidden) closeChat(); });
document.querySelectorAll('[data-open-chat]').forEach(a => a.addEventListener('click', e => { e.preventDefault(); openChat(); }));
$('chat-clear').onclick = () => { state = { cid: null, token: null, adminAfter: 0, log: [] }; save(); messages.replaceChildren(); render('bot', WELCOME); setChips(DEFAULT_CHIPS); };
$('chat-form').addEventListener('submit', e => { e.preventDefault(); send(input.value); });

const menuBtn = $('menu-btn'), nav = $('nav'), backdrop = $('side-backdrop');
const isMobile = () => window.matchMedia('(max-width:800px)').matches;
const SIDE_KEY = '4ma_side_closed';
function setMenu(open) {
  if (isMobile()) { nav.classList.toggle('open', open); backdrop.hidden = !open; }
  else {
    document.body.classList.toggle('side-collapsed', !open);
    try { localStorage.setItem(SIDE_KEY, open ? '' : '1'); } catch { /* ignore */ }
  }
  menuBtn.setAttribute('aria-expanded', String(open));
}
const menuIsOpen = () => isMobile() ? nav.classList.contains('open') : !document.body.classList.contains('side-collapsed');
function initMenu() { 
  if (isMobile()) { nav.classList.remove('open'); backdrop.hidden = true; document.body.classList.remove('side-collapsed'); }
  else { let closed = ''; try { closed = localStorage.getItem(SIDE_KEY) || ''; } catch { /* ignore */ } document.body.classList.toggle('side-collapsed', !!closed); backdrop.hidden = true; }
  menuBtn.setAttribute('aria-expanded', String(menuIsOpen()));
}
initMenu();
let wasMobile = isMobile();
addEventListener('resize', () => { if (isMobile() !== wasMobile) { wasMobile = isMobile(); initMenu(); } });
menuBtn.addEventListener('click', () => setMenu(!menuIsOpen()));
backdrop.addEventListener('click', () => setMenu(false));
nav.addEventListener('click', e => { if (e.target.closest('a') && isMobile()) setMenu(false); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && nav.classList.contains('open')) setMenu(false); });
(function () {
  const links = [...nav.querySelectorAll('a[href^="#"]:not([data-open-chat])')];
  const map = new Map(links.map(a => [a.getAttribute('href').slice(1), a]));
  const secs = [...map.keys()].map(id => document.getElementById(id)).filter(Boolean);
  const spy = () => {
    let cur = 'main';
    for (const s of secs) if (s.id !== 'main' && !s.hidden && s.getBoundingClientRect().top <= 140) cur = s.id;
    links.forEach(a => a.classList.toggle('active', a === map.get(cur)));
  };
  addEventListener('scroll', spy, { passive: true }); addEventListener('resize', spy); spy();
})();

(function () {
  const MKEY = '4ma_member_token_v1', AKEY = '4ma_admin_token';  
  const authBtn = $('auth-btn'), modal = $('login-modal'), st = $('lm-status');
  let me = null, staff = null, checked = false;
  const get = (store, k) => { try { return store.getItem(k) || ''; } catch { return ''; } };
  const put = (store, k, v) => { try { v ? store.setItem(k, v) : store.removeItem(k); } catch { /* ignore */ } };
  const hasTokens = () => !!(get(localStorage, MKEY) || get(sessionStorage, AKEY));
  const loggedIn = () => !!(me || staff) || (!checked && hasTokens());
  const hdr = t => ({ Authorization: 'Bearer ' + t });

  function paint() {
    const on = !!(me || staff), owner = staff && staff.role === 'owner';
    authBtn.textContent = me ? me.name.split(' ')[0] : staff ? (owner ? 'صاحب الجيم' : 'الكوتش') : 'تسجيل الدخول';
    $('acct-group').hidden = !me; $('side-login').hidden = on; $('side-logout').hidden = !on;
    $('side-admin').hidden = !owner;                    
    if (me) $('acct-title').textContent = 'حسابي — ' + me.name;
    const n = me ? (me.coach_unread || 0) : 0;
    $('side-badge').hidden = !n; $('side-badge').textContent = n;
  }
  async function refresh() {
    me = null; staff = null;
    const mt = get(localStorage, MKEY), at = get(sessionStorage, AKEY);
    try {
      if (mt) {
        const r = await fetch('/api/member/me', { headers: hdr(mt) });
        if (r.status === 401) put(localStorage, MKEY, ''); else if (r.ok) me = await r.json();
      }
      if (at) {
        const r = await fetch('/api/admin/whoami', { headers: hdr(at) });
        if (r.status === 401) put(sessionStorage, AKEY, ''); else if (r.ok) staff = await r.json();
      }
    } catch { /* أوفلاين */ }
    checked = true; paint();
  }

  let mode = 'member';
  function setMode(m) {
    mode = m;
    document.querySelectorAll('[data-lm]').forEach(b => b.classList.toggle('on', b.dataset.lm === m));
    $('lm-form').hidden = m !== 'member'; $('lm-staff').hidden = m !== 'staff'; st.textContent = '';
    setTimeout(() => $(m === 'member' ? 'lm-code' : 'lm-user').focus(), 30);
  }
  function openModal(msg) {
    $('lm-msg').textContent = msg || 'سجّل دخولك عشان تستخدم الموقع.';
    const wa = ((typeof info !== 'undefined' && info && info.whatsapp) || '').replace(/[^\d]/g, '') || DEFAULT_WA;
    const a = $('lm-wa'); if (a) a.hidden = !wa; if (a && wa) a.href = 'https://wa.me/' + wa;
    modal.hidden = false; setMode(mode);
  }
  const closeModal = () => { modal.hidden = true; };
  document.querySelectorAll('[data-lm]').forEach(b => b.addEventListener('click', () => setMode(b.dataset.lm)));
  $('lm-close').addEventListener('click', closeModal);
  modal.addEventListener('click', e => { if (e.target === modal) closeModal(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !modal.hidden) closeModal(); });

  authBtn.addEventListener('click', () => { if (me) location.href = '/member'; else if (staff) location.href = '/admin'; else openModal(); });
  $('side-login').addEventListener('click', e => { e.preventDefault(); if (isMobile()) setMenu(false); openModal(); });
  $('side-logout').addEventListener('click', e => {
    e.preventDefault(); put(localStorage, MKEY, ''); put(sessionStorage, AKEY, ''); me = null; staff = null; paint();
    if (isMobile()) setMenu(false);
  });

  async function post(url, body) {
    const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'حصلت مشكلة. حاول تاني.');
    return d;
  }
  $('lm-form').addEventListener('submit', async e => {
    e.preventDefault(); st.textContent = 'جارٍ التحقق...';
    try { const d = await post('/api/member/login', { code: $('lm-code').value }); put(localStorage, MKEY, d.token); $('lm-code').value = ''; location.href = '/member'; }
    catch (x) { st.textContent = x.message; }
  });
  $('lm-staff').addEventListener('submit', async e => {
    e.preventDefault(); st.textContent = 'جارٍ التحقق...';
    try { const d = await post('/api/admin/login', { username: $('lm-user').value, password: $('lm-pass').value }); put(sessionStorage, AKEY, d.token); $('lm-pass').value = ''; closeModal(); await refresh(); }
    catch (x) { st.textContent = x.message; }
  });

  refresh();
})();
$('year').textContent = new Date().getFullYear();

$('lead-form').addEventListener('submit', async e => {
  e.preventDefault();
  const form = e.target, f = new FormData(form), status = $('lead-status'), btn = $('lead-btn');
  status.className = ''; status.textContent = 'جارٍ الإرسال...'; btn.disabled = true;
  try {
    const d = await postJSON('/api/leads', { name: f.get('name'), phone: f.get('phone'), goal: f.get('goal') });
    status.textContent = d.message; form.reset();
  } catch (err) { status.className = 'err'; status.textContent = err.message || 'تعذر الإرسال حالياً. حاول لاحقاً.'; }
  finally { btn.disabled = false; }
});


const loadInfo = () => fetch('/api/info').then(r => r.ok ? r.json() : null).then(i => {
  if (!i) return; info = i;
  if (i.location) { $('i-location').textContent = i.location; }
  if (i.hours) $('i-hours').textContent = i.hours;
  if (i.phone && i.phone.trim()) { const a = $('i-phone'); a.textContent = i.phone; a.href = 'tel:' + i.phone.replace(/[^\d+]/g, ''); $('phone-card').hidden = false; }
  renderChannels(i);
  const wa = (i.whatsapp || '').replace(/[^\d]/g, '') || DEFAULT_WA;
  { const a = $('wa-link'); a.href = 'https://wa.me/' + wa; a.hidden = false; }
}).catch(() => {});
renderChannels({});
loadInfo();
document.addEventListener('visibilitychange', () => { if (!document.hidden) loadInfo(); });

if ('serviceWorker' in navigator) window.addEventListener('load', () => navigator.serviceWorker.register('/sw.js').catch(() => {}));

// ---------- جاي من كارت سعر/اشتراك: افتح الشات وابدأ الاشتراك ----------
{ const plan = (new URLSearchParams(location.search).get('sub') || '').trim().slice(0, 100);
  if (plan) { history.replaceState(null, '', location.pathname); openChat(); send('اشترك في ' + plan); } }
