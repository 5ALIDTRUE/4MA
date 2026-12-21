'use strict';
// تبويب طلبات الدفع (يستخدم دوال admin.js)
async function loadPay() {
  const list = await json('/api/admin/payments');
  const decide = async (p, approve) => {
    if (!confirm(approve ? 'اتأكدت إن المبلغ وصل؟ هيتبعت الكود للعميل.' : 'رفض التحويل؟')) return;
    try { const r = await json('/api/admin/payments/' + p.id, { method: 'POST', body: JSON.stringify({ approve }) }); alert(r.note); }
    catch (e) { alert(e.message); }
    loadPay(); refreshInbox();
  };
  const STATUS = { pending: '⏳ مستني مراجعتك', approved: '✅ اتوافق', rejected: '❌ اترفض' };
  $('pay-list').replaceChildren(...(list.length ? list.map(p => el('div', { className: 'item' },
    el('b', { textContent: `${STATUS[p.status]} • ${p.plan || 'باقة غير محددة'} • ${CH_N[p.channel] || p.channel} • محادثة #${p.conversation_id}` }),
    el('p', { className: 'muted', textContent: p.created_at + ' (UTC) ' + p.code }),
    ...(p.status === 'pending' ? [el('img', { src: p.image, className: 'receipt', alt: 'صورة التحويل' }),
      el('div', { className: 'row gap' },
        el('button', { type: 'button', className: 'btn gold', textContent: 'موافقة وإرسال الكود', onclick: () => decide(p, true) }),
        el('button', { type: 'button', className: 'btn outline', textContent: 'رفض', onclick: () => decide(p, false) }))] : []))) : [empty('مفيش طلبات دفع.')]));
}
document.querySelector('.tab[data-tab="pay"]').addEventListener('click', loadPay);
