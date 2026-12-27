/* Zeměkoule u výzvy k Monitoringu: skutečný snímek Země, 43 lokalit z atlasu, otáčí se s posouváním.
   A reference, která se rozsvěcí po slovech. */
(function () {
  var T = window.THREE, D = window.DATA, root = document.getElementById('bd');

  /* ---------- reference po slovech ---------- */
  var box = root.querySelector('.orbit'), ref = box.querySelector('.ref'), cta = box.querySelector('.cta');
  var q = ref.querySelector('.q'), words = [], pinned = false;
  function split() {
    var parts = q.textContent.split(' ');   // nedělitelné mezery drží slova pohromadě
    q.textContent = '';
    words = parts.map(function (w, i) { var s = document.createElement('span'); s.textContent = w; q.appendChild(s); if (i < parts.length - 1) q.appendChild(document.createTextNode(' ')); return s; });
  }
  function light(k) {
    var p = Math.min(1, Math.max(0, k)) * words.length;
    words.forEach(function (s, i) { var o = (.22 + .78 * Math.min(1, Math.max(0, p - i))).toFixed(2); if (s._o !== o) s.style.opacity = s._o = o; });
  }
  function plainLight() {   // bez zeměkoule: podle polohy citátu na obrazovce
    if (pinned) return;
    var r = q.getBoundingClientRect(); light((innerHeight * .92 - r.top) / (innerHeight * .42));
  }
  split(); plainLight();
  addEventListener('scroll', plainLight, { passive: true });

  /* ---------- zeměkoule: od obzoru pod referencí k celé kouli u výzvy ---------- */
  var cv = box.querySelector('canvas'), ren;
  try { ren = new T.WebGLRenderer({ canvas: cv, antialias: true, alpha: true }); } catch (e) { return; }
  ren.setPixelRatio(Math.min(devicePixelRatio || 1, matchMedia('(pointer: coarse)').matches ? 1.5 : 2));
  var scene = new T.Scene(), cam = new T.OrthographicCamera(-1, 1, 1, -1, 1, 8000), tilt = new T.Group(), spin = new T.Group();
  cam.position.z = 4000; scene.add(tilt); tilt.add(spin);
  var U = { day: { value: null }, night: { value: null } };
  var earth = new T.Mesh(new T.SphereGeometry(1, 96, 64), new T.ShaderMaterial({
    uniforms: U,
    vertexShader: 'varying vec2 v;varying vec3 n,e;void main(){v=uv;n=normalize(normalMatrix*normal);vec4 p=modelViewMatrix*vec4(position,1.);e=vec3(0.,0.,1.);gl_Position=projectionMatrix*p;}',
    fragmentShader: [
      'uniform sampler2D day,night;varying vec2 v;varying vec3 n,e;',
      'void main(){vec3 N=normalize(n);float sun=dot(N,normalize(vec3(-.45,.35,.82)));',
      ' vec3 d=texture2D(day,v).rgb;d=mix(vec3(dot(d,vec3(.3,.55,.15))),d,.72)*1.12;',
      ' vec3 c=d*smoothstep(-.12,.95,sun)+texture2D(night,v).rgb*(1.-smoothstep(-.1,.35,sun))*.9;',
      ' float rim=pow(1.-max(dot(N,e),0.),3.);c+=vec3(.16,.27,.42)*rim*smoothstep(-.2,.6,sun);',
      ' gl_FragColor=vec4(c,1.);}'
    ].join('\n')
  }));
  spin.add(earth);

  var RAD = Math.PI / 180;
  function at(lat, lng, r) { return new T.Vector3(Math.cos(lat * RAD) * Math.cos(lng * RAD), Math.sin(lat * RAD), -Math.cos(lat * RAD) * Math.sin(lng * RAD)).multiplyScalar(r); }
  function squares(list, color, r) {
    var g = new T.BufferGeometry().setFromPoints(list.map(function (s) { return at(s[0], s[1], r); }));
    /* čtverec zmizí dřív, než se dostane na okraj koule, aby netrčel do tmy */
    var m = new T.ShaderMaterial({
      uniforms: { size: { value: 1 }, color: { value: new T.Color(color) } }, transparent: true, depthTest: false,
      vertexShader: 'uniform float size;varying float a;void main(){vec4 p=modelViewMatrix*vec4(position,1.);a=smoothstep(.16,.36,normalize(normalMatrix*position).z);gl_PointSize=size;gl_Position=projectionMatrix*p;}',
      fragmentShader: 'uniform vec3 color;varying float a;void main(){if(a<.01)discard;gl_FragColor=vec4(color,a);}'
    });
    spin.add(new T.Points(g, m)); return m.uniforms;
  }
  var all = squares(D.sites.filter(function (s) { return !s[2]; }), 0xeceee9, 1.004);
  var hot = squares(D.sites.filter(function (s) { return s[2]; }), 0xeceee9, 1.005);
  var paper = new T.Color(0xeceee9), green = new T.Color(0x3ddc97);

  var W = 0, H = 0, cur = 0, vel = 0, last = 0, running = false, ready = false, A, B;
  function size() {
    W = cv.clientWidth; H = cv.clientHeight; if (!W || !H) return;
    ren.setSize(W, H, false);
    cam.left = -W / 2; cam.right = W / 2; cam.top = H / 2; cam.bottom = -H / 2; cam.updateProjectionMatrix();
    var side = root.classList.contains('side');
    /* A: obzor pod textem reference. B: celá koule vedle (nad) textem výzvy. */
    var under = ref.offsetHeight + 56, R = Math.max(W, H) * .78;
    A = { x: W / 2, y: Math.max(under, H * .43) + R, r: R };
    var say = cta.querySelector('.say');
    if (side) { var x0 = say.getBoundingClientRect().right - cv.getBoundingClientRect().left + 28; B = { x: (x0 + W) / 2, y: H / 2, r: Math.min(W - x0, H) * .45 }; }
    else { var top = cta.offsetTop; B = { x: W / 2, y: top / 2 + 4, r: Math.max(0, Math.min(W * .47, top / 2 - 12)) }; }
    measure(); cur = target(); draw();
  }
  var top0 = 0, len = 1;
  function measure() { top0 = box.getBoundingClientRect().top + scrollY; len = box.offsetHeight - cv.parentNode.offsetHeight; }
  function travel() { return len; }
  function target() { return Math.min(len, Math.max(-innerHeight, scrollY - top0)) / len; }
  function ease(a, b, x) { x = Math.min(1, Math.max(0, (x - a) / (b - a))); return x * x * (3 - 2 * x); }
  function mix(a, b, k) { return a + (b - a) * k; }
  function draw() {
    if (!ready || !W) return;
    var p = cur, early = -innerHeight * .7 / travel();
    light((p - early) / (.2 - early));
    /* 1) citát odjede nahoru, 2) obzor se složí do koule, 3) přijede výzva, 4) koule se otočí k Číně */
    var out = ease(.3, .4, p), s = ease(.36, .6, p), say = ease(.6, .7, p), turn = ease(.56, .92, p), near = ease(.7, 1, p);
    ref.style.opacity = 1 - out; ref.style.transform = 'translate3d(0,' + (-70 * out) + 'px,0)'; ref.classList.toggle('off', out > .9);
    cta.style.opacity = say; cta.style.transform = 'translate3d(0,' + (48 * (1 - say)) + 'px,0)'; cta.classList.toggle('off', say < .1);
    var r = Math.max(1, mix(A.r, B.r, s) * (1 + .05 * near));
    var x = mix(A.x, B.x, s), y = mix(A.y - 28 * ease(0, .34, p), B.y, s);
    tilt.position.set(x - W / 2, H / 2 - y, 0); tilt.scale.setScalar(r);
    var lng = mix(mix(-14, 16, ease(early, .34, p)), 112, turn), lat = mix(mix(-10, 44, s), 32, turn);
    spin.rotation.y = -(90 + lng) * RAD; tilt.rotation.x = lat * RAD;
    var px = Math.max(5, B.r / 40) * ren.getPixelRatio(), alarm = ease(.84, .93, p);
    all.size.value = px; hot.size.value = px * (1 + 1.1 * alarm); hot.color.value.copy(paper).lerp(green, alarm);
    ren.render(scene, cam);
  }
  function step(now) {
    var dt = Math.min((now - last) / 1000, .05); last = now;
    var tg = target(), w = 13;
    vel += (w * w * (tg - cur) - 2 * w * vel) * dt; cur += vel * dt;
    if (Math.abs(tg - cur) < .0003 && Math.abs(vel) < .002) { cur = tg; vel = 0; running = false; }
    draw();
    if (running) requestAnimationFrame(step);
  }
  function wake() {
    if (running || !ready) return;
    if (top0 - scrollY > innerHeight * 1.5 || top0 + len - scrollY < -innerHeight * 1.5) return;
    running = true; last = performance.now(); requestAnimationFrame(step);
  }
  function still() { ready = pinned = false; box.classList.remove('globe'); [ref, cta].forEach(function (el) { el.style.opacity = el.style.transform = ''; el.classList.remove('off'); }); plainLight(); }
  /* klávesnice: odkaz ve schované vrstvě nejdřív dojede na své místo */
  [[ref, .14], [cta, .78]].forEach(function (k) {
    k[0].addEventListener('focusin', function () { if (pinned && Math.abs(cur - k[1]) > .12) scrollTo(0, scrollY + box.getBoundingClientRect().top + k[1] * travel()); });
  });
  document.addEventListener('bd-lang', function () { split(); if (ready) size(); else plainLight(); });
  function load(src) { return new Promise(function (ok, no) { new T.TextureLoader().load(src, ok, undefined, no); }); }
  /* rozvržení hned, textury až když se čtenář blíží */
  ready = pinned = true; box.classList.add('globe'); size();
  addEventListener('scroll', wake, { passive: true });
  var ro = new ResizeObserver(size); ro.observe(cv); ro.observe(ref); ro.observe(cta); ro.observe(document.querySelector('#bd main'));
  cv.addEventListener('webglcontextlost', still);
  function textures() {
    Promise.all([load(D.img.zeme), load(D.img['zeme-noc'])]).then(function (t) {
      t.forEach(function (x) { x.anisotropy = 8; ren.initTexture(x); });
      U.day.value = t[0]; U.night.value = t[1]; size();
    }).catch(still);
  }
  new IntersectionObserver(function (e, io) { if (e[0].isIntersecting) { io.disconnect(); textures(); } }, { rootMargin: '250% 0px' }).observe(box);
})();
