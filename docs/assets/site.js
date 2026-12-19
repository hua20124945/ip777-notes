// 联系信息一键复制 + 轻提示（无依赖）
(function () {
  var toast = document.getElementById('toast'), timer = null;

  function show(msg) {
    if (!toast) return;
    toast.textContent = msg;
    toast.classList.add('on');
    clearTimeout(timer);
    timer = setTimeout(function () { toast.classList.remove('on'); }, 1900);
  }

  function fallback(text) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.cssText = 'position:fixed;top:0;left:0;opacity:0';
    document.body.appendChild(ta);
    ta.select();
    ta.setSelectionRange(0, text.length);
    var ok = false;
    try { ok = document.execCommand('copy'); } catch (e) {}
    document.body.removeChild(ta);
    show(ok ? '已复制：' + text : '请手动复制：' + text);
  }

  function copy(text) {
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () {
        show('已复制：' + text);
      }, function () { fallback(text); });
    } else {
      fallback(text);
    }
  }

  document.querySelectorAll('[data-copy]').forEach(function (el) {
    el.addEventListener('click', function () {
      copy(el.getAttribute('data-copy'));
      el.classList.add('ok');
      var cp = el.querySelector('.cp');
      if (cp) cp.textContent = '已复制';
      setTimeout(function () {
        el.classList.remove('ok');
        if (cp) cp.textContent = '复制';
      }, 1700);
    });
  });
})();
