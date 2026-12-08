/* Accessibility probe for the TAVORA snapshot harness.
 *
 * Why hand-written: neither axe-core nor Lighthouse is installed in this
 * project, and the completion brief forbids adding a dependency to get
 * them. So this covers the checklist the brief names, in the framed
 * document, at whatever width and theme the harness has loaded.
 *
 * It is NOT a WCAG conformance claim. It finds machine-checkable
 * failures; judgement items (is this alt text meaningful, is this tab
 * order logical, does a screen reader announce this usefully) still need
 * a person, and the report says so.
 *
 * Load it in the harness page, then: a11yAudit(frame.contentWindow)
 */
(function (host) {
  'use strict';

  // ---- colour -----------------------------------------------------------
  function parseColor(s) {
    const m = String(s).match(/rgba?\(([^)]+)\)/);
    if (!m) return null;
    const p = m[1].split(/[\s,/]+/).filter(Boolean).map(Number);
    return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 };
  }

  function over(fg, bg) {            // fg composited onto an opaque bg
    const a = fg.a;
    return { r: fg.r * a + bg.r * (1 - a), g: fg.g * a + bg.g * (1 - a), b: fg.b * a + bg.b * (1 - a), a: 1 };
  }

  function luminance(c) {
    const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
  }

  function ratio(a, b) {
    const la = luminance(a), lb = luminance(b);
    return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
  }

  // The nearest ancestor that actually paints a background, so text on a
  // transparent card is compared against what is really behind it. A
  // photograph is unknowable from here, so the element is skipped rather
  // than guessed at.
  function backdrop(el, win) {
    for (let p = el; p; p = p.parentElement) {
      const cs = win.getComputedStyle(p);
      if (cs.backgroundImage && cs.backgroundImage !== 'none') return { unknown: true };
      const c = parseColor(cs.backgroundColor);
      if (c && c.a === 1) return c;
      if (c && c.a > 0) {
        const under = backdrop(p.parentElement, win);
        if (!under || under.unknown) return { unknown: true };
        return over(c, under);
      }
    }
    return { r: 255, g: 255, b: 255, a: 1 };
  }

  // Photographs are not always an ancestor's background: the customer hero
  // and the dish cards paint an absolutely-positioned <img> UNDER the text,
  // and the sticky top nav floats over that hero. Walking the ancestor
  // chain alone therefore compares light-pinned type against the page's
  // paper colour and reports a 1.05:1 failure for type that is in fact
  // sitting on a dark photo. Anything whose box overlaps such a surface is
  // left to the human pass instead.
  function imageSurfaces(d, win) {
    const boxes = [];
    for (const el of d.querySelectorAll('img, [style*="background-image"], .qj-hero, .qj-food__media, .qj-scrim')) {
      const cs = win.getComputedStyle(el);
      if (cs.display === 'none' || cs.visibility === 'hidden') continue;
      if (el.tagName !== 'IMG' && cs.backgroundImage === 'none' && !el.querySelector('img')) continue;
      const r = el.getBoundingClientRect();
      if (r.width > 8 && r.height > 8) boxes.push(r);
    }
    return boxes;
  }

  function overImage(el, boxes) {
    const r = el.getBoundingClientRect();
    if (!r.width || !r.height) return false;
    return boxes.some((b) => r.left < b.right && r.right > b.left && r.top < b.bottom && r.bottom > b.top);
  }

  // ---- accessible name --------------------------------------------------
  function accName(el, win) {
    const labelled = el.getAttribute('aria-labelledby');
    if (labelled) {
      const txt = labelled.split(/\s+/)
        .map((id) => { const n = el.ownerDocument.getElementById(id); return n ? n.textContent : ''; })
        .join(' ').trim();
      if (txt) return txt;
    }
    const aria = (el.getAttribute('aria-label') || '').trim();
    if (aria) return aria;
    // <input type=submit|button|reset> is named by its value attribute.
    if (el.tagName === 'INPUT' && /^(submit|button|reset)$/i.test(el.type || '')) {
      const v = (el.getAttribute('value') || '').trim();
      if (v) return v;
      if (/^(submit|reset)$/i.test(el.type)) return el.type;   // the UA default label
    }
    if (el.tagName === 'INPUT' && /^image$/i.test(el.type || '')) {
      const a = (el.getAttribute('alt') || '').trim();
      if (a) return a;
    }
    if (el.id) {
      const lab = el.ownerDocument.querySelector('label[for="' + CSS.escape(el.id) + '"]');
      if (lab && lab.textContent.trim()) return lab.textContent.trim();
    }
    const wrap = el.closest ? el.closest('label') : null;
    if (wrap && wrap.textContent.trim()) return wrap.textContent.trim();
    const text = (el.textContent || '').trim();
    if (text) return text;
    const alt = el.querySelector && el.querySelector('img[alt]');
    if (alt && alt.getAttribute('alt').trim()) return alt.getAttribute('alt').trim();
    const title = (el.getAttribute('title') || '').trim();
    if (title) return title;
    const ph = (el.getAttribute('placeholder') || '').trim();
    if (ph) return ph;
    return '';
  }

  function sel(el) {
    return el.tagName.toLowerCase() +
      (el.id ? '#' + el.id : '') +
      (el.className && typeof el.className === 'string' && el.className.trim()
        ? '.' + el.className.trim().split(/\s+/).slice(0, 3).join('.') : '');
  }

  host.a11yAudit = function (win) {
    const d = win.document;
    const f = [];
    const add = (rule, impact, el, detail) => f.push({ rule, impact, el: el ? sel(el) : '', detail });
    const shown = (el) => {
      const cs = win.getComputedStyle(el);
      return cs.display !== 'none' && cs.visibility !== 'hidden' &&
             !el.closest('[hidden], [aria-hidden="true"]');
    };

    // 1 — headings
    const heads = [...d.querySelectorAll('h1,h2,h3,h4,h5,h6')].filter(shown);
    const h1s = heads.filter((h) => h.tagName === 'H1');
    if (h1s.length === 0) add('heading-h1-missing', 'serious', null, 'the page has no visible h1');
    if (h1s.length > 1) add('heading-h1-multiple', 'moderate', null, h1s.length + ' h1 elements');
    let prev = 0;
    for (const h of heads) {
      const lvl = +h.tagName[1];
      if (prev && lvl > prev + 1) {
        add('heading-level-skipped', 'moderate', h, 'h' + prev + ' -> h' + lvl + ': "' + h.textContent.trim().slice(0, 40) + '"');
      }
      prev = lvl;
    }

    // 2 — controls and their names
    for (const el of d.querySelectorAll('button, a[href], [role="button"]')) {
      if (!shown(el)) continue;
      if (!accName(el, win)) add('control-no-name', 'critical', el, 'no accessible name');
    }
    for (const el of d.querySelectorAll('input:not([type=hidden]), select, textarea')) {
      if (!shown(el)) continue;
      const n = accName(el, win);
      if (!n) add('field-no-label', 'critical', el, 'form control has no label');
      // <input type=submit|button|reset|image> is named by value/alt, which
      // is the correct markup, not a placeholder fallback.
      else if (!/^(submit|button|reset|image)$/i.test(el.type || '') &&
               (!el.labels || !el.labels.length) &&
               !el.getAttribute('aria-label') && !el.getAttribute('aria-labelledby')) {
        add('field-placeholder-only', 'serious', el, 'named only by placeholder/title: "' + n.slice(0, 30) + '"');
      }
    }

    // 3 — images
    for (const img of d.querySelectorAll('img')) {
      if (!shown(img)) continue;
      if (!img.hasAttribute('alt')) add('img-no-alt', 'critical', img, 'src=' + (img.getAttribute('src') || '').slice(-40));
    }
    // A decorative icon font that is not hidden is read out as nothing
    // useful, so it should carry aria-hidden.
    for (const i of d.querySelectorAll('i[class*="bi-"], span[class*="bi-"]')) {
      if (!shown(i)) continue;
      if (!i.hasAttribute('aria-hidden') && !i.textContent.trim() && !accName(i, win)) {
        add('icon-not-hidden', 'minor', i, 'decorative icon without aria-hidden');
      }
    }

    // 4 — tables
    for (const t of d.querySelectorAll('table')) {
      if (!shown(t)) continue;
      // A table marked up as layout is not announced as a table at all,
      // so headers are neither expected nor wanted. The receipt uses this
      // for its label/amount blocks.
      const role = (t.getAttribute('role') || '').toLowerCase();
      if (role === 'presentation' || role === 'none') continue;
      const th = t.querySelectorAll('th');
      if (!th.length) { add('table-no-headers', 'serious', t, 'data table with no th'); continue; }
      for (const cell of th) {
        if (!cell.getAttribute('scope') && !cell.closest('thead')) {
          add('th-no-scope', 'minor', cell, 'th outside thead without scope');
        }
      }
    }

    // 5 — landmarks and document
    if (!d.querySelector('main, [role=main]')) add('no-main-landmark', 'serious', null, 'no main landmark');
    if (!d.documentElement.getAttribute('lang')) add('no-lang', 'serious', null, 'html has no lang');
    const navs = [...d.querySelectorAll('nav, [role=navigation]')].filter(shown);
    if (navs.length > 1) {
      for (const n of navs) {
        if (!accName(n, win) && !n.getAttribute('aria-label') && !n.getAttribute('aria-labelledby')) {
          add('nav-unnamed', 'minor', n, navs.length + ' navigation landmarks, this one unnamed');
        }
      }
    }

    // 6 — dialogs
    for (const dlg of d.querySelectorAll('[role=dialog], [role=alertdialog], dialog, .modal')) {
      const name = dlg.getAttribute('aria-label') || dlg.getAttribute('aria-labelledby');
      if (!name) add('dialog-no-name', 'serious', dlg, 'dialog without an accessible name');
    }

    // 7 — duplicate ids (an aria-labelledby or a label[for] then points at
    // whichever happens to be first)
    const seen = new Map();
    for (const el of d.querySelectorAll('[id]')) {
      const id = el.id;
      seen.set(id, (seen.get(id) || 0) + 1);
    }
    for (const [id, n] of seen) if (n > 1) add('duplicate-id', 'serious', null, '#' + id + ' appears ' + n + ' times');

    // 8 — tab order
    for (const el of d.querySelectorAll('[tabindex]')) {
      const t = +el.getAttribute('tabindex');
      if (t > 0) add('positive-tabindex', 'serious', el, 'tabindex=' + t + ' overrides document order');
    }

    // 9 — contrast, against the composited backdrop
    const textNodes = d.evaluate('//text()[normalize-space(.)!=""]', d, null, 6, null);
    const checked = new Set();
    const imgBoxes = imageSurfaces(d, win);
    let overImageSkipped = 0;
    for (let i = 0; i < textNodes.snapshotLength; i++) {
      const el = textNodes.snapshotItem(i).parentElement;
      if (!el || checked.has(el) || !shown(el)) continue;
      if (el.closest('.visually-hidden, .visually-hidden-focusable')) continue;
      checked.add(el);
      // WCAG 1.4.3 exempts inactive controls, which is what Bootstrap's
      // greyed `.disabled` pagination buttons are.
      if (el.closest('[disabled], .disabled, [aria-disabled="true"], fieldset[disabled]')) continue;
      const cs = win.getComputedStyle(el);
      const fg = parseColor(cs.color);
      if (!fg) continue;
      if (overImage(el, imgBoxes)) { overImageSkipped++; continue; }
      const bg = backdrop(el, win);
      if (!bg || bg.unknown) continue;          // text over a photograph
      const size = parseFloat(cs.fontSize);
      const weight = +cs.fontWeight || 400;
      const large = size >= 24 || (size >= 18.66 && weight >= 700);
      const need = large ? 3 : 4.5;
      const got = ratio(over(fg, bg), bg);
      if (got < need - 0.05) {
        add('contrast', got < need - 1 ? 'serious' : 'moderate', el,
            got.toFixed(2) + ':1 (needs ' + need + ') ' + cs.color + ' on rgb(' +
            Math.round(bg.r) + ',' + Math.round(bg.g) + ',' + Math.round(bg.b) + ') — "' +
            el.textContent.trim().slice(0, 32) + '"');
      }
    }

    // 10 — a visible focus indicator.
    //
    // Calling el.focus() is NOT a test for this: Chrome only applies
    // :focus-visible when its own heuristic says the focus came from the
    // keyboard, so a scripted focus reports every control as unstyled.
    // Instead each focusable element is matched against the
    // :focus-visible rules the loaded stylesheets actually declare, and
    // the rule's own declarations are read to see whether it paints
    // anything. A real keyboard pass is still needed to confirm the
    // indicator is *legible*; this only proves one is specified.
    const focusRules = [];
    for (const sheet of d.styleSheets) {
      let rules;
      try { rules = sheet.cssRules; } catch (e) { continue; }   // cross-origin
      const walk = (list) => {
        for (const r of list) {
          // A CSSStyleRule now carries its own (usually empty) cssRules
          // for CSS nesting, and an empty CSSRuleList is truthy. Testing
          // it first therefore recursed past every plain rule and found
          // nothing, so selectorText is read before descending.
          if (r.selectorText && /:focus(-visible)?\b/.test(r.selectorText) &&
              /outline|box-shadow|border|background|color/.test((r.style && r.style.cssText) || '')) {
            focusRules.push(r.selectorText);
          }
          if (r.cssRules && r.cssRules.length) walk(r.cssRules);
        }
      };
      walk(rules);
    }
    // Strip the pseudo-class so the selector can be matched against the
    // element in its resting state.
    const bare = focusRules
      .flatMap((s) => s.split(','))
      .map((s) => s.replace(/:focus-visible/g, '').replace(/:focus/g, '').trim());
    // A bare `:focus-visible { outline: ... }` strips to the empty string.
    // That is the universal indicator and covers every control, so it must
    // not be filtered out as if it matched nothing.
    const universal = bare.some((s) => s === '');
    const selectors = bare.filter(Boolean);
    const covered = (el) => universal ||
      selectors.some((s) => { try { return el.matches(s); } catch (e) { return false; } });

    for (const el of d.querySelectorAll('a[href], button, input:not([type=hidden]), select, textarea, [tabindex="0"]')) {
      if (!shown(el)) continue;
      if (el.closest('.visually-hidden, .visually-hidden-focusable')) continue;
      if (!covered(el)) add('focus-no-rule', 'serious', el, 'no :focus-visible rule in the loaded stylesheets matches this control');
    }

    // 11 — status regions
    const live = d.querySelectorAll('[aria-live], [role=status], [role=alert]');
    return {
      findings: f,
      counts: f.reduce((acc, x) => { acc[x.impact] = (acc[x.impact] || 0) + 1; return acc; }, {}),
      liveRegions: live.length,
      overImageSkipped,
      note: 'Machine-checkable failures only. Alt-text quality, tab-order logic, the ' +
            'legibility of the focus ring, and ' + overImageSkipped + ' text elements ' +
            'painted over photography are not decidable here and need a manual pass.'
    };
  };
})(window);
