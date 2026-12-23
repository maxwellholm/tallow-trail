/* Share and Help-verify buttons for listing cards. Loaded on the homepage and every generated page. */
(function () {
  var FORM = 'https://docs.google.com/forms/d/e/1FAIpQLScsp772u4Dn8vuZAyEnDB0y6Jvti7MJqHUeB5YC0RHwp_Le4Q/viewform?usp=sharing';
  var css = document.createElement('style');
  css.textContent = '.row-actions button.act{font:inherit;font-size:13px;font-weight:700;padding:6px 12px;border-radius:999px;border:1px solid var(--sage);color:var(--sage);background:transparent;cursor:pointer}' +
    '.row-actions a.act.verify{border-style:dashed}';
  document.head.appendChild(css);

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
    box.appendChild(share);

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
})();
