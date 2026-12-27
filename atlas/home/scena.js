/* Bohemia Defense: z tmy po výstřelu se rozsvítí ruda, z rudy důl, z dolu místa a lidé.
   u = posun / výška kapitoly: 0 výstřel, 1 scheelit, 2 důl, 3–5 analýzy, 6 David.
   Jedna plocha s hloubkou z fotky; vše jsou skutečné fotografie. */
(function () {
  'use strict';
  var T = window.THREE, D = window.DATA, root = document.getElementById('bd');
  var cv = document.getElementById('bd-c');
  var cards = [].slice.call(root.querySelectorAll('.card'));
  var items = [].slice.call(root.querySelectorAll('.list li'));
  var header = root.querySelector('header');
  var reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  var END = 6, ren, touch = matchMedia('(pointer: coarse)').matches, DPR = touch ? 1.5 : 2, SEG = touch ? 120 : 160;
  try { ren = new T.WebGLRenderer({ canvas: cv, antialias: !touch, powerPreference: 'high-performance' }); }
  catch (e) { return; }

  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }
  function lerp(a, b, t) { return a + (b - a) * t; }
  function sm(a, b, v) { var t = clamp((v - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); }

  ren.setClearColor(0x050607, 1);
  var scene = new T.Scene(), FOV = 26, cam = new T.PerspectiveCamera(FOV, 1, 10, 40000);

  var U = {};
  ['a1', 'm2', 'm3', 'm4', 'm5', 'tall'].forEach(function (n) { U[n] = { value: 0 }; });
  U.crop = { value: new T.Vector2(1, 1) }; U.zoom = { value: 1 }; U.fadeL = { value: 0 }; U.fade = { value: 1 };
  ['schMap', 'satMap', 'norMap', 'mtpMap', 'davMap', 'schD', 'schV', 'norD', 'mtpD', 'davD'].forEach(function (n) { U[n] = { value: null }; });

  /* ---------- jediná plocha s reliéfem ---------- */
  var morph;
  function build() {
    var mat = new T.ShaderMaterial({
      uniforms: U, transparent: true, side: T.DoubleSide,
      vertexShader: [
        'uniform float a1,m2,m3,m4,m5,tall,zoom;uniform vec2 crop;uniform sampler2D schD,norD,mtpD,davD;varying vec2 v,s,q2;',
        'void main(){v=uv;vec3 q=vec3(position.x,position.y*tall,0.);',
        /* q2 je výřez čtvercové fotky, aby vyplnila plochu bez deformace; s totéž s přiblížením do dolu */
        ' q2=(uv-.5)*crop+.5;s=(uv-.5)*crop*zoom+mix(vec2(.5),vec2(.45,.53),(1.-zoom)/.45);',
        ' float d=(texture2D(schD,uv).r-.45)*.36*(1.-m2);',
        ' d+=(texture2D(norD,q2).r-.5)*.1*m3*(1.-m4);',
        ' d+=(texture2D(mtpD,q2).r-.5)*.1*m4*(1.-m5);',
        ' d+=(texture2D(davD,uv).r-.35)*.14*m5;',
        ' q.z=d*smoothstep(0.,.08,min(min(uv.x,1.-uv.x),min(uv.y,1.-uv.y)));',
        ' gl_Position=projectionMatrix*modelViewMatrix*vec4(q,1.);}'
      ].join('\n'),
      fragmentShader: [
        'uniform float a1,m2,m3,m4,m5,fadeL,fade;uniform sampler2D schMap,satMap,norMap,mtpMap,davMap,norD,mtpD,schV;varying vec2 v,s,q2;',
        /* nová fotka se odhaluje s ostrou hranou, ne jako dvojexpozice */
        'float wipe(float m,float d){return smoothstep(-.025,.025,m*1.1-.05-(1.-d));}',
        'void main(){',
        ' vec3 c=texture2D(schMap,v).rgb;float l=dot(c,vec3(.3,.45,.25));',
        /* svítí jen krystaly, okolní hornina zůstává ve tmě */
        ' float th=1.-a1;float lit=texture2D(schV,v).r*smoothstep(th*.9-.25,th*.9,l);c*=1.+.3*(1.-a1);',
        /* krystaly zůstávají vepředu, důl se za nimi rozsvítí celý a teprve pak v něm zmizí */
        ' float under=smoothstep(0.,.6,m2);float front=lit*smoothstep(0.,.25,a1)*(1.-smoothstep(.4,1.,m2));',
        ' c=mix(mix(vec3(.0196,.0235,.0275),texture2D(satMap,s).rgb,under),c,front);',
        ' c=mix(c,texture2D(norMap,q2).rgb,wipe(m3,texture2D(norD,q2).r));',
        ' c=mix(c,texture2D(mtpMap,q2).rgb,wipe(m4,texture2D(mtpD,q2).r));',
        ' c=mix(c,texture2D(davMap,v).rgb,wipe(m5,v.y));',
        ' float e=mix(1.,smoothstep(0.,max(fadeL,.0001),v.x),step(.0001,fadeL));',
        ' gl_FragColor=vec4(c,fade*e*max(front,step(.001,m2)));}'
      ].join('\n')
    });
    morph = new T.Mesh(new T.PlaneGeometry(1, 1, SEG, SEG), mat); morph.frustumCulled = false; morph.visible = false; scene.add(morph);
  }

  /* ---------- fotka výstřelu ---------- */
  var photoU = { map: { value: null }, win: { value: new T.Vector4(0, 0, 1, 1) }, a: { value: 1 }, hot: { value: 0 } };
  var photo = new T.Mesh(new T.PlaneGeometry(1, 1), new T.ShaderMaterial({
    uniforms: photoU, depthWrite: false, depthTest: false, transparent: false,
    vertexShader: 'varying vec2 v;void main(){v=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader: 'uniform sampler2D map;uniform vec4 win;uniform float a,hot;varying vec2 v;void main(){vec3 c=texture2D(map,win.xy+v*win.zw).rgb;c=mix(c,c*vec3(1.35,1.05,.75)+vec3(.12,.05,0.),hot);float o=1.-a;float l=dot(c,vec3(.5,.42,.08));float keep=smoothstep(o*1.25-.2,o*1.25+.05,l);c=mix(c,c*c*vec3(1.25,.95,.7),smoothstep(0.,.8,o));gl_FragColor=vec4(mix(vec3(.0196,.0235,.0275),c,keep*(1.-o*o)),1.);}'
  }));
  photo.renderOrder = -1; scene.add(photo);

  /* ---------- rozvržení ---------- */
  var V = { w: 0, h: 0, H: 0, side: false, box: {}, photo: null };
  function cardAt(k) { for (var i = 0; i < cards.length; i++) if (+cards[i].getAttribute('data-at') === k) return cards[i]; }
  function size() {
    var w = root.clientWidth || innerWidth, h = innerHeight;
    var lvh = document.getElementById('bd-lvh').offsetHeight || h;
    var svh = document.getElementById('bd-svh').offsetHeight || h;
    V.w = w; V.h = Math.max(h, lvh); V.vis = svh;
    V.side = w >= 900 || (w > svh * 1.2 && w >= 560);
    root.classList.toggle('side', V.side);
    V.H = root.querySelector('.sp').offsetHeight;
    ren.setPixelRatio(Math.min(devicePixelRatio || 1, DPR)); ren.setSize(w, V.h, false); cv.style.height = V.h + 'px';
    cam.aspect = w / V.h; cam.position.set(0, 0, V.h / 2 / Math.tan(FOV * Math.PI / 360)); cam.far = cam.position.z * 4; cam.updateProjectionMatrix();
    var hh = header.offsetHeight; V.hh = hh; var pad = V.side ? Math.max(32, w * .055) : 20;
    var c0 = cards[0], img = photoU.map.value && photoU.map.value.image, ratio = img ? img.width / img.height : 1.875;
    c0.style.top = '';
    if (V.side) {
      var top = c0.offsetTop + c0.offsetHeight + 24, ph = Math.max(svh - top, svh * .42);
      V.photo = { x: 0, y: svh - ph, w: w, h: ph };
    } else {
      /* text dole jako v dalších kapitolách, fotka uprostřed zbylého místa */
      var top2 = svh - c0.offsetHeight - 40, room = top2 - hh - 24;
      var ph2 = Math.max(Math.min(w / ratio * 1.25, room), svh * .3);
      V.photo = { x: 0, y: hh + Math.max(0, (room - ph2) / 2), w: w, h: ph2 };
      c0.style.top = Math.max(top2, hh + ph2 + 20) + 'px';
    }
    [1, 2, 3, 6].forEach(function (k) {
      var c = cardAt(k);
      if (V.side) {
        var left = pad + c.offsetWidth + pad * .7;
        V.box[k] = { x: left, y: hh, w: w - left - pad * .7, h: svh - hh - 24 };
      } else {
        V.box[k] = { x: 16, y: hh + 4, w: w - 32, h: Math.max(c.offsetTop - hh - 24, 120) };
      }
    });
    dirty = true;
  }
  function wx(px) { return px - V.w / 2; }
  function wy(py) { return V.h / 2 - py; }

  /* ---------- děj ---------- */
  var SCH = 1479 / 2048;
  function render(u, time) {
    var b1 = V.box[1], b2 = V.box[2], b3 = V.box[3], b6 = V.box[6];
    /* výstřel: posun jede do ohně */
    var p = sm(.06, .6, u), grow = sm(.12, .46, u);
    var img = photoU.map.value.image, ir = img.width / img.height;
    var r = { x: lerp(V.photo.x, 0, grow), y: lerp(V.photo.y, 0, grow), w: lerp(V.photo.w, V.w, grow), h: lerp(V.photo.h, V.vis, grow) };
    var zoom = Math.pow(3.6, p), rr = r.w / r.h;
    var ww = (rr > ir ? 1 : rr / ir) / zoom, wh = (rr > ir ? ir / rr : 1) / zoom;
    var t = sm(0, .45, u);
    var cx = clamp(lerp(.5, .885, t), ww / 2, 1 - ww / 2), cy = clamp(lerp(.5, .43, t), wh / 2, 1 - wh / 2);
    photoU.win.value.set(cx - ww / 2, cy - wh / 2, ww, wh);
    photoU.hot.value = sm(.3, .52, u);
    photoU.a.value = 1 - sm(.46, .68, u);
    photo.visible = u < .68;
    photo.scale.set(r.w, r.h, 1); photo.position.set(wx(r.x + r.w / 2), wy(r.y + r.h / 2), 0);

    /* ruda → důl → místa → David */
    var a1 = sm(.5, .98, u), m2 = sm(1.3, 1.9, u), m3 = sm(3.2, 3.9, u), m4 = sm(4.2, 4.9, u), m5 = u < 5.455 ? 0 : 1;
    /* k portrétu přes tmu: fotka míst zhasne a teprve pak se rozsvítí David */
    var gone = sm(5.05, 5.45, u), back = sm(5.46, 5.75, u);
    U.fade.value = m5 ? back : 1 - gone;
    U.a1.value = a1; U.m2.value = m2; U.m3.value = m3; U.m4.value = m4; U.m5.value = m5;
    morph.visible = u > .5;
    if (!morph.visible) { ren.render(scene, cam); return; }

    /* stav plochy: střed, šířka a výška v bodech obrazovky */
    function box(b, h) { var w = Math.min(b.w * .97, b.h * .97 / h); return { x: b.x + b.w / 2, y: b.y + b.h / 2, w: w, h: w * h }; }
    function bleed(b) {
      var hh = V.hh;
      if (V.side) return { x: (b.x + V.w) / 2, y: (hh + V.vis) / 2, w: V.w - b.x, h: V.vis - hh };
      var h = Math.min(b.h, V.w * 1.35);
      return { x: V.w / 2, y: b.y + b.h / 2, w: V.w, h: h };
    }
    var st = V.side ? box(b1, SCH) : { x: V.w / 2, y: b1.y + b1.h / 2, w: V.w, h: V.w * SCH };
    function to(n, q) { ['x', 'y', 'w', 'h'].forEach(function (k) { st[k] = lerp(st[k], n[k], q); }); }
    to(bleed(b2), m2); to(bleed(b3), sm(2.3, 2.9, u)); to(box(b6, D.tall), m5);
    var tall = st.h / st.w;
    U.tall.value = tall;
    U.crop.value.set(Math.min(1, 1 / tall), Math.min(1, tall));
    U.zoom.value = lerp(1, .56, sm(1.9, 3.05, u));
    U.fadeL.value = V.side ? .09 * (1 - m5) : 0;
    morph.position.set(wx(st.x), wy(st.y) - (m5 ? (1 - back) * 40 : 0), 0);
    morph.scale.setScalar(st.w * (1 + (1 - a1) * .18));
    /* natočení ukazuje hloubku krystalů; fotky v klidu leží rovně */
    var idle = reduce ? 0 : Math.sin(time * .00045);
    var first = 1 - m2, later = sm(2.9, 3.2, u);
    morph.rotation.set(
      first * (reduce ? 0 : Math.cos(time * .00033) * .05),
      clamp((u - 1) * .8, -.42, .42) * first + idle * .11 * first + Math.sin((u - 3) * Math.PI) * .05 * later * (1 - m5),
      0);
    ren.render(scene, cam);
  }

  /* ---------- posun ---------- */
  var cur = 0, vel = 0, last = 0, dirty = true, active = -1;
  function target() { return V.H ? clamp(scrollY / V.H, 0, END) : 0; }
  function frame(now) {
    requestAnimationFrame(frame);
    var dt = Math.min((now - last) / 1000, .05); last = now;
    var tg = target(), w = 13;
    vel += (w * w * (tg - cur) - 2 * w * vel) * dt; cur += vel * dt;
    if (Math.abs(tg - cur) < .0004 && Math.abs(vel) < .002) { cur = tg; vel = 0; }
    /* za koncem příběhu obsah plynule přejede přes obraz; nic se tu neposouvá skriptem */
    var over = Math.max(0, scrollY - END * V.H);
    cards.forEach(function (c) {
      var at = +c.getAttribute('data-at'), till = +(c.getAttribute('data-to') || at);
      var d = cur < at ? at - cur : cur > till ? cur - till : 0;
      /* analýzy zhasnou dřív a jméno zakladatele se ukáže ještě ve tmě před portrétem, aby obraz nezůstal prázdný */
      var lo = .18, hi = at === 1 ? .34 : .4;
      if (at === 3 && cur > till) { lo = .12; hi = .3; }
      if (at === END) { lo = .56; hi = .7; }
      var o = Math.round((at === 0 ? 1 - sm(.03, .13, d) : 1 - sm(lo, hi, d)) * 100) / 100;
      if (c._o !== o) { c._o = o; c.style.opacity = o; c.classList.toggle('off', o < .01); }
    });
    var now3 = clamp(Math.round(cur) - 3, 0, 2);
    if (now3 !== active) { active = now3; items.forEach(function (li, i) { li.classList.toggle('on', i === active); }); }
    var moving = cur !== tg || tg !== frame.tg || dirty; frame.tg = tg;
    if (over > V.h) return;
    /* v klidu se hýbou jen krystaly (plnou rychlostí); ostatní obrazy stojí a nepřekreslují se */
    if (!moving && (reduce || cur < .5 || cur > 1.9)) return;
    render(cur, reduce ? 0 : now); dirty = false;
  }

  /* ---------- start ---------- */
  var poster = root.querySelector('.still[data-img="vystrel"]');
  function placePoster() { var r = V.photo; poster.style.cssText = 'display:block;position:absolute;left:' + r.x + 'px;top:' + r.y + 'px;width:' + r.w + 'px;height:' + r.h + 'px;object-fit:cover'; }
  root.classList.add('live'); size(); placePoster();
  function plain() { root.classList.remove('live'); poster.style.cssText = ''; }

  /* bez crossOrigin se úvodní fotka nestahuje podruhé (už ji má <img>) */
  var loader = new T.TextureLoader(); loader.crossOrigin = undefined;
  function load(src) { return new Promise(function (ok, no) { loader.load(src, ok, undefined, no); }); }
  var names = { vystrel: 'map', scheelit: 'schMap', 'h-scheelit': 'schD', 'v-scheelit': 'schV', dul: 'satMap', norilsk: 'norMap', mtpass: 'mtpMap', david: 'davMap', 'h-norilsk': 'norD', 'h-mtpass': 'mtpD', 'h-david': 'davD' };
  function take(n) {
    return load(D.img[n]).then(function (x) {
      x.minFilter = x.generateMipmaps && n !== 'vystrel' ? T.LinearMipmapLinearFilter : T.LinearFilter;
      if (n === 'vystrel') x.generateMipmaps = false; else x.anisotropy = 8;
      (n === 'vystrel' ? photoU.map : U[names[n]]).value = x; ren.initTexture(x); dirty = true;
    });
  }
  /* nejdřív jen úvodní fotka, zbytek po skupinách v pořadí příběhu */
  function rest() {
    [['h-scheelit', 'v-scheelit', 'scheelit'], ['dul'], ['h-norilsk', 'norilsk'], ['h-mtpass', 'mtpass'], ['h-david', 'david']]
      .reduce(function (p, g) { return p.then(function () { return Promise.all(g.map(take)); }); }, Promise.resolve())
      .catch(plain);
  }
  take('vystrel').then(function () {
    build(); size(); cur = target();
    [1, 1.6, 3.5, 4.5, 5.5, 0].forEach(function (u) { render(u, 0); });
    render(cur, 0);
    root.classList.add('ready'); poster.style.cssText = '';
    requestAnimationFrame(function (n) { last = n; frame(n); });
    rest();
    window.BD = { H: function () { return V.H; }, goto: function (u) { scrollTo(0, u * V.H); cur = u; vel = 0; dirty = true; }, ready: true };
    var lw = innerWidth, lh = innerHeight;
    cards.forEach(function (card) {
      card.addEventListener('focusin', function () {
        var at = +card.getAttribute('data-at'), till = +(card.getAttribute('data-to') || at);
        if (cur < at - .1 || cur > till + .1 || scrollY / V.H > till + .1) window.BD.goto(at);
      });
    });
    addEventListener('resize', function () {
      if (touch && innerWidth === lw && Math.abs(innerHeight - lh) < 120) return;
      var keep = frame.tg >= END ? scrollY / V.H : frame.tg; lw = innerWidth; lh = innerHeight; size(); scrollTo(0, keep * V.H);
    });
    document.addEventListener('bd-lang', function () { size(); });
    cv.addEventListener('webglcontextlost', plain);
  }).catch(plain);
})();
