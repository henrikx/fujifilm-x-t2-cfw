#!/usr/bin/env python3
"""X-T2 helper: makes the memory card that starts UltraTrack on a Fujifilm X-T2 with firmware 4.41. Start it with start-windows.bat, start-mac.command or start-linux.sh. Python 3.8 or newer, nothing else.
  helper.py              as a page in your browser, served by this computer to itself only
  helper.py --terminal   as text here
  helper.py --address    only prints the address of the page, and opens nothing"""
import sys
if sys.version_info < (3, 8): sys.exit('Python 3.8 or newer is needed. / Du trenger Python 3.8 eller nyere: https://www.python.org/downloads/')
import glob, os, pathlib, tempfile, threading, time, traceback, webbrowser
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
from xt2helper import alone, drives, guide, recipe, screens, terminal, web
MINE = os.path.join(HERE, 'mine')
lock = alone.Alone(MINE)                        # for as long as this process runs

def open_page(address):
    """Opens the page in the browser. All users of a machine can see what a program is started with, and the address has the key to the page: so the browser gets a file that only this user can read, which leads there. Returns the file, for close_page, or None if nothing was opened."""
    for folder in MINE, None:
        try: fd, path = tempfile.mkstemp('.html', 'open-', folder)
        except OSError: continue
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            good = alone.private(f.fileno())
            if good: f.write(f'<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer"><meta http-equiv="refresh" content="0;url={address}"><title>X-T2</title><a href="{address}">X-T2</a>')
        if good:
            try:
                if webbrowser.open(pathlib.Path(path).as_uri()): return path
            except (OSError, webbrowser.Error): pass
            close_page(path); return None
        close_page(path)
    return None

def close_page(path):
    try: path and os.remove(path)
    except OSError: pass

def already(address, show):
    """Another helper runs in this folder."""
    print('\nHjelperen kjører allerede, i et annet vindu.\nThe helper is already running, in another window.', flush=True)
    if address: print(f'\n  {address}\n', flush=True)
    if address and show:
        page = open_page(address)
        try: time.sleep(20 if page else 0)
        except KeyboardInterrupt: pass
        close_page(page)
    return 1

def in_terminal():
    other = lock.take()
    if other is not None: return already(other, False)
    ui = None
    def last():
        """The camera may be writing: that comes last, below any error."""
        if ui and ui.hold: print('\n  !! ' + screens.WORDS['lost.hold'][ui.language] + '\n', flush=True)
    try:
        typed = ''
        while typed not in ('1', '2'): typed = input('\n  1  Norsk\n  2  English\n\n> ').strip()
        ui = terminal.Terminal(int(typed) - 1); guide.Guide(ui, drives.system(), HERE).run()
    except (KeyboardInterrupt, EOFError): print(); last()
    except OSError as e: print(e); last(); return 1
    except Exception: traceback.print_exc(); last(); return 1
    return 0

def browser():
    """Whether a browser with windows can be opened here."""
    if sys.platform not in ('win32', 'darwin') and not (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')): return False         # else a text browser could take over this window
    try: webbrowser.get(); return True
    except webbrowser.Error: return False

def through(ui, out):
    """The guide, in its own thread."""
    try: guide.Guide(ui, drives.system(), HERE).run(); out.append(0)
    except Exception as e: traceback.print_exc(); ui.wait('auto.error' if ui.dark else 'error', what=repr(e)); out.append(1)

def in_browser(address_only=False, frame=None, show=None):
    other = lock.take()
    if other is not None: return already(other, not address_only and not show)
    for old in glob.glob(os.path.join(glob.escape(MINE), 'open-*.html')): close_page(old)           # from one that was cut off
    ui = web.Web(None, frame); address, out, page, since = ui.start(), [], None, time.monotonic(); lock.say(address)
    t = threading.Thread(target=through, args=(ui, out), daemon=True); t.start()
    if show: show(address)
    elif not address_only: page = open_page(address)
    print(f'\nHjelperen åpnes i nettleseren. Ser du den ikke? Åpne denne adressen. Ikke lukk dette vinduet.\nThe helper opens in your browser. Don\'t see it? Open this address. Don\'t close this window.\n\n  {address}\n\nCtrl+C: stopp / stop', flush=True)
    try:
        while t.is_alive():
            t.join(0.5)
            if page and (ui.seen or time.monotonic() - since > 120): close_page(page); page = None
    except KeyboardInterrupt:
        out = [0]
        if ui.hold: print('\n  !! ' + '\n  !! '.join(screens.WORDS['lost.hold']) + '\n', flush=True)
    close_page(page); ui.end(); ui.finish()
    return out[0]

def main():
    for stream in sys.stdout, sys.stdin:
        if hasattr(stream, 'reconfigure'): stream.reconfigure(errors='replace')
    if '--help' in sys.argv[1:] or '-h' in sys.argv[1:]: print(__doc__); return 0
    try: recipe.Cards(os.path.join(HERE, 'autostart'), recipe.Builds(os.path.join(HERE, 'builds')))
    except recipe.Bad as e: print(f'{e}\nHent xt2-helper.zip på nytt, og pakk ut hele. Ikke «Source code (zip)»: den mangler noe. / Fetch xt2-helper.zip again, and unpack all of it. Not "Source code (zip)": something is missing there.\n  {screens.LINKS["releases"]}'); return 1
    if '--address' in sys.argv[1:]: return in_browser(address_only=True)
    if '--terminal' in sys.argv[1:] or not browser(): return in_terminal()
    return in_browser()

if __name__ == '__main__': sys.exit(main())
