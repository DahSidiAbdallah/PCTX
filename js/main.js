(function () {
  'use strict';
  var $ = function (i) { return document.getElementById(i); }, all = function (q) { return [].slice.call(document.querySelectorAll(q)); }, root = document.documentElement;
  var calm = matchMedia('(prefers-reduced-motion: reduce)').matches, live = !calm;
  root.classList.add('js'); if (live) root.classList.add('live');
  var cl = function (v) { return v < 0 ? 0 : v > 1 ? 1 : v; },
      seg = function (a, b, p) { var t = cl((p - a) / (b - a)); return t * t * (3 - 2 * t); },
      mix = function (a, b, t) { return a + (b - a) * t; },
      /* only touch the page when a value really changes */
      st = function (e, k, v) { var c = e._c || (e._c = {}); if (c[k] !== v) { c[k] = v; e.style[k] = v; } },
      tx = function (e, v) { var c = e._c || (e._c = {}); if (c._t !== v) { c._t = v; e.textContent = v; } },
      cls = function (e, n, on) { var c = e._c || (e._c = {}); if (c['.' + n] !== on) { c['.' + n] = on; e.classList.toggle(n, on); } },
      press = function (e, on) { var c = e._c || (e._c = {}); if (c.p !== on) { c.p = on; e.setAttribute('aria-pressed', String(on)); } },
      put = function (e, x, y, s, r, sx) { st(e, 'transform', 'translate3d(' + x.toFixed(1) + 'px,' + y.toFixed(1) + 'px,0) translate(-50%,-50%) scale(' + ((sx == null ? 1 : sx) * s).toFixed(4) + ',' + s.toFixed(4) + ')'); },
      show = function (e, o) { st(e, 'visibility', o < .01 ? 'hidden' : 'visible'); st(e, 'opacity', o.toFixed(2)); };

  /* the seven changes, in order */
  var steps = ['ws', 'bars', 'fps', 'items', 'drops', 'exp', 'tex'], tabOf = { ws: 'p', bars: 'p', fps: 'p', items: 'c', drops: 'c', exp: 'c', tex: 't' };
  var sc = {}, row = {}, tab = {}, pane = {}, says = {};
  all('.sc').forEach(function (e) { sc[e.dataset.s] = e; }); all('.rows button').forEach(function (e) { row[e.dataset.k] = e; });
  all('.tabs button').forEach(function (e) { tab[e.dataset.tab] = e; }); all('.rows').forEach(function (e) { pane[e.dataset.pane] = e; }); all('.say').forEach(function (e) { says[e.dataset.k] = e; });
  var P = window.PCTX_PICTURES || {}, real = !!(P.before && P.after);
  if (real) { sc.tex.className = 'sc'; sc.tex.innerHTML = '<img alt="Rogue Galaxy in PCSX2 without the texture pack"><div class="sharp" id="gSharp"><img alt="The same spot with the texture pack"></div><i class="edge" id="edge"></i>'; sc.tex.firstChild.src = P.before; $('gSharp').firstElementChild.src = P.after; }
  var note = 'An illustration on a real Rogue Galaxy picture from Dorgenark, not a PCTX screenshot.';
  function caption(k) { return tabOf[k] === 'c' ? note + (k === 'exp' ? ' Example numbers.' : '') + ' Codes like these can be pasted into PCTX. Tested on the European disc.' : k === 'fps' ? 'The same run through Rogue Galaxy, recorded in Dorgenark. The right side shows twice as many pictures. This patch is for the European disc.' : k === 'tex' ? (real ? 'Real PCSX2 screenshots of the same spot, texture pack off and on.' : 'The Texture Packs tab in PCTX, with the pack installed.') : 'A real Rogue Galaxy picture from Dorgenark. ' + (k === 'ws' ? 'The frame marks how much a 4:3 screen shows.' : 'The shaded strips mark where the black bars sit.'); }

  /* small moving parts */
  var run = $('run'), times = 8, loot = [], fmt = function (n) { return Math.round(n).toLocaleString('en-US'); };
  for (var li = 0; li < 11; li++) { var o1 = document.createElement('i'); $('loot').appendChild(o1); loot.push(o1); }
  function fly(e, q, x, y) { var w = L.pw || 800, u = seg(0, 1, q); st(e, 'opacity', q <= 0 || q >= 1 ? '0' : Math.min(1, (1 - q) * 5).toFixed(2)); if (q > 0 && q < 1) st(e, 'transform', 'translate3d(' + (mix(.478, x, u) * w).toFixed(1) + 'px,' + ((mix(.6, y, u) * .5625 - Math.sin(u * 3.14) * .09) * w).toFixed(1) + 'px,0)'); }
  function scene(k, v, t) {
    var still = !live, c;
    if (k === 'ws') { st($('wsFr'), 'left', (12.5 * (1 - v)).toFixed(2) + '%'); st($('wsFr'), 'right', (12.5 * (1 - v)).toFixed(2) + '%'); ['l', 'r'].forEach(function (s) { st(sc.ws.querySelector('.side.' + s), 'opacity', (1 - v).toFixed(2)); }); tx($('wsChip'), v > .5 ? '16:9' : '4:3'); cls($('wsChip'), 'on', v > .5); }
    if (k === 'bars') { st($('barFr'), 'top', (13 * (1 - v)).toFixed(2) + '%'); st($('barFr'), 'bottom', (13 * (1 - v)).toFixed(2) + '%'); ['t', 'b'].forEach(function (s) { st(sc.bars.querySelector('.side.' + s), 'opacity', (1 - v).toFixed(2)); }); tx($('barChip'), v > .5 ? 'Patch on' : 'Patch off'); cls($('barChip'), 'on', v > .5); }
    if (k === 'fps') { st($('cover'), 'transform', 'translate3d(' + (v * 101).toFixed(1) + '%,0,0)'); st($('fpsOn'), 'opacity', cl(v * 3 - 2).toFixed(2)); }
    if (k === 'items') { c = still ? 4 : Math.min(5, Math.floor((t % 6600) / 1100)); var f = !still && c > 0 && c < 5 ? (t % 1100) / 1100 : 1; tx($('itAn'), String(99 - Math.min(c, 4))); tx($('itBn'), '99'); cls($('cupA').parentNode, 'hit', f < .25); cls($('cupB').parentNode, 'hit', f < .25); [$('itM'), $('itM2')].forEach(function (e) { st(e, 'opacity', (still ? 1 : f < .75 ? 1 : 0).toString()); }); }
    if (k === 'drops') { c = still ? 9999 : t % 5600; var off = c > 1500 ? 1 : 0, on = 0; loot.forEach(function (e, i) { if (!i) return fly(e, (c - 700) / 800, .24, .2); var q = (c - 700 - i * 110) / 800; if (q >= 1) on++; fly(e, v > .5 ? q : 0, .74, .2); }); tx($('drAn'), String(2 + off)); tx($('drBn'), String(2 + on)); }
    if (k === 'exp') { c = still ? 1 : seg(300, 2300, t % 4800); var one = 1500, base = 20829, need = 104000, hi = base + one * times; st($('xpA'), 'transform', 'scaleX(' + ((base + one * c) / need).toFixed(3) + ')'); st($('xpB'), 'transform', 'scaleX(' + (mix(base, hi, c) / need).toFixed(3) + ')'); tx($('xpAn'), fmt(base + one * c)); tx($('xpBn'), fmt(mix(base, hi, c))); tx($('xpTag'), 'Cheat on, ' + times + 'x'); }
    if (k === 'tex') { if (real) { st($('gSharp'), 'clipPath', 'inset(0 ' + ((1 - v) * 100).toFixed(1) + '% 0 0)'); st($('edge'), 'visibility', v > .005 && v < .995 ? 'visible' : 'hidden'); st($('edge'), 'left', (v * 100).toFixed(1) + '%'); } else { st($('texLit'), 'opacity', v.toFixed(2)); st($('texZoom'), 'transform', 'scale(' + mix(1, wide === false ? 1.72 : 1.02, v).toFixed(3) + ')'); } }
    if (tabOf[k] === 'c') { var on2 = sc[k].querySelector('.call.on,.xr.on'); st(on2, 'opacity', v.toFixed(2)); st(on2, 'transform', 'translate3d(0,' + ((1 - v) * 24).toFixed(1) + 'px,0)'); if (k === 'exp') st($('mult'), 'opacity', v.toFixed(2)); }
  }
  var cur = '';
  function change(k, v, t) {
    if (k !== cur) { cur = k; steps.forEach(function (s) { cls(sc[s], 'on', s === k); cls(row[s], 'now', s === k); }); ['p', 'c', 't'].forEach(function (b) { press(tab[b], tabOf[k] === b); cls(pane[b], 'on', tabOf[k] === b); }); tx($('cap'), caption(k)); if (live && run.play) { if (k === 'fps') { var pl = run.play(); if (pl && pl.catch) pl.catch(function () {}); } else run.pause(); } }
    var n = steps.indexOf(k); steps.forEach(function (s, i) { press(row[s], live ? i < n || (i === n && v > .5) : i === n && v > .5); });
    scene(k, v, t);
  }
  all('.mult button').forEach(function (b) { b.addEventListener('click', function () { times = parseInt(b.textContent, 10); all('.mult button').forEach(function (o) { o.setAttribute('aria-pressed', String(o === b)); }); scene('exp', 1, 3000); }); });

  /* where everything stands, for any window size and any moment of the story (p from 0 to 1) */
  var W, H, ph, wide, L = {}, AR = 1300 / 1580, S0 = .305, D = .0985;
  function measure() {
    W = root.clientWidth || innerWidth; H = $('pin').clientHeight || innerHeight; wide = W > 820;
    var ah = Math.min(H * .43, W * .84 / AR), bh = Math.min(H * .5, W * .84 / AR);
    var a = wide ? { h: Math.min(H * .86, W * .44 / AR), x: W * .745, y: H * .525 } : { h: ah, x: W * .55, y: H - ah / 2 - 10 };
    var b = wide ? { h: Math.min(H * .84, W * .5 / AR), x: W * .565, y: H * .52 } : { h: bh, x: W * .5, y: H - bh / 2 - 14 };
    var stand = wide ? 62 : H > 740 ? 31 : 0, pw = wide ? Math.min(W * .575, H * .66 * 16 / 9) : Math.min(W - 28, (H * .36) * 16 / 9), sh = pw * 9 / 16, full = sh + stand;
    var top = wide ? Math.max(74, (H - full - 60) / 2) : H < 700 ? 188 : 212, px = wide ? W * .94 - pw / 2 : W / 2, lw = wide ? px - pw / 2 - W * .065 - 34 : pw;
    var ty = wide ? Math.max(82, top - 6) : H < 700 ? 70 : 84, panY = wide ? Math.max(ty + 176, top + full - 330) : top + full + 10;
    L = { a: a, b: b, pw: pw, px: px, py: top + full / 2, sh: sh, lw: lw, ty: ty, panX: wide ? W * .065 : (W - lw) / 2, panY: panY, capX: px - pw / 2, capY: wide ? top + full + 14 : panY + 204 };
    ph = a.h;
    st($('photo'), 'width', (ph * AR).toFixed(1) + 'px'); st($('photo'), 'height', ph.toFixed(1) + 'px');
    var d = (b.h * .46).toFixed(1) + 'px'; st($('disc'), 'width', d); st($('disc'), 'height', d);
    st($('pc'), 'width', pw.toFixed(1) + 'px'); st($('screen'), 'height', sh.toFixed(1) + 'px'); all('.neck,.foot').forEach(function (e) { st(e, 'display', stand ? 'block' : 'none'); });
    st($('halo'), 'width', (b.h * 1.3).toFixed(0) + 'px'); st($('halo'), 'height', (b.h * 1.3).toFixed(0) + 'px');
    st($('panel'), 'width', lw.toFixed(1) + 'px'); st($('cap'), 'width', pw.toFixed(1) + 'px');
    st($('says'), 'transform', 'translateY(' + ty.toFixed(0) + 'px)'); steps.forEach(function (k) { st(says[k], 'width', wide ? lw.toFixed(1) + 'px' : ''); });
  }
  var menuEl = $('menu').children, near = false;
  function at(p) { var i = Math.max(0, Math.min(6, Math.floor((p - S0) / D))); return { i: i, k: steps[i], u: (p - S0 - i * D) / D }; }
  function story(p, t, mx, my) {
    var a = L.a, b = L.b, k1 = seg(.03, .095, p), k2 = seg(.222, .285, p), bob = Math.sin(t / 1900) * 6;
    var x = mix(a.x, b.x, k1) - k2 * W * .34, y = mix(a.y, b.y, k1) + bob, h = mix(a.h, b.h, k1) * (1 - k2 * .35);
    var o = 1 - seg(.02, .058, p); show($('hero'), o); st($('hero'), 'transform', 'translate(' + (-(1 - o) * 60).toFixed(1) + 'px,' + (wide ? '-48%' : '0') + ')'); st($('hero'), 'pointerEvents', o < .5 ? 'none' : 'auto');
    show($('down'), 1 - seg(.006, .026, p));
    /* the console photo: one picture, moved and lit as a whole */
    var gone = 1 - seg(.226, .272, p); show($('photo'), gone);
    if (gone > 0) { put($('photo'), x, y, h / ph); st($('tilt'), 'transform', wide ? 'perspective(1400px) rotateY(' + (mx * 5).toFixed(1) + 'deg) rotateX(' + (-my * 3.5).toFixed(1) + 'deg)' : 'none'); }
    var gulp = seg(.19, .212, p) * (1 - seg(.222, .262, p)), sw = p < .02 ? (t - 700) / 2200 : (p - .197) / .04; st($('sweep'), 'visibility', sw > 0 && sw < 1 ? 'visible' : 'hidden'); if (sw > 0 && sw < 1) st($('sweep'), 'backgroundPosition', (140 - sw * 180).toFixed(0) + '% 0');
    show($('halo'), (.6 + .4 * gulp) * gone); if (gone > 0) put($('halo'), x + h * .04, y - h * .02, (h / b.h) * (1 + gulp * .16));
    /* Dah's disc comes in turning, stops to be read, turns side on and slides behind the photo */
    var d = b.h * .46, on = p > .064 && p < .216, dIn = seg(.066, .125, p), turn = seg(.158, .188, p), go = seg(.183, .211, p); show($('disc'), on ? 1 - seg(.206, .215, p) : 0);
    if (on) {
      var slotX = b.x + b.h * AR * .24, slotY = b.y - b.h * .17, waitX = wide ? Math.min(W - d * .54, b.x + b.h * AR * .5 + d * .4) : W * .5, waitY = wide ? slotY + b.h * .02 : Math.max(192 + d * .5, b.y - b.h * .5 - d * .56);
      put($('disc'), mix(mix(W + d, waitX, dIn), slotX, go), mix(mix(waitY - H * .12, waitY, dIn), slotY, go) - bob * (1 - turn), 1, 0, mix(1, .05, turn)); st($('disc'), 'zIndex', go > .02 ? '2' : '4');
      st($('discTurn'), 'transform', 'rotate(' + (-250 * (1 - dIn) + Math.sin(t / 2600) * 3 + turn * 40).toFixed(1) + 'deg)'); st($('shine'), 'transform', 'rotate(' + (Math.sin(t / 2100) * 26 + turn * 60).toFixed(1) + 'deg)');
    }
    /* words */
    var q = at(p), i0 = seg(.09, .105, p) * (1 - seg(.205, .22, p)); show(says.disc, i0); st(says.disc, 'transform', 'translateX(' + ((1 - i0) * 40).toFixed(1) + 'px)');
    steps.forEach(function (k, n) { var e = says[k]; if (Math.abs(n - q.i) > 1) { show(e, 0); return; } var s = S0 + n * D, i = seg(s - (n ? 0 : .02), s + .01, p), u = n === 6 ? 0 : seg(s + D - .009, s + D, p); show(e, i * (1 - u)); st(e, 'transform', 'translateX(' + ((1 - i) * 40 - u * 30).toFixed(1) + 'px)'); });
    /* the PC screen and the Enhancements window */
    var pc = seg(.228, .27, p); show($('pc'), pc); if (pc > 0) put($('pc'), L.px + (1 - k2) * W * .2, L.py, mix(.74, 1, k2));
    var pn = seg(.268, .298, p); show($('panel'), pn); show($('cap'), pn);
    if (pn > 0) { st($('panel'), 'transform', 'translate3d(' + (L.panX - (1 - pn) * 60).toFixed(1) + 'px,' + L.panY.toFixed(1) + 'px,0)'); st($('cap'), 'transform', 'translate3d(' + L.capX.toFixed(1) + 'px,' + L.capY.toFixed(1) + 'px,0)'); }
    if (!near && p > .2) { near = true; run.preload = 'auto'; }
    if (pc > 0) { show($('read'), 1 - seg(.29, .3, p)); st($('readB'), 'transform', 'scaleX(' + seg(.25, .29, p).toFixed(2) + ')'); change(q.k, seg(.24, .55, q.u), t); }
    var m = p < .06 ? 0 : p < S0 ? 1 : q.i < 3 ? 2 : q.i < 6 ? 3 : 4; for (var j = 0; j < 5; j++) cls(menuEl[j], 'on', j === m);
  }

  /* the floating objects: a still picture until it is their turn, then a full turn of 40 pictures */
  var spin = [], sheets = {};
  function turn(e, on) {
    if (!e) return;
    var at = spin.indexOf(e); if (!on) { if (at > -1) spin.splice(at, 1); e._n = -1; if (e.classList.contains('turn')) { e.classList.remove('turn'); e.style.backgroundPosition = ''; e.style.backgroundImage = 'url(img/o/' + e.dataset.o + '.webp)'; } return; }
    if (calm || at > -1) return; spin.push(e); var o = e.dataset.o, go = function () { if (spin.indexOf(e) < 0 || e.dataset.o !== o) return; e.style.backgroundImage = 'url(img/o/' + o + '-turn.webp)'; e.style.backgroundPosition = '0% 0%'; e.classList.add('turn'); };
    if (sheets[o] === true) return go(); if (!sheets[o]) { sheets[o] = new Image(); sheets[o]._w = []; sheets[o].onload = function () { var w = sheets[o]._w; sheets[o] = true; w.forEach(function (f) { f(); }); }; sheets[o]._w.push(go); sheets[o].src = 'img/o/' + o + '-turn.webp'; } else sheets[o]._w.push(go);
  }
  function spinAll(t) { var n = Math.floor(t / 80) % 40; spin.forEach(function (e) { if (e._n !== n && e.classList.contains('turn')) { e._n = n; e.style.backgroundPosition = (n % 8 / 7 * 100).toFixed(3) + '% ' + (Math.floor(n / 8) / 4 * 100) + '%'; } }); }

  /* the space behind: a few big flat layers and a small canvas, nothing else */
  var dc = $('dust'), g = dc.getContext && dc.getContext('2d'), pts = [], seed = 5, rnd = function () { seed = (seed * 16807) % 2147483647; return seed / 2147483647; }, streak = null, tick = 0;
  for (var i = 0; i < 34; i++) pts.push({ x: rnd(), y: rnd(), z: .3 + rnd() * .9, a: rnd() * 6.3, w: rnd() * 6.3 });
  function mkStreak() { var c = document.createElement('canvas'); c.width = 96; c.height = 8; var q = c.getContext('2d'), r = q.createLinearGradient(0, 0, 92, 0); r.addColorStop(0, 'rgba(70,140,255,0)'); r.addColorStop(.8, 'rgba(120,190,255,.55)'); r.addColorStop(1, 'rgba(235,248,255,1)'); q.fillStyle = r; q.fillRect(0, 3, 92, 2); q.beginPath(); q.arc(91, 4, 2.6, 0, 6.3); q.fillStyle = '#eef9ff'; q.fill(); return c; }
  /* tall glass blocks on both sides of a corridor; time and scrolling carry the camera through it */
  var blocks = [], RANGE = 11, boot = root.classList.contains('boot') ? 1 : 0, boot0 = 0, glide = 0, bright = 1;
  (function () { var n = innerWidth > 820 ? 22 : 13; for (var i = 0; i < n; i++) { var e = new Image(); e.alt = ''; e.decoding = 'async'; e.src = 'img/g/' + (i * 5 % 9) + '.webp'; $('field').appendChild(e); var sd = i % 2 ? 1 : -1; blocks.push({ e: e, x: sd * (.46 + rnd() * 1.15), z: i / n * RANGE, i: i, n: n, up: i % 5 !== 3, k: .8 + rnd() * .7, r: sd * (rnd() * 9 - 1.5), o: .7 + rnd() * .3 }); } })();
  function fieldAt(y, t, mx, my, w, h) {
    var c = t * .00012 + y * .00085 + glide, U = Math.max(w * .5, h * .42);
    st($('field'), 'opacity', bright.toFixed(2));
    blocks.forEach(function (b) {
      var q = b.z - c, laps = Math.floor(q / RANGE), z = q - laps * RANGE + .42, s = 1 / z, o = b.o * cl((RANGE + .42 - z) / 3.4) * cl((z - .42) / .55);
      if (b.laps !== laps) { b.laps = laps; b.e.style.zIndex = laps * b.n - b.i; }
      st(b.e, 'opacity', o.toFixed(2)); if (o < .01) return;
      var H1 = h * 1.55 * b.k * s, X = w / 2 + (b.x * U * 1.32 - mx * 26) * s, Y = b.up ? h * .5 + (h * .82 - my * 14) * s : h * .5 - (h * .82 + my * 14) * s;
      st(b.e, 'transform', 'translate3d(' + X.toFixed(1) + 'px,' + (Y - 1000).toFixed(1) + 'px,0) translate(-50%,0) rotate(' + (b.up ? b.r : 180 - b.r).toFixed(1) + 'deg) scale(' + (H1 / 1000).toFixed(4) + ')');
    });
  }
  /* switching on: darkness, a glide between the blocks, lights that gather into a ring, then the page */
  var RING = [], BT = 4300; for (var ri = 0; ri < 32; ri++) RING.push({ a: ri / 32 * 6.2832, x: rnd() - .5, y: rnd() - .5, d: rnd() * .2 });
  function endBoot(fast) { if (!boot) return; boot = 0; try { sessionStorage.setItem('pctx-on', '1'); } catch (e) {} root.classList.add('woke'); root.classList.remove('boot'); setTimeout(function () { root.classList.remove('woke'); }, 2600); }
  function bootAt(t, w, h) {
    if (!boot0) boot0 = t; var p = (t - boot0) / BT, u; if (p >= 1) return endBoot();
    glide = -3.4 * Math.pow(1 - p, 2.2); st($('bootDark'), 'opacity', (1 - seg(.04, .34, p)).toFixed(3)); var f = seg(.8, .9, p) * (1 - seg(.9, 1, p)); st($('bootFlash'), 'opacity', (f * .85).toFixed(3)); st($('bootFlash'), 'transform', 'scale(' + mix(.2, 1, seg(.78, 1, p)).toFixed(3) + ')');
  }
  function ringAt(t, cw, ch) {
    var p = (t - boot0) / BT, R = Math.min(cw, ch) * .19; streak = streak || mkStreak();
    RING.forEach(function (q) {
      var u = seg(.16 + q.d * .6, .66 + q.d * .5, p), pt = function (v, tt) { var m = 1 - v, b = q.a + m * 2.6 + tt * .5, r = R * (1 + m * 1.6), k = v * v; return [mix(q.x * cw * 1.15 + Math.sin(tt * 3 + q.a) * 30, Math.cos(b) * r, k) + cw / 2, mix(q.y * ch * 1.1 + Math.cos(tt * 2.4 + q.a) * 24, Math.sin(b) * r, k) + ch / 2]; };
      var a1 = pt(u, p), a0 = pt(Math.max(0, u - .035), p - .008), an = Math.atan2(a1[1] - a0[1], a1[0] - a0[0]), len = Math.min(2.6, .25 + Math.hypot(a1[0] - a0[0], a1[1] - a0[1]) / 34);
      g.globalAlpha = seg(.08, .3, p) * (1 - seg(.94, 1, p)); g.setTransform(Math.cos(an) * len, Math.sin(an) * len, -Math.sin(an) * 1.5, Math.cos(an) * 1.5, a1[0], a1[1]); g.drawImage(streak, -92, -4);
    });
  }
  function space(pos, y, t, mx, my) {
    var w = innerWidth, h = innerHeight, f = (pos * 2.2 + t / 46000 + .35) % 1;
    st($('far'), 'transform', 'translate3d(' + (mx * -10).toFixed(1) + 'px,' + (my * -7).toFixed(1) + 'px,0) scale(' + (1 + pos * .1).toFixed(3) + ')');
    fieldAt(y, t, mx, my, w, h);
    if (!g || (tick++ & 1 && !boot)) return; var cw = Math.round(w / 1.5), ch = Math.round(h / 1.5); if (dc.width !== cw || dc.height !== ch) { dc.width = cw; dc.height = ch; }
    streak = streak || mkStreak(); g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, cw, ch);
    var n = w > 820 ? pts.length : 18; for (var i = 0; i < n; i++) { var q = pts[i], s = t * .0085 * q.z, dir = q.a > 3.15 ? 1 : -1, an = Math.sin(t / 9000 + q.w) * .5 + (dir < 0 ? Math.PI : 0), X = ((q.x * cw + dir * s) % (cw + 120) + cw + 120) % (cw + 120) - 60, Y = ((q.y * ch - y * .05 * q.z + Math.sin(t / 9000 + q.w) * -44 * q.z) % (ch + 40) + ch + 40) % (ch + 40) - 20; g.globalAlpha = .28 + .6 * (.5 + .5 * Math.sin(t / 1700 + q.w)); g.setTransform(Math.cos(an) * q.z, Math.sin(an) * q.z, -Math.sin(an) * q.z, Math.cos(an) * q.z, X, Y); g.drawImage(streak, -92, -4); }
    if (boot) ringAt(t, cw, ch);
  }

  /* running it */
  var pos = 0, mx = 0, my = 0, gx = 0, gy = 0, last = 0, first = true;
  function target() { var r = $('start').getBoundingClientRect(); return cl(-r.top / Math.max(1, r.height - H)); }
  
  function dissolve(t) {
    var gap = 0, h = innerHeight, past = $('big').getBoundingClientRect(); if (past.top > h) { bright += ((boot ? 1 : pos < .06 ? .66 : pos < .24 ? .6 : .42) - bright) * .06; cls($('hud'), 'on', false); return; }
    secs.forEach(function (e) { var q = e.getBoundingClientRect(); [q.top, q.bottom].forEach(function (v) { gap = Math.max(gap, 1 - Math.abs(v - h * .5) / (h * .6)); }); });
    bright += (.5 + .5 * cl(gap) - bright) * .08; var id = $('space').dataset.sec; cls($('hud'), 'on', past.top < h * .3); if (hudOf[id] && hudId !== id) { hudId = id; tx($('hudN'), hudOf[id][0]); tx($('hudT'), hudOf[id][1]); cls($('hud'), 'ch', id === 'features'); }
  }
  var hudOf = {}, hudId = ''; all('.mm a').forEach(function (a, n) { hudOf[a.getAttribute('href').slice(1)] = ['', a.textContent]; });
  function frame(t) {
    var dt = Math.min(60, t - last || 16); last = t; var y = window.scrollY || 0, q = target(), e = 1 - Math.pow(.0008, dt / 1000);
    pos = first || Math.abs(q - pos) > .3 ? q : pos + (q - pos) * e; if (Math.abs(q - pos) < .0002) pos = q; first = false; mx += (gx - mx) * .06; my += (gy - my) * .06;
    var top = $('big').getBoundingClientRect().top; if (top > 0) story(pos, t, mx, my); else if (cur === 'fps') run.pause();
    cls($('top'), 'solid', top < 90); if (boot) bootAt(t); dissolve(t); space(pos, y, t, mx, my); spinAll(t); requestAnimationFrame(frame);
  }
  function jump(p) { var r = $('start').getBoundingClientRect(); window.scrollTo({ top: (window.scrollY || 0) + r.top + (r.height - H) * p, behavior: live ? 'smooth' : 'auto' }); }
  steps.forEach(function (k, n) { row[k].addEventListener('click', function () { var on = row[k].getAttribute('aria-pressed') === 'true'; if (live) jump(S0 + (n + (on && k === cur ? .13 : .74)) * D); else change(k, on ? 0 : 1, 0); }); });
  ['p', 'c', 't'].forEach(function (b) { tab[b].addEventListener('click', function () { var n = b === 'p' ? 0 : b === 'c' ? 3 : 6; if (live) jump(S0 + (n + .74) * D); else change(steps[n], 1, 0); }); });
  if (live) {
    measure(); addEventListener('resize', measure);
    addEventListener('pointermove', function (e) { if (e.pointerType === 'touch') return; gx = e.clientX / innerWidth * 2 - 1; gy = e.clientY / innerHeight * 2 - 1; }, { passive: true });
    $('down').addEventListener('click', function (e) { e.preventDefault(); jump(.145); });
    requestAnimationFrame(frame);
    if (boot) { ['pointerdown', 'wheel', 'keydown', 'touchstart'].forEach(function (n) { addEventListener(n, function (e) { if (!boot) return; if (n === 'keydown') { if (e.key === 'Tab') return; e.preventDefault(); e.stopImmediatePropagation(); } endBoot(); }, { capture: true, passive: n !== 'keydown' }); }); $('bootSkip').addEventListener('click', function () { endBoot(); }); }
  } else change('ws', 1, 0);

  /* the menu screens: arrows choose, Enter opens, Esc goes back to the main menu */
  function open(d) { if (d.showModal) d.showModal(); else d.setAttribute('open', ''); }
  function shut(d) { if (d.close) d.close(); else d.removeAttribute('open'); }
  var tabs = all('.grid button'), picked = null;
  function choose(b, focus) {
    if (picked === b) return; if (picked) beep('move'); picked = b;
    tabs.forEach(function (o) { var on = o === b, pn = $(o.getAttribute('aria-controls')); o.setAttribute('aria-selected', String(on)); o.tabIndex = on ? 0 : -1; pn.classList.toggle('on', on); turn(o.firstElementChild, false); turn(pn.querySelector('.obj'), on && inview.features); });
    if (inview.features) turn(b.firstElementChild, true); if (focus) b.focus();
  }
  tabs.forEach(function (b) { b.addEventListener('click', function () { choose(b); if (innerWidth <= 820) { var pn = $(b.getAttribute('aria-controls')), r = pn.getBoundingClientRect(); if (r.top > innerHeight * .62 && pn.scrollIntoView) pn.scrollIntoView({ block: 'center', behavior: live ? 'smooth' : 'auto' }); } }); });
  var qs = all('.qa button');
  function ask(b, toggle) { beep('move'); var was = b.parentNode.classList.contains('on'), close = toggle && was && innerWidth <= 820; qs.forEach(function (o) { var on = o === b && !close; o.parentNode.classList.toggle('on', on); o.setAttribute('aria-expanded', String(on)); }); }
  qs.forEach(function (b) { b.addEventListener('click', function () { var y0 = b.getBoundingClientRect().top; ask(b, true); var dy = b.getBoundingClientRect().top - y0; if (Math.abs(dy) > 1) window.scrollBy({ top: dy, behavior: 'auto' }); }); });
  /* arrow keys inside any list that has data-rove */
  all('[data-rove]').forEach(function (box1) {
    box1.addEventListener('keydown', function (e) {
      var it = [].slice.call(box1.querySelectorAll('button,li>a')), i = it.indexOf(document.activeElement); if (i < 0) return;
      var cols = 1; if (box1.classList.contains('grid')) { var y0 = it[0].offsetTop; cols = it.filter(function (o) { return o.offsetTop === y0; }).length || 1; if (cols === it.length) cols = 4; }
      var d = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: cols, ArrowUp: -cols }[e.key], n = e.key === 'Home' ? 0 : e.key === 'End' ? it.length - 1 : d ? i + d : -1;
      if (d && cols === 1) n = (n + it.length) % it.length; if ((!d && n < 0) || n < 0 || n >= it.length) { if (d && cols > 1) e.preventDefault(); return; }
      e.preventDefault(); it[n].focus(); if (cols > 1) choose(it[n]); else if (box1.classList.contains('qa')) ask(it[n]);
    });
  });
  var inview = {}, secs = all('main > section');
  if (window.IntersectionObserver) {
    var io = new IntersectionObserver(function (l) { l.forEach(function (e) { var id = e.target.id; inview[id] = e.isIntersecting; if (e.target.classList.contains('con')) { [].forEach.call(e.target.querySelectorAll('.head,.two .obj'), function (o) { turn(o, e.isIntersecting); }); if (id === 'features') { if (e.isIntersecting && !picked) choose(tabs[0]); else if (picked) { turn(picked.firstElementChild, e.isIntersecting); turn($(picked.getAttribute('aria-controls')).querySelector('.obj'), e.isIntersecting); } } } }); }, { rootMargin: '60px' });
    var now = new IntersectionObserver(function (l) { l.forEach(function (e) { if (e.isIntersecting) $('space').dataset.sec = e.target.id; }); }, { rootMargin: '-49% 0px -49% 0px' });
    secs.forEach(function (e) { io.observe(e); now.observe(e); });
  }
  /* main menu, and going somewhere with a short fade instead of a long scroll */
  var mm = $('mainmenu'), links = all('.mm a'), obj = $('mmObj');
  function point(a) { links.forEach(function (o) { o.classList.toggle('at', o === a); }); if (obj.dataset.o !== a.dataset.o && beep('move'), obj.dataset.o !== a.dataset.o || spin.indexOf(obj) < 0) { turn(obj, false); obj.dataset.o = a.dataset.o; obj.style.backgroundImage = 'url(img/o/' + a.dataset.o + '.webp)'; turn(obj, true); } $('mmText').textContent = a.dataset.d; }
  links.forEach(function (a) { a.addEventListener('focus', function () { point(a); }); a.addEventListener('pointerenter', function (e) { if (e.pointerType !== 'touch') a.focus(); }); });
  function menu() { if (mm.hasAttribute('open')) return; open(mm); beep('in'); run.pause(); var id = $('space').dataset.sec || 'start', a = links.filter(function (o) { return o.getAttribute('href') === '#' + id; })[0] || links[0]; a.focus(); point(a); }
  $('openMenu').addEventListener('click', menu); $('menuX').addEventListener('click', function () { shut(mm); beep('back'); });
  mm.addEventListener('close', function () { turn(obj, false); if (cur === 'fps' && $('big').getBoundingClientRect().top > 0) { cur = ''; } });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !e.defaultPrevented && !mm.hasAttribute('open') && !$('secret').hasAttribute('open')) { e.preventDefault(); menu(); } });
  function go(id) {
    if (/^f-/.test(id)) { choose($('t-' + id.slice(2))); if (innerWidth > 820) id = 'features'; }
    var el = $(id), land = function () { var y = el.getBoundingClientRect().top + (window.scrollY || 0); window.scrollTo({ top: id === 'start' ? 0 : y, behavior: 'instant' }); first = true; el.tabIndex = -1; el.focus({ preventScroll: true }); try { history.replaceState(null, '', '#' + id); } catch (e) {} };
    if (mm.hasAttribute('open')) shut(mm); if (!live) return land(); $('dip').classList.add('on'); setTimeout(function () { land(); setTimeout(function () { $('dip').classList.remove('on'); }, 60); }, 210);
  }
  all('a[href^="#"]').forEach(function (a) { if (a.id !== 'down') a.addEventListener('click', function (e) { if (e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault(); go(a.getAttribute('href').slice(1)); }); });

  /* small sounds, made here from plain tones; silent until someone turns them on */
  var ac = null, loud = false;
  function tone(f, at, len, vol) { var o = ac.createOscillator(), v = ac.createGain(), b = ac.currentTime + at; o.type = 'sine'; o.frequency.setValueAtTime(f, b); v.gain.setValueAtTime(0, b); v.gain.linearRampToValueAtTime(vol, b + .012); v.gain.exponentialRampToValueAtTime(.0001, b + len); o.connect(v); v.connect(ac.destination); o.start(b); o.stop(b + len + .05); }
  function beep(kind) { if (!loud || !ac) return; if (kind === 'move') tone(1180, 0, .09, .035); else if (kind === 'in') { tone(660, 0, .5, .05); tone(990, .07, .7, .04); } else { tone(620, 0, .3, .045); tone(410, .06, .45, .04); } }
  $('snd').addEventListener('click', function () { loud = !loud; if (loud && !ac) { var A = window.AudioContext || window.webkitAudioContext; if (A) ac = new A(); } press($('snd'), loud); tx($('snd'), 'Sound: ' + (loud ? 'on' : 'off')); beep('in'); });

  /* a quiet surprise */
  var box = $('secret'), clip = $('clip');
  $('slot2').addEventListener('click', function () { open(box); if (live) { run.pause(); var q = clip.play(); if (q && q.catch) q.catch(function () {}); } else clip.controls = true; });
  $('secretX').addEventListener('click', function () { shut(box); });
  $('pairR').addEventListener('input', function () { var q = $('pairR').value; $('pairOn').style.clipPath = 'inset(0 0 0 ' + q + '%)'; $('pairLine').style.left = q + '%'; });
  box.addEventListener('close', function () { clip.pause(); });
  box.addEventListener('click', function (e) { if (e.target === box) box.close(); });
  window.pctxPage = { at: function () { return pos; }, step: function () { return cur; }, S0: S0, D: D };
})();
