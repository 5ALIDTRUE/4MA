'use strict';
// زر 📎 في الشات لإرسال صورة التحويل (يستخدم دوال app.js)
(() => {
  const pick = Object.assign(document.createElement('input'), { type: 'file', accept: 'image/*', hidden: true, id: 'receipt-file' });
  const btn = Object.assign(document.createElement('button'), { type: 'button', textContent: '📎', title: 'ابعت صورة التحويل' });
  btn.setAttribute('aria-label', 'ابعت صورة التحويل');
  $('chat-send').before(btn, pick);
  const say = text => { render('bot', text); state.log.push({ role: 'bot', text, time: time() }); save(); scrollDown(); };
  btn.onclick = () => state.cid ? pick.click() : say('اكتب «عايز أشترك» الأول، وبعدين ابعت صورة التحويل.');
  pick.onchange = async () => {
    const file = pick.files[0]; pick.value = '';
    if (!file) return;
    btn.disabled = true;
    try {
      const bmp = await createImageBitmap(file), k = Math.min(1, 1280 / Math.max(bmp.width, bmp.height));
      const cv = Object.assign(document.createElement('canvas'), { width: Math.round(bmp.width * k), height: Math.round(bmp.height * k) });
      cv.getContext('2d').drawImage(bmp, 0, 0, cv.width, cv.height);
      const d = await postJSON('/api/chat/receipt', { conversation_id: state.cid, token: state.token, image: cv.toDataURL('image/jpeg', 0.8) });
      say(d.reply);
    } catch (e) { say(e.message || 'معرفناش نبعت الصورة، حاول تاني.'); }
    btn.disabled = false;
  };
})();
