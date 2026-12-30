#!/bin/bash
# Build work/all/ffboot.bin and ffsys.bin: the start from the memory card with ultratrack/follow/, ultratrack/square/, afmode/ and menu/ in it, all from their own sources, only at
# other addresses. Writes to work/all/ only; needs work/card/ (card/build.sh). See docs/port.md.
# Other builds, in folders of their own:
#   all/build.sh fuji-wide|fuji-ultra       that entry of the menu is Fuji's untouched tracking, the other one ours: work/all-fuji-wide/ ...
#   all/build.sh measure                    UltraTrack ours, the other entry Fuji's (no room for both), and the AF MODE list shows times and checks (measure/README.md); measure-locked: with the lock
#   all/build.sh locked                     as without a name, but the functions that erase and write flash do nothing: what is chosen or goes wrong is gone with a restart (docs/port.md
#                                           says when the lock is not there). The one for the first tries on a camera; the menu shows ULTRATRACK TEST: work/all-locked/
# BOTH_SIDES=0 before any of them: the search at the side only goes nearer, without a look to both sides first. In folders with -near behind the name.
# IMPROVED_WIDE=0 before it, with no name or locked: the menu's WIDE/TRACKING is Fuji's untouched tracking; about 10 KB less (docs/room.md). In folders with -fuji behind the name.
# AFTER_BLUR=1 before any of them: green again after a change of size behind a blur (ultratrack/docs/study/going-nearer.md, "White after to and fro"). On with LONG_FILE=1, where AFTER_BLUR=0 leaves it out; there is no room for it without, except with IMPROVED_WIDE=0 and in the measuring builds.
# FLOCK (birds that turn, and flocks: ultratrack/docs/birds.md) is on with LONG_FILE=1, no room without. ultratrack/follow/link.sh sets it; it can't be chosen here.
# STRAIGHT (a search at the side goes where the size says at once: ultratrack/docs/study/focus-pulse.md) is on with LONG_FILE=1, no room without; ultratrack/follow/link.sh.
# PIXELS=0 with LONG_FILE=1: the bad pixels of PIXEL MAPPING are repaired in photos only, as Fuji does it; without it in film too (pixels/README.md). Never in the short file.
# MODS="iso" with LONG_FILE=1: the mods of mods/ to put in (docs/mods.md); all of them without it, none with MODS= in front, then in folders with -plain in the name. Never in the short file.
#             "iso highlight zebra log": the zebra stripes by what will be full in the raw file (mods/zebra/, docs/zebra.md; mods/highlight/ counts for them, docs/highlight-warning.md), and SAVE LOG TO CARD, off
#             until it is ticked in the menu (mods/log/, docs/card-log.md). Only when named; "iso highlight zebra" is the same without the log. In folders with -highlight, -zebra, -log.
#             "iso highlight zebra log startwarn": all of them, and for ten seconds at the start what is not on auto (mods/startwarn/, docs/start-warning.md). Only when named; its row in the menu is behind the log's. In folders with -warn.
#             " formatguard" behind startwarn stops FORMAT once at the card the camera was started from (mods/formatguard/, docs/format-guard.md). Only when named. In folders with -format.
#             " wifi" at the end of any of them: a picture asked for over Wi-Fi while another one was not read to its end is answered (mods/wifi/, docs/wifi-freeze.md). Only when named. In folders with -wifi.
#             With it a lost packet is also sent again sooner while pictures go to a phone (mods/wifispeed/, docs/wifi-speed.md): one word, no code. WIFI_SPEED=0 in front leaves it out, in the same folder.
# INTO=NAME before any of them: the folder of the build comes into work/NAME/ in place of work/.
# LONG_FILE=1 before any of them, and before card/build.sh: a file of 262,144 bytes, 61,440 more for the follower, and with it UltraTrack in AF-S. Works on the camera, and is the ordinary build. In folders with -long behind the name.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
case ${1-} in ""|locked) [ "${IMPROVED_WIDE:-1}" = 0 ] && original=0 || original=-1;; fuji-wide|measure|measure-locked) original=0;; fuji-ultra) original=1;; *) sed -n "4,19p" "$0" >&2; exit 1;; esac
case ${1-} in measure*) measure=1;; *) measure=0;; esac
case ${1-} in *locked) locked=1;; *) locked=0;; esac
both=${BOTH_SIDES:-1}; [ $both = 0 ] || both=1
out=$root/work/${INTO:+$INTO/}all${1:+-$1}; case ${1-}$original in 0|locked0) out=$out-fuji;; esac; [ $both = 1 ] || out=$out-near
long=${LONG_FILE:-0}; [ $long = 0 ] && card=$root/work/card || { long=1; card=$root/work/card-long; }
mods=; wifi=; [ $long = 0 ] || { mods=${MODS-iso}
  case " $mods" in *" wifi") wifi=wifi; mods=${mods%wifi}; mods=${mods% };; *" wifi "*) echo "wifi goes last in MODS" >&2; exit 1;; esac
  [ -n "$mods" ] || out=$out-plain
  for m in highlight zebra log; do case " $mods " in *" $m "*) out=$out-$m;; esac; done
  case " $mods " in *" highlight "*) ;; *" zebra "*) echo 'zebra needs highlight: MODS="iso highlight zebra"' >&2; exit 1;; esac
  case " $mods " in *" log "*) m=${mods% formatguard}; [ "${m% startwarn}" = "iso highlight zebra log" ] || { echo 'the log needs MODS="iso highlight zebra log"' >&2; exit 1; };; esac
  case " $mods " in *" startwarn "*) out=$out-warn; [ "${mods% formatguard}" = "iso highlight zebra log startwarn" ] || { echo 'the start warning needs MODS="iso highlight zebra log startwarn"' >&2; exit 1; };; esac
  case " $mods " in *" formatguard "*) out=$out-format; [ "$mods" = "iso highlight zebra log startwarn formatguard" ] || { echo 'the stop at FORMAT needs MODS="iso highlight zebra log startwarn formatguard"' >&2; exit 1; };; esac; out=$out${wifi:+-wifi}-long; mods="$mods${wifi:+${mods:+ }wifi}"; }
