#!/usr/bin/env python3
"""From the facts of a mod (mods/NAME/CAMERA.json) what the layer for our build needs: docs/mods.md.

  mods/hooks.py FACTS FOLDER       writes facts.h and hooks.S there; all/build.sh runs it in the container
changes()                         {address: (stock word, new word)}, for all/files.py

Two kinds of hook, no more than were needed so far:
  call   a "bl" of the firmware to the function `to` calls on_NAME instead, which calls the original itself: its address is there under the hook's name
  entry  the first words of a function become a jump to entry_NAME: on_NAME gets its arguments; if it returns 0 the original goes on, else it has done the work.
         The words are run elsewhere, so none of them may depend on its place: movable()
And "words" of the firmware's tables: `new` is a number, or a name of the linked mod.
"instead": changes of the mod `of` that are not made when this one is there too, because it stands in for them.
"""
import json, os, sys

def number(x):
    return x if isinstance(x, int) else int(x, 16)

def load(path):
    with open(path) as f:
        return json.load(f)

def header(facts):
    out = ['/* made by mods/hooks.py */']
    for name, d in facts['values'].items():
        out.append(f'#define {name} {number(d["is"]):#x}')
    for name, d in facts['functions'].items():
        out.append(f'#define {name} {number(d["at"]):#x}')
    for name, d in facts['hooks'].items():
        if d['kind'] == 'call':
            out.append(f'#define {name.upper()} {number(d["to"]):#x}')
    return '\n'.join(out) + '\n'

def movable(w):
    """Does this ARM word do the same anywhere? No for all that jumps or has pc as an operand, and for the rare ones that are not looked into here (media, status, system)."""
    kind, rn, rd, rs, rm = w >> 25 & 7, w >> 16 & 15, w >> 12 & 15, w >> 8 & 15, w & 15
    by_register, status = w >> 4 & 1, w >> 23 & 3 == 2 and not w >> 20 & 1       # status: where a comparison would not set the flags; bx, msr, nop, movw and others are there
    if w >> 28 == 15:
        return False
    if kind == 0 and w >> 4 & 9 == 9:                                           # multiply; ldrh, ldrd and the like, with a number in two parts if bit 22 is set
        return 15 not in ((rn, rd) if w >> 5 & 3 and w >> 22 & 1 else (rn, rd, rm) if w >> 5 & 3 else (rn, rd, rs, rm))
    if kind == 0:
        return not status and 15 not in (rn, rd, rm, *[rs] * by_register)
    if kind == 1:
        return rd != 15 and (not w >> 21 & 1 if status else rn != 15)           # movw, movt: a part of the number is where rn would be
    if kind in (2, 3):
        return 15 not in (rn, rd) and not (kind == 3 and (by_register or rm == 15))
    if kind == 4:
        return rn != 15 and not w >> 15 & 1
    if kind == 6:
        return rn != 15 and not (w >> 21 & 15 == 2 and rd == 15)                # the second: two registers to or from a coprocessor
    return kind == 7 and not w >> 24 & 1 and not (by_register and rd == 15)     # kind 5: b, bl

def hooks(facts):
    out = ['/* made by mods/hooks.py */', '    .syntax unified', '    .arm', '    .section .text.hooks, "ax"']
    for name, d in facts['hooks'].items():
        if d['kind'] == 'entry':
            for w in d['stock']:
                if not movable(number(w)):
                    raise ValueError(f'{name}: {w} may depend on its place and can not be run elsewhere')
            out += [f'    .global entry_{name}', f'entry_{name}:', '    push    {r0, r1, r2, r3, ip, lr}', f'    bl      on_{name}', '    cmp     r0, #0', '    pop     {r0, r1, r2, r3, ip, lr}',
                    '    bxne    lr', *(f'    .word   {w}' for w in d['stock']), f'    ldr     pc, ={d["goes_on"]}', '    .ltorg']
    return '\n'.join(out) + '\n'

def changes(facts, symbols, jump):
    """symbols: of the linked mod. jump(at, to, kind): the word of all/files.py for a jump or call."""
    out = {}
    for name, d in facts['hooks'].items():
        at, stock = number(d['at']), [number(w) for w in d['stock']]
        if d['kind'] == 'call':
            if stock != [jump(at, number(d['to']), 0xeb)]:
                raise ValueError(f'{name}: the stock word is not a call of {d["to"]}')
            new = [jump(at, symbols['on_' + name], 0xeb)]
        elif d['kind'] == 'entry':
            if number(d['goes_on']) != at + 8 or len(stock) != 2:
                raise ValueError(f'{name}: two words are changed')
            new = [0xe51ff004, symbols['entry_' + name]]            # ldr pc, [pc, #-4]
        else:
            raise ValueError(f'{name}: no such hook')
        out |= {at + 4 * k: pair for k, pair in enumerate(zip(stock, new))}
    for d in facts.get('words', []):
        if number(d['at']) in out:
            raise ValueError(f'two changes at {d["at"]}')
        out[number(d['at'])] = number(d['stock']), symbols[d['new']] if d['new'] in symbols else number(d['new'])
    return out

def instead(all_facts):
    """all_facts: {mod: its facts}. {(mod, address)} of the changes that another one stands in for; each must be one that the mod makes."""
    out = set()
    for name, facts in all_facts.items():
        d = facts.get('instead')
        if d:
            other = all_facts.get(d['of'])
            if other is None:
                raise ValueError(f'{name} needs {d["of"]}')
            made = {number(h['at']) + 4 * k for h in other['hooks'].values() for k in range(len(h['stock']))} | {number(w['at']) for w in other.get('words', [])}
            if missing := {number(at) for at in d['at']} - made:
                raise ValueError(f'{name}: {d["of"]} does not change ' + ', '.join(f'{at:#x}' for at in sorted(missing)))
            out |= {(d['of'], number(at)) for at in d['at']}
    return out

if __name__ == '__main__':
    f = load(sys.argv[1])
    for name, text in ('facts.h', header(f)), ('hooks.S', hooks(f)):
        with open(os.path.join(sys.argv[2], name), 'w') as o:
            o.write(text)
