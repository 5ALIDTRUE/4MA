'use strict';
// تبويب إحصائيات الشات + الآراء (يستخدم دوال admin.js)
async function loadFb() {
  try {
    const [s, list] = await Promise.all([json('/api/admin/chat-stats'), json('/api/admin/feedback')]);
    const group = (title, rows) => {
      const sum = k => rows.reduce((t, r) => t + (r[k] || 0), 0);
      return statGroup(title, statBox('محادثات', sum('chats')), statBox('كل الرسائل', sum('messages')),
        statBox('رسائل العملاء', sum('user_messages')),
        ...rows.map(r => statBox('محادثات ' + (CH_N[r.channel] || r.channel), r.chats)));
    };
    $('chat-stats').replaceChildren(group('🟢 الشات الموجود دلوقتي', s.current), group('🗑 الشات المحذوف', s.deleted));
    $('fb-list').replaceChildren(...(list.length ? list.map(f => el('div', { className: 'setting' },
      el('b', { textContent: `${f.kind} • ${f.name || 'بدون اسم'} • ${CH_N[f.channel] || f.channel}` }),
      el('p', { textContent: f.content }),
      el('small', { className: 'muted', textContent: f.created_at + ' (UTC)' }),
      doneBox('fb', f.id, loadFb),
      el('button', { className: 'mini', type: 'button', textContent: 'حذف', onclick: async () => {
        await api('/api/admin/feedback/' + f.id, { method: 'DELETE' }); loadFb(); } })
    )) : [empty('لسه مفيش آراء.')]));
  } catch (e) { $('fb-list').replaceChildren(empty(e.message)); }
}
document.querySelector('.tab[data-tab="fb"]').addEventListener('click', loadFb);
async function loadDone() {
  const list = await json('/api/admin/done');
  $('done-list').replaceChildren(...(list.length ? list.map(x => el('div', { className: 'item' },
    el('p', { textContent: x.text }), doneBox(x.kind, x.id, loadDone, true))) : [empty('لسه مفيش حاجة خلصت.')]));
}
document.querySelector('.tab[data-tab="done"]').addEventListener('click', loadDone);
document.querySelector('.tab[data-tab="leads"]').addEventListener('click', async () => leadRows((await json('/api/admin/stats')).recent_leads));