[ $long = 1 ] || [ -z "${MODS-}" ] || echo "without LONG_FILE=1 there is no room for mods: $MODS left out" >&2
[ $long = 1 ] && pixels=${PIXELS:-1} || pixels=0
mkdir -p "$out"; rm -f "$out"/pixels.* "$out"/page.* "$out"/mod-* "$out"/ffboot.bin "$out"/ffsys.bin "$out"/SHA256SUMS "$out"/mod-sources.sha256    # a build that stops leaves no old file to be taken for the new one
speed=; [ -z "$wifi" ] || [ "${WIFI_SPEED:-1}" = 0 ] || { speed=wifispeed; cp "$root/mods/wifispeed/xt2-441.json" "$out/mod-wifispeed.json"; }      # for all/files.py
sources=$(cd "$root" && for m in $mods $speed; do find "mods/$m" -type f ! -path '*/__pycache__/*' ! -name '.*' | LC_ALL=C sort | xargs -d '\n' sha256sum mods/hooks.py || exit 1; done)      # what this build is made of: tools/check --camera looks whether it is this checkout
loaded=$(awk '$3 == "loaded" { print "0x" $1 }' "$card/starter.sym")
podman build -q -t localhost/fuji-arm "$root/arm" >/dev/null
podman run --rm --network none --security-opt label=disable -e MODS="$mods" -e BOTH_SIDES=$both -e LONG_FILE=$long -e AFTER_BLUR=${AFTER_BLUR:-$long} -e PIXELS=$pixels -v "$root:/src:ro" -v "$out:/out" localhost/fuji-arm bash -euc '
  flags="-mcpu=cortex-a9 -marm -mfloat-abi=soft -mgeneral-regs-only -mno-unaligned-access -ffreestanding -nostdlib -fno-tree-loop-distribute-patterns -fno-unwind-tables -Wall -Wextra -Werror"
  place() { sed -E "s/^CODE = .*/CODE = $3; CODE_END = $4;/; s/^STATE = .*/STATE = 0x170000; STATE_END = 0x17ff00;/" /src/$1 > /out/$2.ld; grep -q "^CODE = $3" /out/$2.ld; }
  if [ $LONG_FILE = 0 ]; then single=0; long=; m=0x23800; mend=0x23b00; a=0x23b00; aend=0x23d80
  else single=1; long=-Wl,--defsym=LONG_FILE=1; m=0x22a00; mend=0x22e00; a=0x23900; aend=0x23b40; fi       # docs/room.md
  place menu/menu.ld menu $m $mend
  place afmode/af_mode.ld af_mode $a $aend
  link() { arm-none-eabi-gcc $flags $long -Wl,-T,$2,--build-id=none "${@:3}" -o /out/$1.elf
           arm-none-eabi-objcopy -O binary -j .text /out/$1.elf /out/$1.bin; arm-none-eabi-nm -n /out/$1.elf > /out/$1.sym; arm-none-eabi-objdump -d /out/$1.elf > /out/$1.asm; }
  /src/ultratrack/follow/link.sh neon /out/follower '"$original $measure"'
  link early /src/all/early.ld -Os -DLOCKED='"$locked"' -Wl,--defsym=loaded='"$loaded"' /src/all/early.S /src/all/patch.c
  page=
  if [ $single = 1 ]; then       # the page ULTRATRACK in the menu
    link page /src/menu/page.ld /src/menu/page.S; page=$(for n in choose current text; do sed -n "s/^\([0-9a-f]*\) . page_$n$/-Wl,--defsym=page_$n=0x\1/p" /out/page.sym; done)
  fi
  link menu /out/menu.ld $page -DSINGLE=$single -DMEASURE='"$measure"' -DLOCKED='"$locked"' $([ '"$locked"' = 0 ] || sed -n "s/^\(0*\)\([0-9a-f]*\) . text$/-Wl,--defsym=text=0x\2/p" /out/early.sym) $(sed -n "s/^\(0*\)\([0-9a-f]*\) . measured_text$/-Wl,--defsym=measured_text=0x\2/p" /out/follower.sym) /src/menu/menu.S
  link af_mode /out/af_mode.ld -Os /src/afmode/entries.S /src/afmode/af_mode.c
  arm-none-eabi-gcc $flags -mcpu=cortex-a9 $long -Wl,-T,/src/ultratrack/square/square.ld,--build-id=none -DSINGLE=$single $(sed -n "s/^\(0*\)\([0-9a-f]*\) . single_tick$/-Wl,--defsym=single_tick=0x\2/p" /out/follower.sym) /src/ultratrack/square/square.S -o /out/square.elf
  arm-none-eabi-objcopy -O binary -j .text /out/square.elf /out/square.bin; arm-none-eabi-nm -n /out/square.elf > /out/square.sym
  for m in $MODS; do
    made=$(mktemp -d); python3 -I /src/mods/hooks.py /src/mods/$m/xt2-441.json $made
    counts=; case "$m $MODS " in zebra*" highlight "*) counts=-DCOUNTS=$(sed -n "s/^STATE = \(0x[0-9a-f]*\);.*/\1/p" /src/mods/highlight/ours.ld);; esac      # where it finds the shares of full points
    seen=
    case "$m $MODS " in
      zebra*" log "*) log=$(sed -n "s/^CODE = \(0x[0-9a-f]*\);.*/\1/p" /src/mods/log/ours.ld); sed -i "s/^#define RECEIVE .*/#define RECEIVE $log/" $made/facts.h; grep -q "^#define RECEIVE $log" $made/facts.h;;      # it waits through the log
      log*) of() { for n in $3; do a=$(sed -n "s/^\([0-9a-f]*\) . $n$/0x\1/p" /out/$2.sym); [ $(echo $a | wc -w) = 1 ]; seen="$seen -Wl,--defsym=$1_$n=$a"; done; }          # what it reads of the others
            of H mod-highlight "plan fresh kept given turns marks odds"; of Z mod-zebra "able_then ours want_by held_ms"; of U follower shared; seen="$seen $(sed -n "s/^\(0*\)\([0-9a-f]*\) . hook_text$/-Wl,--defsym=hook_text=0x\2/p" /out/menu.sym)";;
      startwarn*) seen=$(for n in LEAF on_ticked hook_log; do sed -n "s/^\([0-9a-f]*\) . $n$/-Wl,--defsym=L_$n=0x\1/p" /out/mod-log.sym; done); [ $(echo $seen | wc -w) = 3 ];;      # the row of the log is in its list too
      formatguard*) seen=$(sed -n "s/^\([0-9a-f]*\) . on_drawn$/-Wl,--defsym=S_on_drawn=0x\1/p" /out/mod-startwarn.sym); [ $(echo $seen | wc -w) = 1 ];;      # which has the hook at the end of a drawing
    esac
    smaller=; case $m in formatguard|wifi) smaller=-flto;; esac       # their logic put into their layers: a fifth less
    link mod-$m /src/mods/$m/ours.ld -mcpu=cortex-a7 -Os $smaller $counts $seen -I$made -I/src/mods/$m $made/hooks.S /src/mods/$m/$m.c /src/mods/$m/ours.c
  done
  [ $PIXELS = 0 ] || link pixels /src/pixels/pixels.ld -Os /src/pixels/pixels.c
  arm-none-eabi-size -A /out/follower.elf | grep -E "text|ours|ultra|measure|state"'
ALL_BUILT="$out" OPENBLAS_NUM_THREADS=1 "$root/work/venv/bin/python" -I "$root/all/files.py"
[ -z "$sources" ] || printf "%s\n" "$sources" > "$out/mod-sources.sha256"
