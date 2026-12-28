// The pretend camera: the same drawing as in the helper, with parts to click.
'use strict';
const $ = id => document.getElementById(id), W = { rear: 'REAR DIAL', above: 'from above', lamp: 'THE LIGHT' };
let S = null, view = '', last = '';
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x) e.textContent = x; return e; };
async function act(what, a) { view = ''; await fetch('do', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ do: what, a }) }); look(); }
const press = part => { if (part === 'menu') { if (S.ready) view = view === '' ? S.menu : view === 'afmode' ? S.list : ''; draw(); } else if (part !== 'disp') act(part); };
function big(pic, text, part, off = false, held = false) { const b = el('button', 'option' + (held ? ' held' : '')), p = el('div'); p.innerHTML = X.draw(pic, W); b.append(p, el('span', '', text)); b.disabled = off; b.dataset.do = part; b.onclick = () => press(part); return b; }
function draw() {
  const now = JSON.stringify([S, view]); if (now === last) return; last = now;
  const mark = {}; for (const h of S.held) mark[h] = ['', h === 'fn1' ? 'holding Fn1' : 'holding the DIAL'];
  $('cam').innerHTML = `<svg viewBox="20 0 690 400">${X.camera({ screen: S.ready ? view || 'photo' : 'dark', on: S.on, lamp: S.light || 'none', mark }, W)}</svg>`;
  for (const g of $('cam').querySelectorAll('[data-part]')) g.addEventListener('click', () => press(g.dataset.part));
  $('note').textContent = S.note || (S.on ? S.ready ? 'The camera is on.' : 'Dark …' : 'The camera is off.');
  $('does').replaceChildren(big('exit', S.on ? 'Switch OFF' : 'Switch ON', 'switch'), big('i-dial', 'Hold rear dial', 'dial', S.on, S.held.includes('dial')), big('screen:dark', 'Hold Fn1', 'fn1', S.on, S.held.includes('fn1')), big('battery', 'Battery out and in', 'battery'),
    big('shoot', 'Take a picture', 'shutter', !S.ready), big('screen:afmode', 'MENU', 'menu', !S.ready), big('i-format', 'Format the card', 'format', !S.ready));
  $('cards').replaceChildren(el('b', '', 'Card:'), ...[['computer', 'in the computer'], ['camera', 'in the camera'], ['table', 'on the table']].map(([to, t]) => { const b = el('button', 'place' + (S.place === to ? ' here' : ''), t); b.dataset.card = to; b.onclick = () => act('card', to); return b; }), (() => { const b = el('button', 'place', 'take the other card'); b.dataset.do = 'change'; b.onclick = () => act('change'); return b; })());
}
async function look() { try { S = await (await fetch('state')).json(); if (S.guide && $('guide').src !== S.guide) $('guide').src = S.guide; draw(); } catch (e) { $('note').textContent = 'The pretend camera has ended.'; } }
X.lamps(); setInterval(look, 400); look();
