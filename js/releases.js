/* Release list and numbers. Nothing here is typed in: the visitor's browser reads it all from GitHub's public API,
   and keeps the last answer for itself in case GitHub can't be reached next time. */
(function () {
  'use strict';
  var REPO = 'DahSidiAbdallah/PCTX', API = 'https://api.github.com/repos/' + REPO, WEB = 'https://github.com/' + REPO, KEY = 'pctx-github-1', HOLD = 5 * 60000, FIRST = 6;
  var $ = function (i) { return document.getElementById(i); }, each = function (q, f) { [].forEach.call(document.querySelectorAll(q), f); };
  var months = 'January February March April May June July August September October November December'.split(' ');
  var day = function (s) { var d = new Date(s); return isNaN(d) ? '' : d.getUTCDate() + ' ' + months[d.getUTCMonth()] + ' ' + d.getUTCFullYear(); };
  var clock = function (ms) { var d = new Date(ms); return ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2); };
  var num = function (n) { return n.toLocaleString('en-US'); }, some = function (n, one, many) { return num(n) + ' ' + (n === 1 ? one : many); };
  var size = function (n) { var m = n / 1048576; return m >= 1 ? Math.round(m) + ' MB' : Math.max(1, Math.round(n / 1024)) + ' KB'; };
  var count = function (n) { return typeof n === 'number' && isFinite(n) && n >= 0; };
  /* everything from GitHub goes onto the page as text, never as HTML */
  function el(tag, cls, kids) { var e = document.createElement(tag); if (cls) e.className = cls; [].concat(kids == null ? [] : kids).forEach(function (k) { e.appendChild(typeof k === 'object' ? k : document.createTextNode(String(k))); }); return e; }
  function link(url, kids, cls) { var a = el('a', cls, kids); a.href = url; return a; }

  /* keep only what the page uses, and only files that really sit in this project's releases */
  function tidy(list) {
    return list.map(function (r) {
      if (!r || r.draft || !/^v?[\w.+-]{1,40}$/.test(r.tag_name || '') || !r.published_at) return null;
      return { v: r.tag_name.replace(/^v(?=\d)/, ''), url: WEB + '/releases/tag/' + encodeURIComponent(r.tag_name), pre: !!r.prerelease, day: r.published_at, notes: String(r.body || '').slice(0, 20000),
        files: (r.assets || []).filter(function (a) { return a && String(a.browser_download_url).indexOf(WEB + '/releases/download/') === 0 && (!a.state || a.state === 'uploaded'); }).map(function (a) {
          return { name: String(a.name), url: a.browser_download_url, size: a.size, got: a.download_count, sha: /^sha256:[0-9a-f]{64}$/i.test(a.digest || '') ? a.digest.slice(7) : '', kind: /\.(exe|msi)$/i.test(a.name) ? 'setup' : /portable.*\.(zip|7z)$/i.test(a.name) ? 'portable' : 'other' };
        }) };
    }).filter(Boolean).sort(function (a, b) { return a.day < b.day ? 1 : a.day > b.day ? -1 : 0; });
  }

  /* release notes: headings, lists, bold, code. Links only when they stay on github.com */
  function inline(s) {
    return s.split(/(`[^`]+`|\*\*[\s\S]+?\*\*|\[[^\]]+\]\([^)\s]+\))/).filter(Boolean).map(function (p) {
      var m; if (/^`[^`]+`$/.test(p)) return el('code', '', p.slice(1, -1)); if (/^\*\*[\s\S]+\*\*$/.test(p)) return el('b', '', inline(p.slice(2, -2)));
      if ((m = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(p))) return /^https:\/\/github\.com\//.test(m[2]) ? link(m[2], m[1]) : document.createTextNode(m[1]);
      return document.createTextNode(p);
    });
  }
  function notes(md) {
    var box = el('div', 'notes'), para = [], lists = [], code = null, skip = false;
    function flush() { if (para.length) { box.appendChild(el('p', '', inline(para.join(' ')))); para = []; } }
    md.replace(/\r/g, '').split('\n').forEach(function (line) {
      var m; if (/^\s*```/.test(line)) { flush(); lists = []; if (code) { if (!skip) box.appendChild(el('pre', '', el('code', '', code.join('\n')))); code = null; } else code = []; return; }
      if (code) { code.push(line); return; }
      if ((m = /^(#{1,6})\s+(.+?)\s*#*$/.exec(line))) { flush(); lists = []; skip = /^downloads?$/i.test(m[2]); if (!skip) box.appendChild(el('h4', '', inline(m[2]))); return; } /* the buttons already say what the Downloads part does */
      if (skip) return;
      if ((m = /^(\s*)[-*+]\s+(.+)$/.exec(line))) { flush(); var deep = m[1].length > 1 && lists.length ? 1 : 0, ul; lists.length = Math.min(lists.length, deep + 1); if (!lists[deep]) { ul = el('ul'); (deep ? lists[0].lastChild : box).appendChild(ul); lists[deep] = ul; } lists[deep].appendChild(el('li', '', inline(m[2]))); return; }
      if (!line.trim()) { flush(); return; }
      if (lists.length && /^\s+/.test(line)) { var li = lists[lists.length - 1].lastChild; li.appendChild(document.createTextNode(' ')); inline(line.trim()).forEach(function (k) { li.appendChild(k); }); return; }
      lists = []; para.push(line.trim());
    });
    flush(); return box;
  }
  function gist(r) { var l = r.notes.replace(/\r/g, '').split('\n').filter(function (x) { return x.trim() && !/^\s*(#|```|[-*+]\s)/.test(x); })[0] || ''; l = el('i', '', inline(l.trim())).textContent; return l.length > 150 ? l.slice(0, 147).replace(/\s+\S*$/, '') + '…' : l; }

  /* one download: button, size, how often, checksum */
  function file(f, main) {
    var label = f.kind === 'setup' ? 'Installer' : f.kind === 'portable' ? 'Portable zip' : f.name, box = el('div', 'file'), line = el('div', 'one'), a = link(f.url, [el('span', '', label)], main ? 'btn' + (f.kind === 'setup' ? '' : ' quiet') : 'get');
    if (count(f.size)) a.appendChild(el('em', '', size(f.size))); line.appendChild(a); box.appendChild(line); if (count(f.got)) line.appendChild(el('span', 'got', 'downloaded ' + (f.got === 1 ? 'once' : num(f.got) + ' times')));
    if (f.sha) { var c = el('code', '', f.sha), b = el('button', 'copy', 'Copy'); b.type = 'button'; b.setAttribute('aria-label', 'Copy the SHA-256 of ' + f.name); b.addEventListener('click', function () { var done = function (t) { b.textContent = t; setTimeout(function () { b.textContent = 'Copy'; }, 1600); }, pick = function () { var g = getSelection(), q = document.createRange(); q.selectNodeContents(c); g.removeAllRanges(); g.addRange(q); done('Selected'); }; try { navigator.clipboard.writeText(f.sha).then(function () { done('Copied'); }, pick); } catch (e) { pick(); } }); box.appendChild(el('p', 'sum', [el('span', '', 'SHA-256'), ' ', c, ' ', b])); }
    return box;
  }
  function files(r, main) { var o = { setup: 0, portable: 1, other: 2 }; return el('div', 'files', r.files.slice().sort(function (a, b) { return o[a.kind] - o[b.kind]; }).map(function (f) { return file(f, main); })); }
  function fill(box, kids) { while (box.firstChild) box.removeChild(box.firstChild); [].concat(kids).forEach(function (k) { box.appendChild(k); }); }

  var opened = false;
  /* the two counts in the top bar and the phone menu; one that can't be read stays out */
  function short(n) { var f = function (v, u) { return (v < 100 ? Math.floor(v * 10) / 10 : Math.floor(v)) + u; }; return n < 1000 ? String(n) : n < 1e6 ? f(n / 1000, 'k') : f(n / 1e6, 'M'); }
  function badge(which, n, label) {
    each('[data-gh="' + which + '"]', function (e) { var on = count(n) && (n > 0 || which === 'stars'); e.lastChild.textContent = on ? short(n) : ''; e.className = 'cnt' + (on ? ' known' : ''); e.parentNode.setAttribute('aria-label', on ? label : which === 'stars' ? 'PCTX on GitHub' : 'Downloads'); });
  }
  function draw(d) {
    var list = d.releases, top = list.filter(function (r) { return !r.pre && r.files.length; })[0] || list[0]; if (!top) return;
    fill($('latest'), [el('h3', '', 'PCTX ' + top.v + (top.pre ? ' (pre-release)' : '')), el('p', 'when', day(top.day)), files(top, true), notes(top.notes), el('p', '', link(top.url, 'This release on GitHub'))]);
    each('[data-ver]', function (e) { e.textContent = top.v; e.hidden = false; }); each('[data-has]', function (e) { e.hidden = false; }); each('[data-day]', function (e) { e.textContent = day(top.day); });
    var s = top.files.filter(function (f) { return f.kind === 'setup'; })[0]; if (s) each('[data-setup]', function (e) { e.textContent = s.name; });
    $('mmDl').setAttribute('data-d', 'Version ' + top.v + ' and all the older ones');
    /* numbers: a missing one is left out */
    var n = [], total = 0, known = false; list.forEach(function (r) { r.files.forEach(function (f) { if (count(f.got)) { total += f.got; known = true; } }); });
    if (known) n.push(el('span', '', [el('b', '', num(total)), total === 1 ? ' download' : ' downloads, all versions'])); if (count(d.stars)) n.push(el('span', '', [el('b', '', num(d.stars)), ' ', link(WEB + '/stargazers', d.stars === 1 ? 'star' : 'stars')]));
    if (count(d.issues)) n.push(el('span', '', [el('b', '', d.issues ? num(d.issues) : 'No'), ' ', link(WEB + '/issues', d.issues === 1 ? 'open issue' : 'open issues')])); if (d.code && day(d.code)) n.push(el('span', '', ['Last code change ', link(WEB + '/commits', day(d.code))]));
    fill($('nums'), n); $('nums').hidden = !n.length;
    badge('stars', d.stars, some(d.stars || 0, 'star', 'stars') + ' on GitHub'); badge('got', known ? total : null, some(total, 'download', 'downloads') + ' of all versions, go to the Download section');
    /* the whole history, newest first, each one folded */
    var rows = list.map(function (r, i) {
      var g = 0, k = false; r.files.forEach(function (f) { if (count(f.got)) { g += f.got; k = true; } });
      var tag = r === top ? 'latest' : r.pre ? 'pre-release' : '', im = el('i', 'mini'); im.style.backgroundImage = 'url(img/g/' + (i * 4 % 9) + '.webp)';
      var e = el('details', 'save', [el('summary', '', [im, el('b', '', r.v), el('span', 'd', day(r.day)), el('span', 't', [tag ? el('em', tag === 'latest' ? '' : 'pre', tag) : '', tag ? ' ' : '', gist(r)]), el('span', 'g', k ? some(g, 'download', 'downloads') : '')]), el('div', 'body', [r.files.length ? files(r) : el('p', '', 'No files with this one.'), notes(r.notes), el('p', '', link(r.url, 'PCTX ' + r.v + ' on GitHub'))])]);
      if (i >= FIRST && !opened) e.hidden = true; return e;
    });
    if (list.length > FIRST && !opened) { var more = el('button', 'more', 'Show ' + some(list.length - FIRST, 'older version', 'older versions')); more.type = 'button'; more.addEventListener('click', function () { opened = true; rows.forEach(function (e) { e.hidden = false; }); more.parentNode.removeChild(more); rows[FIRST].firstChild.focus(); }); rows.push(more); }
    fill($('hist'), rows);
  }
  function say(t) { $('from').textContent = t; }

  /* asking GitHub */
  function keep(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }
  function kept(k) { try { return JSON.parse(localStorage.getItem(k)); } catch (e) { return null; } }
  function ask(path) {
    var c = window.AbortController ? new AbortController() : null, t = setTimeout(function () { if (c) c.abort(); }, 9000);
    return fetch(API + path, { headers: { Accept: 'application/vnd.github+json' }, credentials: 'omit', referrerPolicy: 'no-referrer', signal: c ? c.signal : undefined }).then(function (r) {
      if (r.ok) return r.json(); var e = new Error('GitHub ' + r.status), left = r.headers.get('x-ratelimit-remaining'), back = +r.headers.get('x-ratelimit-reset') * 1000, wait = +r.headers.get('retry-after') * 1000;
      if (r.status === 429 || (r.status === 403 && (left === '0' || wait))) e.until = wait ? Date.now() + wait : back > Date.now() ? back : Date.now() + 3600000; throw e;
    }).then(function (v) { clearTimeout(t); return v; }, function (e) { clearTimeout(t); throw e; });
  }
  function pages(n, all1) { return ask('/releases?per_page=100&page=' + n).then(function (l) { if (!Array.isArray(l)) throw new Error('unexpected answer'); all1 = all1.concat(l); return l.length === 100 && n < 10 ? pages(n + 1, all1) : all1; }); }
  function maybe(p) { return p.catch(function () { return null; }); }
  function load() {
    var old = kept(KEY), now = Date.now(), copy = old && old.releases && old.releases.length && old.at <= now ? old : null, until = +kept(KEY + '-until') || 0;
    if (copy && now - copy.at < HOLD) { var m = Math.round((now - copy.at) / 60000); draw(copy); say('From GitHub, checked ' + (m < 1 ? 'just now' : some(m, 'minute', 'minutes') + ' ago') + '.'); return Promise.resolve('kept'); }
    var stale = function (why) { if (copy) { draw(copy); say(why + ' This is what your browser saved on ' + day(copy.at) + ' at ' + clock(copy.at) + ', so there may be a newer version.'); } else say(why + ' The downloads are on GitHub too, use the buttons below.'); };
    var full = function (t) { stale('GitHub only answers so many requests an hour from one place, and that’s used up until ' + clock(t) + '.'); return 'limit'; };
    if (until > now && until < now + 3700000) return Promise.resolve(full(until));
    if (!window.fetch) { stale('This browser can’t ask GitHub for the current list.'); return Promise.resolve('none'); }
    say('Asking GitHub for the current list…');
    return pages(1, []).then(function (l) {
      var rel = tidy(l); if (!rel.length) throw new Error('no releases');
      return Promise.all([maybe(ask('')), maybe(ask('/issues?state=open&per_page=100')), maybe(ask('/commits?per_page=1'))]).then(function (a) {
        var d = { at: Date.now(), releases: rel }; if (a[0] && count(a[0].stargazers_count)) d.stars = a[0].stargazers_count;
        if (Array.isArray(a[1]) && a[1].length < 100) d.issues = a[1].filter(function (i) { return !i.pull_request; }).length; else if (a[0] && count(a[0].open_issues_count) && Array.isArray(a[1])) d.issues = a[0].open_issues_count;
        try { d.code = a[2][0].commit.committer.date; } catch (e) {}
        keep(KEY, d); draw(d); say('Live from GitHub, checked at ' + clock(d.at) + '.'); return 'live';
      });
    }).catch(function (e) {
      if (e.until) { keep(KEY + '-until', e.until); return full(e.until); }
      stale('Couldn’t reach GitHub just now.'); return 'down';
    });
  }
  window.pctxReleases = { tidy: tidy, notes: notes, load: load, draw: draw, say: say, ready: window.document && $('latest') ? load() : null };
})();
