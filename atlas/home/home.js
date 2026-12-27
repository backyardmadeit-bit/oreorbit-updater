/* Úvodní stránka bohemiadefense.com: počítání návštěv, odkazy v menu a tři nejnovější analýzy. */
(function () {
  'use strict';
  var root = document.getElementById('bd'), lang = root.getAttribute('lang'), cs = lang === 'cs';
  function hit(e) {
    try {
      if (navigator.doNotTrack === '1' || navigator.globalPrivacyControl) return;
      var u = '/atlas/count.php?e=' + encodeURIComponent(e);
      if (navigator.sendBeacon) navigator.sendBeacon(u); else fetch(u, { method: 'POST', keepalive: true });
    } catch (x) {}
  }
  hit('home:' + lang);
  root.addEventListener('click', function (ev) {
    var a = ev.target.closest('a'); if (!a) return; var h = a.getAttribute('href') || '';
    if (/^mailto:/.test(h)) hit('act:mail'); else if (/services(-cs)?\.html/.test(h)) hit('act:services'); else if (/linkedin\.com/.test(h)) hit('act:linkedin');
  });
  document.getElementById('bd-an').addEventListener('click', function (e) {
    if (window.BD) { e.preventDefault(); scrollTo({ top: root.getBoundingClientRect().top + scrollY + 3 * BD.H(), behavior: 'smooth' }); }
  });
  [].forEach.call(root.querySelectorAll('a[href="#contact"]'), function (a) {
    a.addEventListener('click', function (e) { e.preventDefault(); document.getElementById('contact').scrollIntoView({ behavior: 'smooth' }); });
  });
  var rows = [].slice.call(root.querySelectorAll('.list li'));
  fetch('/wp-json/wp/v2/posts?per_page=30&_fields=link,title,excerpt').then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (posts) {
    var tmp = document.createElement('textarea'), txt = function (h) { tmp.innerHTML = String(h || '').replace(/<[^>]*>/g, ' '); return tmp.value.trim(); };
    posts = posts.filter(function (p) { return ((txt(p.title.rendered + ' ' + p.excerpt.rendered).match(/[áčďěéíňřšťůúýž]/gi) || []).length >= 5) === cs; }).slice(0, rows.length);
    if (posts.length < rows.length) return;
    posts.forEach(function (p, i) {
      var t = txt(p.title.rendered);
      rows[i].querySelector('a').href = p.link;
      rows[i].querySelector('span').textContent = /[.?!…“”"]$/.test(t) ? t : t + '.';
    });
    document.dispatchEvent(new Event('bd-lang'));   // delší titulky: přeměřit rozložení
  }).catch(function () {});
})();
