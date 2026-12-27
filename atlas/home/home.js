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
  /* Analýzy: tři nejnovější články. Myš je otevře najetím, klik nebo ťuknutí je otevře a zavře. */
  var an = document.getElementById('bd-an'), dd = an.parentNode, drop = document.getElementById('bd-dd'), pinned = false, timer = 0, openedAt = 0;
  function show(on) { clearTimeout(timer); if (on && drop.hidden) openedAt = scrollY; drop.hidden = !on; an.setAttribute('aria-expanded', on); if (!on) pinned = false; }
  an.setAttribute('role', 'button');
  an.addEventListener('click', function (e) { e.preventDefault(); if (pinned) show(false); else { show(true); pinned = true; } });
  an.addEventListener('keydown', function (e) { if (e.key === ' ') { e.preventDefault(); an.click(); } });
  dd.addEventListener('pointerenter', function (e) { if (e.pointerType === 'mouse') show(true); });
  dd.addEventListener('pointerleave', function (e) { if (e.pointerType === 'mouse') { clearTimeout(timer); timer = setTimeout(function () { show(false); }, 220); } });
  dd.addEventListener('focusout', function (e) { if (e.relatedTarget && !dd.contains(e.relatedTarget)) show(false); });
  document.addEventListener('pointerdown', function (e) { if (!dd.contains(e.target)) show(false); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !drop.hidden) { show(false); an.focus(); } });
  addEventListener('scroll', function () { if (!drop.hidden && Math.abs(scrollY - openedAt) > 80) show(false); }, { passive: true });
  /* Hlavička drží nahoře; po odrolování dostane pozadí. Logo vrací na začátek. */
  var head = root.querySelector('header');
  function solid() { head.classList.toggle('sol', scrollY > 8); }
  addEventListener('scroll', solid, { passive: true }); solid();
  head.querySelector('b a').addEventListener('click', function (e) { e.preventDefault(); show(false); scrollTo(0, 0); });
  [].forEach.call(root.querySelectorAll('a[href="#contact"]'), function (a) {
    a.addEventListener('click', function (e) { e.preventDefault(); document.getElementById('contact').scrollIntoView({ behavior: 'smooth' }); });
  });
  var rows = [].slice.call(root.querySelectorAll('.list li'));
  fetch('/wp-json/wp/v2/posts?per_page=30&_fields=link,title,excerpt').then(function (r) { if (!r.ok) throw 0; return r.json(); }).then(function (posts) {
    var tmp = document.createElement('textarea'), txt = function (h) { tmp.innerHTML = String(h || '').replace(/<[^>]*>/g, ' '); return tmp.value.trim(); };
    posts = posts.filter(function (p) { return ((txt(p.title.rendered + ' ' + p.excerpt.rendered).match(/[áčďěéíňřšťůúýž]/gi) || []).length >= 5) === cs; }).slice(0, rows.length);
    if (posts.length < rows.length) return;
    var menu = drop.querySelectorAll('li');
    posts.forEach(function (p, i) {
      var t = txt(p.title.rendered);
      if (!/[.?!…“”"]$/.test(t)) t += '.';
      [rows[i], menu[i]].forEach(function (li) { li.querySelector('a').href = p.link; li.querySelector('span').textContent = t; });
    });
    document.dispatchEvent(new Event('bd-lang'));   // delší titulky: přeměřit rozložení
  }).catch(function () {});
})();
