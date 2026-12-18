(function main() {
  if (window.__uiux?._stop) window.__uiux._stop();
  const MAX = 6;
  const cap = (list, n = MAX) => {
    const count = new Map();
    for (const x of list) count.set(x, (count.get(x) || 0) + 1);
    const a = [...count].map(([x, c]) => (c > 1 ? `${x} x${c}` : x));
    return a.length > n ? a.slice(0, n).concat(`+${a.length - n} more`) : a;
  };
  const label = (el) => {
    const id = el.id ? `#${el.id}` : '';
    const cls = typeof el.className === 'string' ? el.className.split(/\s+/).filter(Boolean).slice(0, 2).map((c) => `.${c}`).join('') : '';
    const text = (el.innerText || el.getAttribute('aria-label') || el.getAttribute('alt') || '').trim().replace(/\s+/g, ' ').slice(0, 30);
    return `${el.localName}${id}${cls}${text ? ` "${text}"` : ''}`;
  };
  const parentOf = (el) => el.parentElement || el.parentNode?.host || null;
  const deep = () => {
    const out = [];
    const walk = (root) => { for (const el of root.querySelectorAll('*')) { out.push(el); if (el.shadowRoot) walk(el.shadowRoot); } };
    walk(document.body);
    return out;
  };
  const pathOf = (el, memo) => {
    if (!el || el === document.body) return 'body';
    if (memo.has(el)) return memo.get(el);
    let i = 0;
    for (let s = el.previousElementSibling; s; s = s.previousElementSibling) if (s.localName === el.localName) i++;
    const p = `${pathOf(parentOf(el), memo)}${el.parentElement ? '>' : '>#>'}${el.localName}${i ? `:${i}` : ''}`;
    memo.set(el, p);
    return p;
  };
  const visible = (el, cs = getComputedStyle(el)) => {
    const r = el.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && cs.visibility !== 'hidden' && cs.display !== 'none' && +cs.opacity > 0;
  };
  const rgba = (s) => {
    const m = s.match(/rgba?\(([^)]+)\)/);
    if (!m) return null;
    const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number);
    return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1];
  };
  const lum = ([r, g, b]) => {
    const f = (c) => { c /= 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const blend = (top, under) => [0, 1, 2].map((i) => top[i] * top[3] + under[i] * (1 - top[3])).concat(1);
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
  const ownText = (el) => [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent.trim()).filter(Boolean).join(' ');

  const accName = (el) => {
    const by = el.getAttribute('aria-labelledby');
    if (by) return by.split(/\s+/).map((id) => (el.getRootNode().getElementById?.(id) || document.getElementById(id))?.innerText || '').join(' ').trim();
    if (el.getAttribute('aria-label')) return el.getAttribute('aria-label').trim();
    if (el.labels && el.labels.length) return [...el.labels].map((l) => l.innerText).join(' ').trim();
    const text = (el.innerText || '').trim();
    if (text) return text;
    const img = el.querySelector('img[alt]');
    if (img && img.alt.trim()) return img.alt.trim();
    const svgTitle = el.querySelector('svg title');
    if (svgTitle) return svgTitle.textContent.trim();
    if (['submit', 'button', 'reset'].includes(el.type) && el.value) return el.value;
    return '';
  };

  const sheets = () => {
    const out = { hide: [], show: [], reduced: false, dark: false, unreadable: 0 };
    const walk = (rules) => {
      for (const r of rules) {
        if (r.media && /prefers-reduced-motion/.test(r.media.mediaText)) out.reduced = true;
        if (r.media && /prefers-color-scheme:\s*dark/.test(r.media.mediaText)) out.dark = true;
        if (r.cssRules) walk(r.cssRules);
        if (!r.selectorText) continue;
        const st = r.style;
        if (/:focus/.test(r.selectorText)) out.show.push(r.selectorText.replace(/:focus(-visible|-within)?/g, '') || '*');
        else if (st.outlineStyle === 'none' || st.outlineWidth === '0px') out.hide.push(r.selectorText);
      }
    };
    for (const s of document.styleSheets) { try { walk(s.cssRules); } catch { out.unreadable++; } }
    return out;
  };
  const matchesAny = (el, list) => list.some((s) => { try { return el.matches(s); } catch { return false; } });

  const measure = () => {
    const rects = new Map();
    const styles = new Map();
    const R = (el) => { if (!rects.has(el)) rects.set(el, el.getBoundingClientRect()); return rects.get(el); };
    const C = (el) => { if (!styles.has(el)) styles.set(el, getComputedStyle(el)); return styles.get(el); };
    const vis = (el, cs = C(el)) => { const r = R(el); return r.width > 1 && r.height > 1 && cs.visibility !== 'hidden' && cs.display !== 'none' && +cs.opacity > 0; };
    const vw = document.documentElement.clientWidth;
    const all = deep();
    const bgMemo = new Map();
    const backdrop = (el) => {
      if (!el) return { color: [255, 255, 255, 1] };
      if (bgMemo.has(el)) return bgMemo.get(el);
      const cs = C(el);
      let v;
      if (cs.backgroundImage !== 'none') v = { image: /gradient/.test(cs.backgroundImage) ? 'gradient' : 'image' };
      else {
        const c = rgba(cs.backgroundColor);
        if (c && c[3] >= 1) v = { color: c };
        else {
          const under = backdrop(parentOf(el));
          v = !c || !c[3] || under.image ? under : { color: blend(c, under.color) };
        }
      }
      bgMemo.set(el, v);
      return v;
    };
    const opMemo = new Map();
    const opacityOf = (el) => {
      if (!el) return 1;
      if (!opMemo.has(el)) opMemo.set(el, +C(el).opacity * opacityOf(parentOf(el)));
      return opMemo.get(el);
    };
    const out = { url: location.href, width: innerWidth, lang: document.documentElement.lang || null };
    out.sideways = document.documentElement.scrollWidth - vw;

    const media = all.filter((e) => /^(img|video|canvas|picture|iframe)$/.test(e.localName) && vis(e))
      .map((e) => [e, R(e)]).filter(([, r]) => r.width > 40 && r.height > 40);
    const contrast = new Map();
    const unknown = new Map();
    const families = new Set();
    const small = [];
    const lines = [];
    for (const el of all) {
      if (el.closest('svg') || !ownText(el)) continue;
      const cs = C(el);
      if (!vis(el, cs)) continue;
      families.add(cs.fontFamily.split(',')[0].replace(/["']/g, '').trim());
      const size = parseFloat(cs.fontSize);
      if (size < 12) small.push(`${label(el)} ${size}px`);
      const r = R(el);
      const cx = (r.left + r.right) / 2;
      const cy = (r.top + r.bottom) / 2;
      const over = media.find(([m, mr]) => !m.contains(el) && !el.contains(m) && cx > mr.left && cx < mr.right && cy > mr.top && cy < mr.bottom);
      const bg = backdrop(el);
      const fg = rgba(cs.color);
      if (over || bg.image) unknown.set(label(el), `${label(el)} over ${over ? over[0].localName : bg.image}`);
      else if (fg && bg.color) {
        fg[3] *= opacityOf(el);
        const k = ratio(blend(fg, bg.color), bg.color);
        const large = size >= 24 || (size >= 18.66 && +cs.fontWeight >= 700);
        if (k < (large ? 3 : 4.5)) contrast.set(`${cs.color} on rgb(${bg.color.slice(0, 3).map(Math.round)})`, `${k.toFixed(2)}:1 ${size}px e.g. ${label(el)}`);
      }
      if (/^(P|LI|DD|BLOCKQUOTE)$/.test(el.tagName)) {
        const chars = r.width / (size * 0.5);
        if (chars > 80 && (el.innerText || '').length > 160) lines.push(`${label(el)} ~${Math.round(chars)} chars/line`);
      }
    }
    out.contrast = cap([...contrast].map(([k, v]) => `${k}: ${v}`));
    out.contrastUnknown = cap([...unknown.values()]);
    out.fontFamilies = [...families];
    out.smallText = cap(small);
    out.lineLength = cap(lines);

    const sh = sheets();
    const hits = [];
    const unnamed = [];
    const placeholderOnly = [];
    const noFocus = new Set();
    const sel = 'a[href],button,input:not([type=hidden]),select,textarea,summary,[role=button],[role=link],[tabindex]:not([tabindex="-1"])';
    for (const el of all) {
      if (!el.matches(sel) || !vis(el)) continue;
      const r = R(el);
      if ((r.width < 24 || r.height < 24) && !(el.localName === 'a' && C(el).display === 'inline')) hits.push(`${label(el)} ${Math.round(r.width)}x${Math.round(r.height)}`);
      const name = accName(el);
      if (!name) (el.placeholder ? placeholderOnly : unnamed).push(label(el) + (el.placeholder ? ` placeholder="${el.placeholder}"` : ''));
      else if (el.placeholder && !(el.labels && el.labels.length) && !el.getAttribute('aria-label')) placeholderOnly.push(label(el));
      if (matchesAny(el, sh.hide) && !matchesAny(el, sh.show)) noFocus.add(el.localName);
    }
    out.smallHitArea = cap(hits);
    out.noName = cap(unnamed);
    out.placeholderOnly = cap(placeholderOnly);
    out.focusRemoved = [...noFocus];
    out.vagueLinks = cap(all.filter((a) => a.matches('a[href]') && vis(a)).map((a) => a.innerText.trim())
      .filter((t) => /^(click here|here|more|read more|learn more|link)$/i.test(t)));

    out.images = cap(all.filter((e) => e.localName === 'img' && vis(e)).map((img) => {
      const notes = [];
      if (!img.getAttribute('width') && !img.getAttribute('height') && C(img).aspectRatio === 'auto') notes.push('no width/height or aspect-ratio (layout shift)');
      if (!img.hasAttribute('alt')) notes.push('no alt');
      const scale = R(img).width / (img.naturalWidth || 1);
      if (img.naturalWidth && scale > 1.1) notes.push(`upscaled ${scale.toFixed(1)}x`);
      if (R(img).right > vw + 0.5) notes.push('past the viewport edge');
      return notes.length ? `${label(img)} ${img.naturalWidth}x${img.naturalHeight}: ${notes.join(', ')}` : null;
    }).filter(Boolean));

    const clipMemo = new Map();
    const clipped = (el) => {
      if (!el || el === document.body) return false;
      if (!clipMemo.has(el)) clipMemo.set(el, /auto|scroll|hidden|clip/.test(C(el).overflowX) || clipped(parentOf(el)));
      return clipMemo.get(el);
    };
    const wide = all.filter((el) => {
      const r = R(el);
      return r.width && r.right > vw + 0.5 && !clipped(parentOf(el));
    });
    const wideSet = new Set(wide);
    const outer = (el) => { for (let q = parentOf(el); q; q = parentOf(q)) if (wideSet.has(q)) return false; return true; };
    out.overflowing = cap(wide.filter(outer).map((el) => `${label(el)} right=${Math.round(R(el).right)}`));

    const td = all.find((e) => /^(td|th)$/.test(e.localName) && /^[\s$€£₩¥-]*[\d.,]+\s*%?$/.test(e.innerText) && !/tabular/.test(C(e).fontVariantNumeric));
    out.numbersNotTabular = td ? [label(td)] : [];

    const kinds = new Map();
    for (const a of document.getAnimations()) {
      const t = a.effect?.getTiming?.() || {};
      const k = `${a.animationName || a.transitionProperty || 'script'} ${t.duration}ms x${t.iterations}`;
      const e = kinds.get(k) || { n: 0, on: a.effect?.target ? label(a.effect.target) : '?' };
      e.n++;
      kinds.set(k, e);
    }
    out.animations = cap([...kinds].map(([k, e]) => `${k} on ${e.on}${e.n > 1 ? ` and ${e.n - 1} more` : ''}`));
    out.reducedMotionRule = sh.reduced;

    out.overlays = cap(all.filter((el) => {
      const cs = C(el);
      if ((cs.position !== 'fixed' && cs.position !== 'absolute') || !vis(el, cs)) return false;
      const r = R(el);
      return r.width * r.height > innerWidth * innerHeight * 0.5;
    }).map((el) => `${label(el)} role=${el.getAttribute('role') || '-'} aria-modal=${el.getAttribute('aria-modal') || '-'} focusInside=${el.contains(document.activeElement)}`), 3);

    out.blind = cap(all.filter((el) => vis(el) && (/^(canvas|video|iframe|embed|object)$/.test(el.localName)
      || (el.localName.includes('-') && !el.shadowRoot && !el.children.length && !el.textContent.trim())))
      .map((el) => { const r = R(el); return `${label(el)} ${Math.round(r.width)}x${Math.round(r.height)} at ${Math.round(r.left + scrollX)},${Math.round(r.top + scrollY)}`; }));
    if (sh.unreadable) out.unreadableStyleSheets = sh.unreadable;
    out.darkTheme = sh.dark;

    for (const k of Object.keys(out)) if (Array.isArray(out[k]) && !out[k].length) delete out[k];
    return out;
  };

  const screenKey = () => location.pathname + location.hash;
  const lastAudit = new Map();
  const audit = (mode) => {
    const out = measure();
    const scheme = matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    let seenThemes = {};
    try { seenThemes = JSON.parse(sessionStorage.getItem('__uiux_themes') || '{}'); } catch {}
    seenThemes[screenKey()] = [...new Set([...(seenThemes[screenKey()] || []), scheme])];
    try { sessionStorage.setItem('__uiux_themes', JSON.stringify(seenThemes)); } catch {}
    if (out.darkTheme && scheme === 'dark') {
      const missing = Object.keys(seenThemes).filter((k) => !seenThemes[k].includes('dark'));
      if (missing.length) out.notYetAuditedInDark = missing;
    }
    const prev = lastAudit.get(screenKey());
    lastAudit.set(screenKey(), out);
    if (mode !== 'diff' || !prev) return out;
    const d = { url: out.url, width: out.width, diff: true };
    for (const k of new Set([...Object.keys(prev), ...Object.keys(out)])) {
      if (k === 'url' || k === 'width') continue;
      const a = [].concat(prev[k] ?? []).map(String);
      const b = [].concat(out[k] ?? []).map(String);
      const added = b.filter((x) => !a.includes(x));
      const gone = a.filter((x) => !b.includes(x));
      if (added.length || gone.length) d[k] = { added, gone };
    }
    return d;
  };

  const RING = ['outlineStyle', 'outlineWidth', 'outlineColor', 'boxShadow', 'borderColor', 'backgroundColor', 'textDecorationLine', 'color'];
  const focusWalk = () => {
    if (!document.hasFocus()) return { notMeasured: 'the page has no focus, so :focus styles do not apply: press Tab once in the page, then run again' };
    const sel = 'a[href],button,input:not([type=hidden]),select,textarea,summary,iframe,[tabindex],[contenteditable=""],[contenteditable=true],audio[controls],video[controls]';
    const stops = deep().filter((e) => e.matches(sel) && !e.disabled && e.tabIndex >= 0 && !e.closest('[inert]') && visible(e));
    const ordered = stops.filter((e) => e.tabIndex > 0).sort((a, b) => a.tabIndex - b.tabIndex).concat(stops.filter((e) => e.tabIndex === 0));
    const prev = document.activeElement;
    const noRing = [];
    const refused = [];
    const hiddenStops = [];
    const jumps = [];
    let keyboardVisible = 0;
    let last = null;
    for (const el of ordered.slice(0, 200)) {
      const before = getComputedStyle(el);
      const was = RING.map((k) => before[k]).join('|');
      el.focus({ preventScroll: true });
      if (document.activeElement !== el && !el.contains(document.activeElement) && el.shadowRoot?.activeElement == null) { refused.push(label(el)); continue; }
      if (el.matches(':focus-visible')) keyboardVisible++;
      const after = getComputedStyle(el);
      const ring = (after.outlineStyle !== 'none' && parseFloat(after.outlineWidth) > 0) || RING.map((k) => after[k]).join('|') !== was;
      if (!ring) noRing.push(label(el));
      if (el.closest('[aria-hidden=true]')) hiddenStops.push(label(el));
      const r = el.getBoundingClientRect();
      const y = r.top + scrollY;
      if (last && y < last.y - 40) jumps.push(`${last.label} -> ${label(el)}`);
      last = { y, label: label(el) };
    }
    if (prev && prev.focus) prev.focus({ preventScroll: true }); else document.activeElement?.blur?.();
    if (S.base) { S.base = snap(); S.pre = null; S.muts = []; }
    const out = { stops: ordered.length };
    if (ordered.length > 200) out.checked = 200;
    if (noRing.length) out.noRing = cap(noRing);
    if (refused.length) out.refusedFocus = cap(refused);
    if (hiddenStops.length) out.inAriaHidden = cap(hiddenStops);
    if (jumps.length) out.orderJumpsUp = cap(jumps, 4);
    if (ordered.length && !keyboardVisible) out.modality = 'mouse: press Tab once and run again, :focus-visible rules did not apply';
    return out;
  };

  const STATE = ['aria-expanded', 'aria-pressed', 'aria-checked', 'aria-selected', 'aria-current', 'aria-invalid', 'aria-busy', 'aria-disabled', 'open', 'disabled', 'hidden'];
  const ITEM = 'img,input,select,textarea,button,svg,canvas,video,progress,meter,details,dialog,[role],[aria-expanded],[aria-pressed],[aria-checked],[aria-selected]';
  const S = { base: null, pre: null, inputAt: 0, muts: [], noise: new Map(), prefix: new Map(), seen: new Set() };

  const snap = () => {
    const memo = new Map();
    const fixedOf = new Map();
    const items = new Map();
    const anim = new Set();
    for (const a of document.getAnimations()) if (a.playState === 'running' && a.effect?.target) anim.add(a.effect.target);
    let truncated = 0;
    const isFixed = (el) => {
      if (!el || el === document.body) return false;
      if (!fixedOf.has(el)) { const pos = getComputedStyle(el).position; fixedOf.set(el, pos === 'fixed' || pos === 'sticky' || isFixed(parentOf(el))); }
      return fixedOf.get(el);
    };
    for (const el of deep()) {
      if (el.shadowRoot) observe(el.shadowRoot);
      const own = ownText(el);
      if (!own && !el.matches(ITEM)) continue;
      const cs = getComputedStyle(el);
      if (!visible(el, cs)) continue;
      const fixed = isFixed(el);
      if (items.size >= 6000) { truncated++; continue; }
      let moving = false;
      for (let p = el; p && !moving; p = parentOf(p)) moving = anim.has(p);
      const r = el.getBoundingClientRect();
      const dx = fixed ? 0 : scrollX;
      const dy = fixed ? 0 : scrollY;
      items.set(pathOf(el, memo), {
        el,
        fixed,
        moving,
        hover: el.matches(':hover'),
        text: own.slice(0, 300),
        value: String(el.value ?? ''),
        state: STATE.map((a) => el.getAttribute(a) ?? '').join(',') + (el.checked ? 'C' : '') + (el.selected ? 'S' : ''),
        cls: typeof el.className === 'string' ? el.className : '',
        paint: `${cs.color}|${cs.backgroundColor}|${cs.borderColor}|${Math.round(+cs.opacity * 10)}`,
        rect: [r.left + dx, r.top + dy, r.right + dx, r.bottom + dy].map(Math.round),
      });
    }
    let f = document.activeElement;
    while (f?.shadowRoot?.activeElement) f = f.shadowRoot.activeElement;
    const focused = f && f !== document.body;
    return { url: location.href, focus: focused ? pathOf(f, memo) : '', focusEl: focused ? f : null, focusLabel: focused ? label(f) : 'body', items, truncated };
  };

  const noisy = (k) => {
    if (S.noise.has(k)) return S.noise.get(k);
    for (const [p, kind] of S.prefix) if (k.startsWith(`${p}>`)) return kind;
    return null;
  };
  const sig = (x, level) => [x.text, x.value, x.state, level < 2 ? x.cls : '', level < 1 ? x.paint : '', level < 1 ? x.rect.join() : ''].join('|');
  const diff = (a, b) => {
    const out = { changed: [], shifted: [], added: [], removed: [], ignored: 0, keys: [] };
    for (const k of new Set([...a.items.keys(), ...b.items.keys()])) {
      const x = a.items.get(k);
      const y = b.items.get(k);
      const n = noisy(k);
      if (x && y) {
        const level = n === 'look' ? 2 : (x.moving || y.moving || x.hover || y.hover ? 1 : 0);
        if (n === 'all' || sig(x, level) === sig(y, level)) { if (n && sig(x, 0) !== sig(y, 0)) out.ignored++; continue; }
        const w = (r) => `${r[2] - r[0]}x${r[3] - r[1]}`;
        if (sig(x, 1) === sig(y, 1) && x.paint === y.paint && w(x.rect) === w(y.rect)) { out.shifted.push(y); continue; }
        if (x.text !== y.text) { if (y.text) out.added.push(y.text); if (x.text) out.removed.push(x.text); }
      } else if (n === 'all') { out.ignored++; continue; } else if (y) { if (y.text) out.added.push(y.text); } else if (x.text) out.removed.push(x.text);
      out.changed.push(y || x);
      out.keys.push(k);
    }
    if (!out.changed.length && out.shifted.length) { out.changed = out.shifted; out.onlyMoved = true; }
    return out;
  };

  const learn = (a, b) => {
    const d = diff(a, b);
    const late = [];
    const idle = S.muts.filter((m) => m.t < S.inputAt);
    const times = (k) => idle.filter((m) => k === m.path || k.startsWith(`${m.path}>`)).map((m) => m.t);
    for (const k of d.keys) {
      const t = times(k);
      const repeats = t.length > 1 && Math.max(...t) - Math.min(...t) >= 250;
      if (repeats || S.seen.has(k)) {
        const x = a.items.get(k);
        const y = b.items.get(k);
        S.noise.set(k, x && y && x.text === y.text && x.value === y.value && x.state === y.state ? 'look' : 'all');
      } else {
        S.seen.add(k);
        const y = b.items.get(k);
        if (y && y.text) late.push(y.text.slice(0, 40));
      }
    }
    const count = b.items.size || 1;
    const byPath = new Map();
    for (const m of idle) (byPath.get(m.path) || byPath.set(m.path, []).get(m.path)).push(m);
    for (const [p, ms] of byPath) {
      const t = ms.map((m) => m.t);
      if (t.length < 2 || Math.max(...t) - Math.min(...t) < 250) continue;
      let inside = 0;
      for (const k of b.items.keys()) if (k.startsWith(`${p}>`)) inside++;
      if (inside && inside <= 50 && inside / count <= 0.1) S.prefix.set(p, ms.every((m) => m.kind === 'look') ? 'look' : 'all');
    }
    return late;
  };

  const cluster = (rects) => {
    let out = rects.map((r) => r.slice());
    for (let merged = true; merged;) {
      merged = false;
      const next = [];
      for (const r of out) {
        const o = next.find((q) => r[0] - 48 < q[2] && q[0] - 48 < r[2] && r[1] - 48 < q[3] && q[1] - 48 < r[3]);
        if (o) { o[0] = Math.min(o[0], r[0]); o[1] = Math.min(o[1], r[1]); o[2] = Math.max(o[2], r[2]); o[3] = Math.max(o[3], r[3]); merged = true; } else next.push(r);
      }
      out = next;
    }
    return out;
  };

  const change = async ({ wait = 4000, settle = 400 } = {}) => {
    const t0 = performance.now();
    if (!S.base) {
      S.base = snap();
      S.muts = [];
      return { first: true, url: S.base.url, focus: S.base.focusLabel };
    }
    const before = S.pre || S.base;
    const late = S.pre ? learn(S.base, S.pre) : [];
    const start = S.inputAt || t0;
    const pointer = S.pointer;
    S.pointer = null;
    const moved = (a, b) => {
      if (a.focus === b.focus) return false;
      const f = b.focusEl;
      return !(pointer && (!f || (pointer.nodeType === 1 && (f === pointer || f.contains(pointer) || pointer.contains(f)))));
    };
    let now = snap();
    let prev = now;
    let d = diff(before, now);
    let first = d.changed.length || now.url !== before.url || moved(before, now) ? t0 : null;
    let quietSince = performance.now();
    let loading = false;
    for (;;) {
      const t = performance.now();
      loading = [...now.items].some(([k, v]) => (v.moving && !before.items.has(k)) || v.state.split(',')[6] === 'true');
      if (t - t0 >= wait) break;
      if (first !== null && t - quietSince >= settle && !loading) break;
      await new Promise((r) => setTimeout(r, 120));
      prev = now;
      now = snap();
      d = diff(before, now);
      if (diff(prev, now).changed.length || now.url !== prev.url || moved(prev, now)) quietSince = performance.now();
      if (first === null && (d.changed.length || now.url !== before.url || moved(before, now))) first = performance.now();
    }
    const related = (m) => d.keys.some((k) => k === m.path || k.startsWith(`${m.path}>`) || m.path.startsWith(`${k}>`));
    const answer = S.inputAt ? S.muts.find((m) => m.t >= S.inputAt && related(m)) : null;
    if (answer && first !== null) first = Math.min(first, answer.t);
    const exact = Boolean(answer) || first === null || first > t0;
    S.base = now;
    S.pre = null;
    S.inputAt = 0;
    S.muts = [];
    const res = { changed: d.changed.length > 0 || now.url !== before.url || moved(before, now) };
    if (res.changed) res.ms = exact ? Math.round(first - start) : `<=${Math.round(first - start)} (change() ran late; batch it with the action)`;
    if (now.focus !== before.focus) res.focus = now.focusLabel;
    if (now.url !== before.url) {
      res.url = now.url;
      res.look = 'whole';
      S.noise.clear();
      S.prefix.clear();
      S.seen.clear();
    } else if (d.changed.length) {
      const vh = innerHeight;
      const view = d.changed.map((v) => (v.fixed ? v.rect : [v.rect[0] - scrollX, v.rect[1] - scrollY, v.rect[2] - scrollX, v.rect[3] - scrollY]));
      const above = view.filter((r) => r[3] <= 0).length;
      const below = view.filter((r) => r[1] >= vh).length;
      const shown = cluster(view.filter((r) => r[3] > 0 && r[1] < vh)
        .map((r) => [Math.max(0, r[0]), Math.max(0, r[1]), Math.min(innerWidth, r[2]), Math.min(vh, r[3])]))
        .sort((p, q) => (q[2] - q[0]) * (q[3] - q[1]) - (p[2] - p[0]) * (p[3] - p[1]));
      const area = shown.reduce((s, r) => s + (r[2] - r[0]) * (r[3] - r[1]), 0);
      if (area > innerWidth * vh * 0.5) res.look = 'whole';
      else if (shown.length) res.regions = shown.slice(0, 3).map((r) => r.map(Math.round));
      if (shown.length > 3) res.moreRegions = shown.length - 3;
      if (above || below) res.offscreen = { above, below };
      if (d.added.length) res.appeared = cap(d.added.map((t) => t.slice(0, 40)), 8);
      if (d.removed.length) res.disappeared = cap(d.removed.map((t) => t.slice(0, 40)), 8);
    }
    if (d.onlyMoved) res.onlyMoved = true;
    else if (d.shifted.length) res.shifted = d.shifted.length;
    if (loading) res.stillLoading = true;
    if (d.ignored) res.ignored = d.ignored;
    if (late.length) res.lateFromLastStep = cap(late, 4);
    if (d.ignored > now.items.size * 0.3) res.unreliable = 'most of this screen changes by itself; confirm by eye';
    if (now.truncated) res.truncated = now.truncated;
    return res;
  };

  const mo = new MutationObserver((list) => {
    const t = performance.now();
    const memo = new Map();
    for (const m of list) {
      if (S.muts.length > 3000) break;
      const n = m.target;
      const el = n.nodeType === 1 ? n : n.nodeType === 11 ? n.host : n.parentElement;
      if (!el) continue;
      S.muts.push({ t, path: pathOf(el, memo), kind: m.type === 'attributes' && /^(style|class)$/.test(m.attributeName) ? 'look' : 'all' });
    }
  });
  const observed = new WeakSet();
  const observe = (root) => {
    if (observed.has(root)) return;
    observed.add(root);
    mo.observe(root, { subtree: true, childList: true, characterData: true, attributes: true });
  };
  observe(document.body);
  const onInput = (e) => {
    if (!S.base || S.pre) return;
    S.pre = snap();
    S.inputAt = performance.now();
    S.pointer = /^(pointer|mouse|click|touch|wheel)/.test(e.type) ? e.composedPath()[0] : null;
  };
  const EVENTS = ['pointerdown', 'mousedown', 'keydown', 'click', 'input', 'change', 'wheel', 'touchstart'];
  for (const e of EVENTS) addEventListener(e, onInput, true);
  const stop = () => { mo.disconnect(); for (const e of EVENTS) removeEventListener(e, onInput, true); };

  const seen = new Set();
  const screen = async (opts) => {
    const c = await change(opts);
    const fresh = !seen.has(screenKey());
    const out = { change: c, audit: audit(lastAudit.has(screenKey()) ? 'diff' : undefined) };
    if (fresh) {
      out.focus = focusWalk();
      if (!out.focus.notMeasured) seen.add(screenKey());
    }
    return out;
  };
  window.__uiux = { audit, change, focusWalk, screen, _stop: stop };
  try { sessionStorage.setItem('__uiux', `(${main})()`); } catch {}
  return 'uiux ready';
})();
