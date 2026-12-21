'use strict';
const STATUS = { pending: '⏳ تحت المراجعة', approved: '✅ تم التأكيد', rejected: '❌ لم يتم التأكيد' };
const node = (tag, props, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids); return n; };
async function loadProfile() {
  const box = document.getElementById('subs');
  try {
    let chats = [];
    try { chats = JSON.parse(localStorage.getItem('4ma_chats') || '[]'); } catch { }
    const r = await fetch('/api/chat/profile', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ chats }) });
    if (!r.ok) throw new Error();
    const list = await r.json();
    box.replaceChildren(...(list.length ? list.map(p => node('div', { className: 'item' },
      node('b', { textContent: `${p.plan || 'اشتراك'} • ${STATUS[p.status]}` }),
      ...(p.code ? [node('strong', { className: 'sub-code', dir: 'ltr', textContent: p.code })] : []),
      node('small', { className: 'muted', textContent: p.created_at + ' (UTC)' })))
      : [node('p', { className: 'muted', textContent: 'لسه مفيش اشتراكات. اكتب «عايز أشترك» في الشات.' })]));
  } catch { box.replaceChildren(node('p', { className: 'muted', textContent: 'معرفناش نحمّل بياناتك، حدّث الصفحة.' })); }
}
loadProfile();
setInterval(() => { if (!document.hidden) loadProfile(); }, 15000);
