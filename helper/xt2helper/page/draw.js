// The drawings. The places of the parts are from Fujifilm's manual of the X-T2 ("Parts of the Camera", "Inserting memory cards"); drawn here, nothing is copied.
// X.draw(name, words) gives an SVG as text. words: the page's words and `label`, what stands on the card; they go through esc().
'use strict';
const X = {};
X.esc = s => String(s === undefined ? '' : s).replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');
{
const esc = X.esc;
const svg = (w, h, inside, extra = '') => `<svg viewBox="0 0 ${w} ${h}" aria-hidden="true" ${extra}>${inside}</svg>`;
const rect = (x, y, w, h, r, c = 'body', more = '') => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" class="${c}" ${more}/>`;
const circle = (x, y, r, c = 'part', more = '') => `<circle cx="${x}" cy="${y}" r="${r}" class="${c}" ${more}/>`;
const text = (x, y, t, c = 'txt', size = 16, more = '') => `<text x="${x}" y="${y}" class="${c}" font-size="${size}" ${more}>${esc(t)}</text>`;
const mid = 'text-anchor="middle"';
const path = (d, c = 'line', more = '') => `<path d="${d}" class="${c}" ${more}/>`;
const at = (x, y, inside, s = 1, c = '') => `<g transform="translate(${x} ${y}) scale(${s})"><g class="${c}">${inside}</g></g>`;
const arrow = (x1, y, x2, c = 'go') => { const d = x2 > x1 ? 1 : -1; return path(`M${x1} ${y - 9}H${x2 - 22 * d}V${y - 22}L${x2} ${y}L${x2 - 22 * d} ${y + 22}V${y + 9}H${x1}Z`, c); };
const arrowV = (x, y1, y2, c = 'go') => { const d = y2 > y1 ? 1 : -1; return path(`M${x - 9} ${y1}V${y2 - 22 * d}H${x - 22}L${x} ${y2}L${x + 22} ${y2 - 22 * d}H${x + 9}V${y1}Z`, c); };
const cross = (x, y, r) => path(`M${x - r} ${y - r}L${x + r} ${y + r}M${x + r} ${y - r}L${x - r} ${y + r}`, 'cross');
const ban = (x, y, r) => circle(x, y, r, 'ban') + path(`M${x - r * .7} ${y - r * .7}L${x + r * .7} ${y + r * .7}`, 'ban');
const check = (x, y, s = 1) => at(x, y, circle(0, 0, 30, 'good') + path('M-14 1L-4 11L15 -10', 'tickline'), s);
const what = (x, y, s = 1) => at(x, y, circle(0, 0, 30, 'ask') + text(0, 13, '?', 'white', 38, mid), s);
const triangle = (x, y, s = 1) => at(x, y, path('M0 -62L70 56H-70Z', 'danger') + path('M0 -22V18', 'bang') + circle(0, 37, 5.5, 'bangdot'), s);
// an SD card, 100 x 126, its label side to us; the label is what the card is now
const sd = (label = '', c = '') => path('M8 0H74L100 26V118A8 8 0 0 1 92 126H8A8 8 0 0 1 0 118V8A8 8 0 0 1 8 0Z', 'sd ' + c) + rect(0, 34, 5, 20, 2, 'lock') + rect(10, 48, 80, 46, 5, 'sdl') + text(50, 77, label || 'SD', 'sdt', label.length > 8 ? 12.5 : label.length > 6 ? 15 : 20, mid);
const lamp = (x, y, r, name) => `<g class="lamp" data-lamp="${esc(name)}">${circle(x, y, r * 2.1, 'glow')}${circle(x, y, r, 'bulb')}</g>`;
const battery = (level = 1) => rect(0, 0, 66, 104, 8, 'bat') + rect(12, -7, 42, 9, 3, 'bat') + rect(9, 12 + 82 * (1 - level), 48, 82 * level, 4, level > .5 ? 'full' : 'low') + path('M37 28L22 56H34L29 78L46 48H34Z', 'bolt');
const laptop = (screen = '') => rect(24, 0, 212, 138, 10, 'body') + rect(34, 10, 192, 116, 4, 'scr') + screen + path('M0 146H260L246 164H14Z', 'body') + rect(100, 146, 60, 6, 3, 'part');
// a small camera from behind, 200 x 130
const small = (o = {}) => rect(0, 24, 200, 106, 12, 'body') + path('M62 26V10Q62 2 70 2H112Q120 2 120 10V26Z', 'body') + rect(72, 8, 38, 20, 6, 'dark') + rect(140, 15, 26, 10, 3, 'part') + rect(14, 36, 124, 82, 5, 'scr') + (o.screen || '') + circle(170, 84, 15, 'part') + circle(170, 84, 6, 'body') + circle(156, 110, 4.5, 'part') + circle(156, 52, 5, 'part') + (o.lamp ? lamp(184, 38, 5, o.lamp) : circle(184, 38, 3.5, 'dark'));
const landscape = (x, y, w, h) => `<svg x="${x}" y="${y}" width="${w}" height="${h}" viewBox="0 0 300 180" preserveAspectRatio="none">${rect(0, 0, 300, 180, 0, 'sky') + circle(230, 48, 20, 'sun') + path('M0 180V120L70 60L130 118L180 78L300 160V180Z', 'hill') + path('M0 180V150Q90 120 170 152T300 146V180Z', 'hill2')}</svg>`;

// The screen on the back, by name, 300 x 180
const list = (title, items, marked, extra = '') => rect(0, 0, 300, 180, 0, 'menu') + rect(0, 0, 300, 26, 0, 'menuh') + text(34, 18.5, title, 'mt', 14) + [0, 1, 2, 3, 4].map(k => rect(5, 33 + k * 28, 18, 21, 3, k === extra ? 'tabon' : 'tab')).join('') +
    items.map((t, k) => (k === marked ? rect(28, 30 + k * 25, 268, 24, 3, 'mark') : '') + text(38, 47 + k * 25, t.split('\t')[0], k === marked ? 'mk' : 'mt', 15) + (t.includes('\t') ? text(288, 47 + k * 25, t.split('\t')[1], 'mk', 15, 'text-anchor="end"') : '')).join('');
const wrench = (x, y) => at(x, y, path('M4 14L14 4M12 2A5 5 0 1 0 18 8L15 8L12 5Z', 'mw'), .85);
const AF = ['FOCUS AREA', 'AF MODE', 'AF-C CUSTOM SETTINGS', 'STORE AF MODE BY ORIENT.', 'AF POINT DISPLAY'], MODES = ['SINGLE POINT', 'ZONE', 'WIDE/TRACKING'];
const user = marked => list('USER SETTING', ['FORMAT', 'DATE/TIME', 'TIME DIFFERENCE', '言語/LANG.'], marked, 4) + wrench(5, 148);
const SCREENS = {
  photo: () => landscape(0, 0, 300, 180) + path('M120 70V60H132M168 60H180V70M180 110V120H168M132 120H120V110', 'frame'),
  dark: () => rect(0, 0, 300, 180, 0, 'black'),
  afmode: () => list('AF/MF SETTING', AF, 1, 1),
  ultra: () => list('AF MODE', MODES.concat('ULTRATRACK', 'ALL'), 3, 1),
  test: () => list('AF MODE', MODES.concat('ULTRATRACK TEST', 'ALL'), 3, 1),
  'no-ultra': () => list('AF MODE', MODES.concat('ALL'), 0, 1),
  format: () => user(0),
  language: () => user(3),
  read: () => list('AF/MF SETTING', AF.map((t, k) => k === 1 ? '? : ? ? ? ?' : t), 1, 1),
  rescue: () => list('AF/MF SETTING', AF.map((t, k) => k === 1 ? 'RESCUE' : t), 1, 1),
};
X.screen = name => name.startsWith('af=') ? list('AF/MF SETTING', AF.map((t, k) => k === 1 ? name.slice(3) : t), 1, 1) : (SCREENS[name] || SCREENS.dark)();
const lcd = name => rect(0, 0, 332, 212, 16, 'body') + `<svg x="16" y="16" width="300" height="180" viewBox="0 0 300 180">${X.screen(name)}</svg>`;

// The camera from above and from behind, 720 x 400. o: screen, on, mark (parts with a ring and a label)
X.camera = (o, w) => {
  const mark = o.mark || {}, hit = (name, inside) => `<g data-part="${name}" class="${mark[name] !== undefined ? 'hot' : ''}">${inside}</g>`;
  const ring = (name, x, y, r) => mark[name] === undefined ? '' : `<g class="ring">${circle(x, y, r, 'ringc')}</g>`;
  const tag = (name, d, y) => mark[name] === undefined ? '' : path(d, 'lead') + (mark[name][0] ? circle(536, y, 14, 'num') + text(536, y + 6, mark[name][0], 'white', 17, mid) : '') + text(mark[name][0] ? 558 : 524, y + 6, mark[name][1], 'tag', 18);
  const above = path('M150 40V16Q150 8 158 8H312Q320 8 320 16V40Z', 'lens') + path('M382 44Q384 14 412 14H452Q492 14 496 44Z', 'body') + rect(40, 36, 460, 82, 14, 'body') + rect(180, 34, 112, 92, 12, 'body2') + rect(210, 58, 52, 34, 3, 'part') +
    circle(100, 78, 30, 'knurl') + circle(100, 78, 21, 'part') + circle(340, 82, 28, 'knurl') + circle(340, 82, 19, 'part') + circle(464, 90, 24, 'knurl') + circle(464, 90, 16, 'part') +
    hit('switch', `<g class="${o.on === 'turn' ? 'turn' : ''}" transform="rotate(${o.on && o.on !== 'turn' ? 26 : -26} 412 44)">${circle(412, 44, 22, 'sw')}${rect(404, 13, 16, 14, 4, 'swl')}</g>` + text(383, 68, 'ON', 'tiny' + (o.on ? ' hi' : ''), 11, mid) + text(436, 73, 'OFF', 'tiny' + (o.on ? '' : ' hi'), 11, mid)) +
    hit('shutter', circle(412, 44, 12, 'part')) + hit('fn1', circle(405, 94, 9, 'part') + circle(405, 94, 14, 'none')) + text(46, 134, w.above, 'tiny', 13);
  const back = path('M190 178V152Q190 138 204 138H270Q284 138 284 152V178Z', 'body2') + rect(40, 166, 460, 226, 16, 'body') + rect(196, 146, 82, 48, 14, 'dark') + rect(212, 156, 50, 28, 8, 'black') + path('M470 168Q500 200 482 260Q478 330 500 380', 'line thin') +
    circle(62, 186, 8, 'part') + circle(92, 186, 8, 'part') + rect(56, 204, 294, 178, 8, 'dark') + `<svg x="60" y="208" width="286" height="170" viewBox="0 0 300 180" preserveAspectRatio="none">${X.screen(o.screen || 'dark')}</svg>` +
    circle(322, 186, 8, 'part') + hit('dial', rect(342, 174, 58, 20, 5, 'knurl') + [0, 1, 2, 3, 4, 5, 6].map(k => path(`M${348 + k * 7.6} 177V191`, 'rib')).join('')) + circle(418, 186, 8, 'part') + circle(384, 216, 8, 'part') + circle(384, 246, 11, 'part') + circle(384, 246, 5, 'body') +
    hit('menu', circle(412, 300, 33, 'part') + path('M389 277L435 323M435 277L389 323', 'bodyl') + circle(412, 300, 14, 'body') + text(412, 304, 'MENU', 'tiny', 8.5, mid)) + hit('disp', circle(386, 352, 9, 'part')) + (o.lamp ? lamp(452, 188, 6.5, o.lamp) : circle(452, 188, 5, 'dark'));
  return above + back + ring('switch', 412, 44, 29) + ring('fn1', 405, 94, 15) + ring('dial', 371, 184, 33) + ring('disp', 386, 352, 16) + ring('shutter', 412, 44, 18) + ring('lamp', 452, 188, 17) +
    (mark.dial ? `<g class="nudge">${path('M371 222L359 204H383Z', 'go')}</g>` : '') + tag('switch', 'M440 36H512', 36) + tag('shutter', 'M430 40H512', 40) + tag('fn1', 'M405 110V128H512', 122) + tag('dial', 'M371 152V160H512', 160) + tag('lamp', 'M470 188H512', 200) + tag('disp', 'M402 352H512', 352);
};
const camera = (o, w) => svg(720, 400, X.camera(o, w)).replace('0 0 720', Object.keys(o.mark || {}).length ? '20 0 690' : '20 0 500');
const three = w => ({ dial: ['1', w.rear], fn1: ['2', 'Fn1'], switch: ['3', 'ON'] });

// The side with the two slots, as seen from behind to the right. Slot 1 is the one next to the screen
const slots = (w, way, label) => rect(20, 40, 250, 330, 16, 'body') + circle(180, 210, 48, 'part') + path('M147 177L213 243M213 177L147 243', 'bodyl') + circle(180, 210, 20, 'body') + circle(140, 285, 12, 'part') + circle(140, 122, 14, 'part') + rect(20, 60, 80, 290, 0, 'dark') + path('M270 48L470 66V346L270 362Z', 'side') + path('M290 74L440 86V326L290 338Z', 'dark') +
  rect(308, 136, 26, 176, 5, 'slot1') + rect(362, 104, 26, 168, 5, 'slot') + text(321, 334, '1', 'tag white', 22, mid) + text(375, 298, '2', 'tag white', 22, mid) + `<clipPath id="in"><rect x="321" y="0" width="500" height="400"/></clipPath><g clip-path="url(#in)">${`<g class="${way}">${at(400, 156, sd(label), 1.15)}</g>`}</g>` +
  (way === 'card-in' ? path('M500 40H321V126', 'lead') + text(512, 48, w.slot + ' 1', 'tag', 24) : '') + (way === 'card-in' ? text(375, 92, w.empty, 'white', 13, mid) : '');
// The card between two places: what is lit is where it is to be
const route = (from, to, label) => at(22, 128, from, 1) + at(436, 118, to, 1, 'goal') + `<g class="travel">${at(270, 40, sd(label), .8)}</g>` + path('M228 208H410', 'dash') + arrow(330, 208, 414);
const words = (x, w) => text(x, 340, w, 'tag', 20, mid);
const hand = path('M0 60Q-6 20 14 12V-46Q14 -58 24 -58T34 -46V-64Q34 -76 45 -76T56 -64V-60Q56 -70 66 -70T76 -58V-50Q77 -58 86 -58T96 -46V20Q96 72 58 80H40Q14 80 0 60Z', 'skin');
const bigLamp = name => name === 'dark' || name === 'none' ? rect(0, 0, 240, 132, 14, 'body') + `<svg x="14" y="14" width="160" height="104" viewBox="0 0 300 180" preserveAspectRatio="none">${X.screen(name === 'dark' ? 'dark' : 'photo')}</svg>` + circle(206, 36, 10, 'bulb0')
  : name === 'other' ? what(120, 66, 1.3) : rect(0, 0, 240, 132, 14, 'black') + lamp(120, 52, 24, name) + pattern(name);
// Four seconds of the lamp as a strip
const pattern = name => { let out = ''; for (let k = 0; k < 48; k++) { const c = X.light(name, k / 12 + .01); out += `<rect x="${24 + k * 4}" y="112" width="4.2" height="7" class="s${c || '0'}"/>`; } return out; };
X.light = (name, t) => {
  if (/^blink\d$/.test(name)) { t %= 4; return t % .5 < .25 && t < .5 * +name[5] ? 'g' : ''; }
  switch (name) {
    case 'orange': return 'o'; case 'green': return 'g'; case 'red': return 'r';
    case 'orange_blink': return t % 1 < .5 ? 'o' : ''; case 'green_slow': return t % 2 < 1 ? 'g' : ''; case 'green_gap': return t % 2 > .25 ? 'g' : '';
    case 'red_fast': return t % .5 < .25 ? 'r' : ''; case 'red_slow': return t % 2 < 1 ? 'r' : ''; case 'red_blink': return t % .5 < .25 ? 'r' : ''; case 'green_red': return t % 2 < 1 ? 'g' : 'r';
  }
  return '';
};
const clock = (x, y, r, t) => circle(x, y, r, 'face') + `<g class="hand" style="transform-origin:${x}px ${y}px">${path(`M${x} ${y}V${y - r * .72}`, 'handl')}</g>` + circle(x, y, 5, 'num') + (t ? text(x, y + r + 34, t, 'tag', 28, mid) : '');
const folder = path('M0 14Q0 6 8 6H40L50 18H112Q120 18 120 26V86Q120 94 112 94H8Q0 94 0 86Z', 'fold');
const page = path('M0 0H52L74 22V96H0Z', 'sdl') + path('M52 0V22H74', 'line thin');
const usb = path('M0 0V60M0 60L-10 44H10ZM0 34L-16 22V10M0 26L16 14V2', 'line') + circle(0, -4, 7, 'num0');
const icon = (inside, s = 1) => svg(240, 150, at(120, 75, inside, s));
const wide = inside => svg(720, 400, inside);

// The focus switch on the front, at C
const focus = (x, y, w) => at(x, y, circle(0, 0, 74, 'body') + circle(0, 0, 40, 'part') + `<g transform="rotate(0)">${rect(-9, -58, 18, 60, 8, 'num')}</g>` + text(-58, -62, 'S', 'tag', 26, mid) + text(0, -86, 'C', 'tag hi', 36, mid) + text(58, -62, 'M', 'tag', 26, mid) + text(0, 108, w, 'tag', 17, mid));
const PICS = {
  look: (a, w) => wide(focus(110, 200, w.front) + arrow(206, 200, 262) + at(280, 60, lcd(a), 1.28)),
  sd: a => icon(at(-50, -62, sd(a))),
  eject: () => icon(at(-86, -62, sd('')) + arrow(26, 0, 92)),
  'battery-out': (a, w) => wide(at(150, 20, small(), 1.7) + rect(424, 232, 62, 9, 3, 'dark') + `<g class="nudge">${at(422, 262, battery())}</g>` + arrowV(560, 250, 350)),
  hero: (a, w) => wide(at(60, 120, small({ screen: `<svg x="16" y="38" width="120" height="78" viewBox="0 0 300 180" preserveAspectRatio="none">${X.screen('ultra')}</svg>` }), 1.6) + `<g class="travel2">${at(520, 160, sd('ULTRA'), 1.1)}</g>` + arrow(480, 228, 400)),
  nevers: (a, w) => wide([['PIXEL MAPPING', rect(-55, -40, 110, 80, 6, 'body') + [0, 1, 2, 3, 4, 5, 6, 7].map(k => rect(-45 + k % 4 * 23, -28 + (k >> 2) * 30, 18, 24, 2, k === 2 ? 'mark' : 'part')).join('')], [w.update, rect(-55, -40, 110, 80, 6, 'body') + text(0, 9, 'FWUP', 'tag', 26, mid)], ['USB', at(0, 0, usb, 1.3)]].map(([t, d], k) => at(130 + k * 230, 170, d) + ban(130 + k * 230, 178, 88) + text(130 + k * 230, 318, t, 'tag', 22, mid)).join('')),
  frozen: a => a === undefined ? '' : icon(at(-100, -65, small({ screen: `<svg x="16" y="38" width="120" height="78" viewBox="0 0 300 180" preserveAspectRatio="none">${X.screen('photo')}</svg>` })) + text(-24, 24, '❄', 'white', 50, mid)),
  warn: () => icon(triangle(0, 0, .95)),
  stop: () => icon(path('M-28 -66H28L66 -28V28L28 66H-28L-66 28V-28Z', 'danger') + rect(-34, -9, 68, 18, 4, 'white')),
  'file-bad': () => icon(at(-40, -56, page, 1.1) + cross(38, 30, 22)),
  download: () => icon(at(-130, -72, laptop(), .9) + `<g class="fall">${arrowV(-14, -58, 18)}</g>`),
  folder: () => icon(at(-66, -52, folder, 1.1)),
  what: () => icon(what(0, 0, 1.6)),
  yes: () => icon(check(0, 0, 1.6)),
  no: () => icon(circle(0, 0, 48, 'nope') + path('M-18 -18L18 18M18 -18L-18 18', 'tickline')),
  again: () => icon(path('M40 -10A44 44 0 1 0 38 26', 'loop') + path('M54 -34L46 4L18 -20Z', 'num')),
  exit: () => icon(rect(-50, -58, 70, 116, 6, 'body') + circle(6, 2, 5, 'part') + arrow(0, 0, 80)),
  on: (a, w) => camera({ screen: 'photo', on: 'turn', mark: { switch: ['', 'ON'] } }, w),
  keys: (a, w) => camera({ screen: 'dark', on: 'turn', mark: three(w) }, w),
  shoot: (a, w) => camera({ screen: 'photo', on: true, mark: { shutter: ['', w.shutter] } }, w),
  screen: a => svg(332, 212, lcd(a)),
  clock: () => icon(clock(0, 0, 62)),
  battery: (a, w) => wide(at(150, 20, small(), 1.7) + rect(424, 232, 62, 9, 3, 'dark') + `<clipPath id="under"><rect x="0" y="242" width="720" height="400"/></clipPath><g clip-path="url(#under)"><g class="bat-out">${at(422, 270, battery())}</g></g>` + arrowV(560, 250, 350) + arrowV(620, 350, 250)),
  full: (a, w) => wide(at(150, 110, battery(), 2) + text(216, 372, w.full, 'tag', 24, mid) + at(500, 170, usb, 1.8) + ban(500, 200, 100)),
  slot: (a, w) => wide(slots(w, 'card-in', w.label)),
  'card-out': (a, w) => wide(slots(w, 'card-away', w.label)),
  'to-pc': (a, w) => wide(route(small(), laptop(), w.label) + words(122, w.camera) + words(566, w.computer)),
  'card-cam': (a, w) => wide(route(laptop(), at(20, 20, small(), 1.1), a || w.label) + words(152, w.computer) + words(566, w.camera)),
  'from-pc': (a, w) => wide(at(30, 100, laptop(), 1.25) + `<g class="away">${at(420, 150, sd(w.label), 1)}</g>` + arrow(545, 214, 650) + words(192, w.computer)),
  'card-again': (a, w) => wide(at(30, 100, laptop(), 1.25) + `<g class="inout">${at(400, 150, sd(w.label), 1)}</g>` + arrow(545, 180, 650) + arrow(650, 250, 545) + words(192, w.computer)),
  'card-pc': (a, w) => wide(at(210, 60, laptop(at(100, 22, sd(''), .7)), 1.4)),
  writing: (a, w) => wide(at(40, 90, laptop(at(100, 22, page, .85)), 1.3) + at(520, 120, sd(w.label), 1.3) + [0, 1, 2].map(k => `<g class="flow f${k}">${circle(405 + k * 40, 200, 9, 'num')}</g>`).join('')),
  'i-dial': () => icon(rect(-62, -26, 124, 44, 10, 'knurl') + [0, 1, 2, 3, 4, 5, 6, 7, 8].map(k => path(`M${-48 + k * 12} -18V10`, 'rib')).join('') + arrowV(0, 66, 28)),
  'i-format': () => icon(at(-50, -62, sd('')) + path('M34 0A24 24 0 1 1 26 -16', 'loop')),
  'card-small': (a, w) => icon(at(-50, -62, sd(''), 1) + text(0, -24, '4–32 GB', 'tagd', 17, mid)),
  'card-full': (a, w) => icon(at(-50, -62, sd(w.full)) + cross(0, 4, 44)),
  lock: () => icon(at(-50, -62, sd('')) + rect(-56, -28, 13, 24, 3, 'danger') + `<g class="nudge">${arrowV(-88, 26, -34)}</g>`),
  'menu-pc': () => svg(480, 200, at(110, 18, laptop([0, 1, 2, 3].map(k => rect(48 + k % 2 * 86, 22 + (k >> 1) * 48, 78, 40, 6, k ? 'part' : 'num')).join('')))),
  lamp: (a, w) => a ? svg(240, 132, bigLamp(a)) : camera({ screen: 'photo', on: true, lamp: 'orange', mark: { lamp: ['', w.lamp] } }, w),
  'hands-off': (a, w) => wide(at(80, 90, small({ lamp: 'orange' }), 1.7) + at(520, 180, hand, 1.35) + ban(585, 190, 104)),
  fn1: (a, w) => camera({ screen: 'dark', on: 'turn', mark: { fn1: ['1', 'Fn1'], switch: ['2', 'ON'] } }, w),
  memory: (a, w) => wide(at(40, 120, sd('AUTO'), 1.35) + arrow(200, 205, 300) + at(330, 60, small({ lamp: 'orange' }), 1.7) + rect(368, 168, 180, 60, 8, 'num') + text(458, 206, w.memory, 'white', 26, mid)),
  backup: (a, w) => svg(480, 200, at(20, 30, small({ lamp: 'orange_blink' }), 1.1) + text(98, 122, w.memory, 'white', 18, mid) + arrow(258, 104, 340) + at(362, 36, sd(''))),
  'two-ready': () => svg(480, 200, at(80, 36, sd('RESCUE')) + arrow(210, 100, 280) + at(310, 36, sd('1'))),
  keep: () => svg(480, 200, at(90, 50, folder, 1.1) + at(280, 50, folder, 1.1) + check(245, 60, .8)),
  done: a => svg(480, 200, at(30, 30, small({ screen: `<svg x="16" y="38" width="120" height="78" viewBox="0 0 300 180" preserveAspectRatio="none">${X.screen(a || 'ultra')}</svg>` }), 1.2) + check(370, 105, 2)),
};
X.has = name => !!PICS[String(name).split(':')[0]];
X.draw = (name, words) => { const [base, arg] = String(name).split(':'); return PICS[base] ? PICS[base](arg === undefined && base === 'frozen' ? '' : arg, words || {}) : ''; };
X.lamps = () => { const t = performance.now() / 1000; for (const g of document.querySelectorAll('.lamp')) { const c = X.light(g.dataset.lamp, t); if (g.dataset.c !== c) g.dataset.c = c; } requestAnimationFrame(X.lamps); };
}
