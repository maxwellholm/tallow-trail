/* Share and Help-verify buttons for listing cards. Loaded on the homepage and every generated page. */
(function () {
  var FORM = 'https://docs.google.com/forms/d/e/1FAIpQLScsp772u4Dn8vuZAyEnDB0y6Jvti7MJqHUeB5YC0RHwp_Le4Q/viewform?usp=sharing';
  var css = document.createElement('style');
  css.textContent = '.list-bar{position:fixed;left:12px;right:12px;bottom:calc(12px + env(safe-area-inset-bottom,0px));z-index:50;max-width:520px;margin:0 auto;display:flex;align-items:center;gap:10px;padding:10px 10px 10px 16px;border-radius:16px;background:var(--ink);color:var(--bg);font-weight:700;font-size:14px;box-shadow:0 6px 24px rgba(0,0,0,.25)}' +
    '.list-bar[hidden]{display:none}.list-bar span{flex:1}.list-bar a{color:var(--bg);padding:12px 8px}' +
    '.list-bar button{font:inherit;border:0;border-radius:999px;padding:12px 14px;min-height:44px;background:var(--bg);color:var(--ink);cursor:pointer}' +
    '.list-banner{background:var(--sage-soft);border:1px solid var(--line);border-radius:14px;padding:14px 16px;margin:0 0 14px}' +
    '.list-banner p{margin:0 0 10px;font-weight:700;font-size:15px}' +
    '.list-banner button{font:inherit;font-size:14px;font-weight:700;min-height:44px;padding:8px 14px;margin:0 8px 0 0;border-radius:999px;border:1px solid var(--sage);background:transparent;color:var(--sage);cursor:pointer}';
  css.textContent += '@media(max-width:859px){.list-bar{bottom:calc(70px + env(safe-area-inset-bottom,0px))}}';
  document.head.appendChild(css);
  // mark the menu tab for the section this page is in
  var tab = (location.pathname.match(/^\/(chains|what-oil|guides)\//) || [])[1];
  if (tab || /^\/($|index|nyc\/|restaurants\/)/.test(location.pathname)) {
    var cur = document.querySelector('.topnav a[href="' + (tab ? '/' + tab + '/' : '/') + '"]');
    if (cur) cur.setAttribute('aria-current', location.pathname === cur.getAttribute('href') ? 'page' : 'true');
  }

  function track(name, params) { try { if (window.gtag) window.gtag('event', name, params || {}); } catch (e) {} }

  function copyText(t, ok) {
    function fallback() {
      var ta = document.createElement('textarea');
      ta.value = t; ta.style.position = 'fixed'; ta.style.opacity = '0';
      document.body.appendChild(ta); ta.select();
      try { document.execCommand('copy'); } catch (e) {}
      document.body.removeChild(ta); ok();
    }
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(t).then(ok, fallback);
    else fallback();
  }

  function rowName(row) {
    var n = row.querySelector('.row-name');
    if (!n) return '';
    var c = n.cloneNode(true);
    var b = c.querySelector('.new-badge'); if (b) b.remove();
    return c.textContent.replace(/\s+/g, ' ').trim();
  }

  function rowUrl(row) {
    var a = row.querySelector('.row-name a');
    if (a && a.getAttribute('href')) return new URL(a.getAttribute('href'), location.origin).href;
    if (row.id) return location.origin + '/#' + row.id;
    return location.href.split('#')[0];
  }

  // ---- Saved list: kept in this browser only, shared as a plain link (/?list=id,id) ----
  var KEY = 'sof_list', mem = [], home = location.pathname === '/' || location.pathname === '/index.html';
  var rowCount = document.querySelectorAll('.row').length, buttons = {}, bar, banner;
  function clean(a) {
    var seen = {};
    return (Array.isArray(a) ? a : []).filter(function (x) {
      if (typeof x !== 'string' || !/^[a-z0-9-]{1,80}$/.test(x) || seen['_' + x]) return false;
      seen['_' + x] = 1; return true;
    }).slice(0, 30);
  }
  function getList() { try { return clean(JSON.parse(localStorage.getItem(KEY) || '[]')); } catch (e) { return mem; } }
  function setList(a) { mem = clean(a); try { localStorage.setItem(KEY, JSON.stringify(mem)); } catch (e) {} paint(); }
  function listUrl(a) { return location.origin + '/?list=' + a.join(','); }
  function rowId(row) {
    if (row.id) return row.id;
    var a = row.querySelector('.row-name a'), m = (a ? a.getAttribute('href') : location.pathname).match(/^\/(?:restaurants|chains)\/([a-z0-9-]+)\/?$/);
    return m ? m[1] : '';
  }
  function addSave(box, id, name) {
    var b = document.createElement('button');
    b.type = 'button'; b.className = 'act save';
    b.addEventListener('click', function () {
      var l = getList(), on = l.indexOf(id) > -1;
      if (!on && l.length >= 30) return;
      track(on ? 'unsave_spot' : 'save_spot', { restaurant: name });
      setList(on ? l.filter(function (x) { return x !== id; }) : l.concat(id));
    });
    b._name = name; (buttons[id] = buttons[id] || []).push(b); box.appendChild(b);
  }
  function paint() {
    var l = getList();
    Object.keys(buttons).forEach(function (id) {
      var on = l.indexOf(id) > -1;
      buttons[id].forEach(function (b) {
        b.textContent = on ? 'Saved ✓' : 'Save'; b.classList.toggle('on', on);
        b.setAttribute('aria-pressed', on); b.setAttribute('aria-label', 'Save ' + b._name + ' to my list');
      });
    });
    if (!l.length) { if (bar) bar.hidden = true; document.body.style.paddingBottom = ''; return; }
    if (!bar) {
      bar = document.createElement('div'); bar.className = 'list-bar'; bar.setAttribute('role', 'region'); bar.setAttribute('aria-label', 'My list');
      var t = document.createElement('span'), v = document.createElement('a'), s = document.createElement('button');
      v.textContent = 'View'; s.type = 'button'; s.textContent = 'Send to a friend';
      s.addEventListener('click', function () {
        var a = getList(), url = listUrl(a), text = 'Where should we eat? ' + a.length + (a.length === 1 ? ' NYC spot' : ' NYC spots') + ', with what each one cooks in.';
        track('share_list', { count: a.length });
        if (navigator.share) { navigator.share({ title: 'My SeedOilFree list', text: text, url: url }).catch(function () {}); return; }
        copyText(url, function () { s.textContent = 'Link copied'; setTimeout(function () { s.textContent = 'Send to a friend'; }, 1800); });
      });
      bar.append(t, v, s); document.body.appendChild(bar);
    }
    bar.hidden = false; bar.children[0].textContent = l.length + ' saved'; bar.children[1].href = '/?list=' + l.join(',');
    document.body.style.paddingBottom = '84px';
  }
  window.closeList = function () {
    if (!banner) return;
    banner.remove(); banner = null; window._list = null;
    try { history.replaceState(null, '', '/'); } catch (e) {}
  };
  function openList() {
    var raw = home && new URLSearchParams(location.search).get('list');
    if (!raw || typeof window.applyFilters !== 'function') return;
    var ids = clean(raw.split(',')).filter(function (id) { var r = document.getElementById(id); return r && r.classList.contains('row'); });
    if (!ids.length) return;
    window._list = new Set(ids);
    banner = document.createElement('div'); banner.className = 'list-banner';
    var t = document.createElement('p'), all = document.createElement('button');
    t.textContent = ids.length + (ids.length === 1 ? ' place' : ' places') + ' on this list. Each one shows what it cooks in and how we know.';
    all.type = 'button'; all.textContent = 'See all NYC restaurants';
    all.addEventListener('click', function () { window.closeList(); window.applyFilters(); });
    banner.append(t);
    if (ids.some(function (x) { return getList().indexOf(x) < 0; })) {
      var keep = document.createElement('button'); keep.type = 'button'; keep.textContent = 'Save this list';
      keep.addEventListener('click', function () { setList(getList().concat(ids)); keep.remove(); track('keep_list', { count: ids.length }); });
      banner.append(keep);
    }
    banner.append(all);
    document.getElementById('rows').before(banner);
    window.applyFilters(); track('open_list', { count: ids.length });
    banner.scrollIntoView({ block: 'start' });
  }

  document.querySelectorAll('.row').forEach(function (row) {
    var main = row.querySelector('.row-main');
    if (!main) return;
    var name = rowName(row);
    if (!name) return;
    var box = main.querySelector('.row-actions');
    if (!box) { box = document.createElement('div'); box.className = 'row-actions'; main.appendChild(box); }

    // Directions: a plain Google Maps search for the name and neighborhood (NYC listings only)
    var locEl = row.querySelector('.row-loc'), locTxt = locEl ? locEl.textContent : '';
    if (/,\s*NY\b/.test(locTxt) && !/National chain/.test(locTxt)) {
      var street = locTxt.match(/\((\d+[^)]*)\)/);
      var where = street && !/ and /.test(street[1]) ? street[1] : locTxt.split(',')[0].trim();
      var dir = document.createElement('a');
      dir.className = 'act dir'; dir.textContent = 'Directions'; dir.target = '_blank'; dir.rel = 'noopener';
      dir.href = 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(name + ', ' + where + ', New York, NY');
      dir.addEventListener('click', function () { track('directions', { restaurant: name }); });
      box.appendChild(dir);
    }

    var share = document.createElement('button');
    share.type = 'button'; share.className = 'act share'; share.textContent = 'Share';
    share.addEventListener('click', function () {
      var url = rowUrl(row);
      var text = name + ' on SeedOilFree: how we know what they cook with.';
      track('share_listing', { restaurant: name });
      if (navigator.share) { navigator.share({ title: name, text: text, url: url }).catch(function () {}); return; }
      copyText(url, function () { var o = share.textContent; share.textContent = 'Link copied'; setTimeout(function () { share.textContent = o; }, 1800); });
    });
    var id = rowId(row);
    if (id) addSave(box, id, name);
    // lists show Save (the saved list has its own Send button); a restaurant's own page shows both
    if (!id || rowCount === 1) box.appendChild(share);

    var pill = row.querySelector('.pill.reported');
    if (pill) {
      var ask = document.createElement('button');
      ask.type = 'button'; ask.className = 'act verify'; ask.textContent = 'Help verify';
      ask.addEventListener('click', function () {
        var script = 'Hi! I am planning to eat at ' + name + '. Do you use seed oils like canola, soybean or vegetable oil in the fryer or for searing? Is the fryer shared with other foods? And what are the dressings and sauces made with? Thank you!';
        track('help_verify_copy', { restaurant: name });
        copyText(script, function () {
          var link = document.createElement('a');
          link.className = 'act verify'; link.href = FORM; link.target = '_blank'; link.rel = 'noopener';
          link.textContent = 'Copied. Ask them, then tell us what they said →';
          link.addEventListener('click', function () { track('help_verify_report', { restaurant: name }); });
          ask.replaceWith(link);
        });
      });
      box.appendChild(ask);
    }
  });
  paint();
  openList();
})();
