/* فتح السجل نفسه من الإشعار: ?focus=<id> بيختار السجل في أول قائمة فيها،
   أو بيلف عليه ويعلّمه. مفيش أي تغيير على سلوك الشاشة لو المعلومة مش موجودة. */
(function () {
  var id = new URLSearchParams(window.location.search).get('focus');
  if (!id) return;

  function highlight(el) {
    if (!el) return;
    el.scrollIntoView({ block: 'center' });
    el.style.outline = '2px solid #91BF40';
    el.style.outlineOffset = '2px';
  }

  function pick() {
    var selects = document.querySelectorAll('select');
    for (var i = 0; i < selects.length; i++) {
      var sel = selects[i];
      for (var j = 0; j < sel.options.length; j++) {
        var opt = sel.options[j];
        if (opt.value === id && !opt.disabled) {
          sel.value = id;
          sel.dispatchEvent(new Event('change', { bubbles: true }));
          highlight(sel);
          return true;
        }
      }
    }
    var marked = document.querySelector('[data-id="' + id + '"]') ||
                 document.getElementById('row-' + id) ||
                 document.getElementById('d' + id);
    if (marked) { highlight(marked); return true; }
    return false;
  }

  function run() {
    if (pick()) return;
    setTimeout(function () { pick(); }, 500);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', run);
  } else {
    run();
  }
})();
