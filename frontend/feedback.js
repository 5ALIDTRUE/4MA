'use strict';
// زر «رأيك واقتراحك» لكل الزوار والمتدربين
(() => {
  document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: '/static/feedback.css' }));
  document.body.insertAdjacentHTML('beforeend', `
  <button type="button" id="fb-open">💡 رأيك</button>
  <dialog id="fb-box" dir="rtl"><form id="fb-form">
    <h3>قول رأيك واقتراحك</h3>
    <select name="kind" aria-label="النوع"><option>رأي</option><option>اقتراح</option><option>شكوى</option></select>
    <input name="name" maxlength="60" placeholder="اسمك (اختياري)" aria-label="اسمك">
    <textarea name="content" rows="4" minlength="3" maxlength="1000" required placeholder="اكتب هنا..." aria-label="رأيك"></textarea>
    <div><button>إرسال</button><button type="button" id="fb-close">إغلاق</button></div>
    <small id="fb-msg" role="status"></small>
  </form></dialog>`);
  // في الصفحة اللي فيها شات: الزرار ينزل تحت المحادثة بدل ما يبقى عايم فوقها
  const composer = document.getElementById('chat-form');
  if (composer) {
    composer.after(document.getElementById('fb-open'));
  }
  const box = document.getElementById('fb-box'), form = document.getElementById('fb-form'), msg = document.getElementById('fb-msg');
  document.getElementById('fb-open').onclick = () => { msg.textContent = ''; box.showModal(); };
  document.getElementById('fb-close').onclick = () => box.close();
  form.onsubmit = async e => {
    e.preventDefault();
    try {
      const r = await fetch('/api/feedback', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(Object.fromEntries(new FormData(form))) });
      if (!r.ok) throw new Error(r.status === 429 ? 'بعتّ كتير، حاول بعد شوية.' : 'اتأكد إنك كتبت رأيك.');
      form.reset(); msg.textContent = 'وصلنا، شكراً ليك 🙏';
    } catch (err) { msg.textContent = err.message; }
  };
})();
