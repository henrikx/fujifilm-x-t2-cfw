// Shows the screen that the guide is at, and sends the answers. All text goes in with textContent; only our own drawings are markup.
'use strict';
const $ = id => document.getElementById(id), MENUS = ['menu', 'trouble', 'which'];
let S = null, busy = false, lock = 0, lost = 0;
const el = (tag, c, text) => { const e = document.createElement(tag); if (c) e.className = c; if (text !== undefined) e.textContent = text; return e; };
const picture = (box, pic) => { box.innerHTML = X.draw(pic, S.words); return box; };
const send = (what, body) => fetch(what, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
// No line ends inside X-T2 or 32 GB
const whole = t => t.replace(/X-T/g, 'X\u2011T').replace(/(\d) (?=[GM]B)/g, '$1\u00a0');
const off = on => { busy = on; for (const b of document.querySelectorAll('main button')) b.disabled = on || !!b.dataset.word; const f = document.querySelector('.word'); if (f && !on) f.oninput(); };
async function act(what, body) { if (busy || Date.now() < lock) return; off(true); try { if (!(await send(what, body)).ok) off(false); } catch (e) { off(false); } }

function options(all, box, choose) {
  const need = S.screen.word, field = Object.keys(need).length ? el('input', 'word') : null, press = i => () => act('answer', { n: S.n, a: i, word: field ? field.value : null }), last = ['back', 'none'];
  if (field) {                                    // a word has to be typed before the button that it belongs to counts; the guide looks too
    const a = Object.keys(need)[0], label = el('label', '', S.words.type.replace('{word}', need[a])), n = el('div', 'nav'); field.type = 'text'; field.autocomplete = 'off'; field.spellcheck = false; label.append(field); box.append(label);
    all.forEach((o, i) => { const b = el('button', o.a === a ? 'main danger' : 'slim', o.t); b.type = 'button'; b.onclick = press(i); if (o.a === a) { b.disabled = true; b.dataset.word = '1'; field.oninput = () => { b.disabled = field.value.trim().toUpperCase() !== need[a]; }; } n.append(b); }); box.append(n); return;
  }
  if (!choose) { const n = el('div', 'nav'); all.forEach((o, i) => { const b = el('button', i ? 'slim' : 'main', o.t); b.type = 'button'; b.onclick = press(i); if (o.a === 'back') n.prepend(b); else n.append(b); }); return box.append(n); }
  const grid = el('div', 'options'), nav = el('div', 'nav');
  all.forEach((o, i) => { const small = last.includes(o.a) && S.screen.key !== 'trouble' && !(o.a === 'none' && o.pic), b = el('button', small ? 'slim' : 'option' + (S.screen.key === 'menu' && !i ? ' first' : '')); b.type = 'button'; if (o.pic && !small) b.append(picture(el('div'), o.pic)); b.append(el('span', '', o.t)); b.onclick = press(i); (small ? nav : grid).append(b); });
  box.append(grid); if (nav.children.length) box.append(nav);
}

function show() {
  const c = S.screen, w = S.words, box = el('section', 'screen'); document.documentElement.lang = S.language ? 'en' : 'no'; document.title = w.title;
  $('foot').replaceChildren(...S.foot.map(t => el('p', '', whole(t)))); $('language').textContent = w.language; $('language').hidden = S.end;
  const inside = c && c.step >= 0;
  $('steps').replaceChildren(...(inside ? S.steps : []).map((t, k) => { const li = el('li', k < c.step ? 'done' : k === c.step ? 'now' : ''); li.append(el('i', '', k < c.step ? '✓' : ''), t); return li; }));
  for (const to of ['menu', 'trouble', 'dark']) { $(to).textContent = w[to]; $(to).hidden = S.end || S.busy || (to === 'dark' ? !S.dark : S.hold || !inside || to === 'trouble' && S.dark); $(to).onclick = () => act('go', { to }); }
  if (S.end && !(c && c.key === 'error')) { box.append(el('h1', '', w.end)); return $('main').replaceChildren(box); }
  if (!c) { const p = el('div', 'wait'); p.append(el('i'), el('span', '', w.work)); box.append(p); return $('main').replaceChildren(box); }
  if (c.pic === 'stop') box.classList.add('stopped');
  if (c.pic) box.append(picture(el('div', c.options.length > 3 && c.key !== 'card.which' ? 'pic little' : 'pic'), c.pic));
  box.append(el('h1', '', whole(c.head)));
  if (c.lines.length) { const ul = el('ul', 'lines'); for (const l of c.lines) ul.append(el('li', l.warn ? 'warn' : '', whole(l.t))); box.append(ul); }
  if (c.link && /^https:\/\//.test(c.link.to)) { const a = el('a', 'others', c.link.t + ' ↗'); a.href = c.link.to; a.target = '_blank'; a.rel = 'noopener noreferrer'; box.append(a); }
  if (S.open) options(c.options, box, MENUS.includes(c.key) || !c.options.some(o => o.a === 'next') && (c.options.some(o => o.pic) || c.options.length > 3) || c.key === 'card.which');
  else if (S.progress !== null) { const bar = el('div', 'bar'), b = el('b'); b.style.width = S.progress + '%'; bar.append(b); box.append(bar, el('div', 'wait', S.progress + ' %')); }
  else if (!S.end) { const p = el('div', 'wait'); p.append(el('i'), el('span', '', S.busy || c.options.length ? w.work : w.wait)); box.append(p); }
  if (c.more) { const d = el('details'); d.append(el('summary', '', w.more), el('div', '', c.more)); box.append(d); }
  $('main').replaceChildren(box);
}
$('language').onclick = () => send('language');
function gone() { const d = el('div'); d.append(el('h2', '', S.words.lost), el('p', '', S.words[S.hold ? 'lost.hold' : 'lost.text'])); $('over').replaceChildren(d); $('over').hidden = false; }

async function follow() {
  for (; ;) {
    try {
      const r = await fetch('state?v=' + (S && !lost ? S.v : -1), { cache: 'no-store' }); if (!r.ok) throw 0;
      const next = await r.json(), same = S && next.screen && S.screen && next.screen.key === S.screen.key && next.n === S.n; if (lost) { lost = 0; $('over').hidden = true; }
      if (S && next.v === S.v) continue;
      const open = same && document.querySelector('details[open]'); S = next; busy = false; if (!same) lock = Date.now() + 450; show();
      if (open && document.querySelector('details')) document.querySelector('details').open = true; if (!same) window.scrollTo(0, 0);
      if (S.end) return;
    } catch (e) { if (S && ++lost === 3) gone(); await new Promise(f => setTimeout(f, 700)); }
  }
}
X.lamps(); follow();
