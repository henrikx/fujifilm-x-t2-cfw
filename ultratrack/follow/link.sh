#!/bin/bash
# In the container: compile and link this folder as plain or neon into $2.elf, .bin, .sym, .asm; $3: the entry of the menu, 0 or 1, that is left to Fuji's tracking, -1 none; $4: 1 with measure.c, focus_log.c and card_log.c of measure/. With $3 = 0 the improved Wide/Tracking is left out, for the room: of its files only what the others use is linked. The vector unit is used in pixels.c and ultra_pixels.c only. All C is made small and in Thumb code, two fifths shorter: there is little room. In .sym the address of a Thumb function is odd, as a call needs it.
set -eo pipefail
cd "$(dirname "$0")"; . ./flags
own=$(mktemp -d); [ $1 = neon ] && n=1 || n=0; general=-mgeneral-regs-only
measure=${4:-0}; straight=${STRAIGHT:-${LONG_FILE:-0}}; [ "${BOTH_SIDES:-1}" = 1 ] || straight=0; drop=; [ "${3:--1}" = 0 ] && { common="$common -ffunction-sections -fdata-sections"; drop=--gc-sections,; }; common="$common -DMEASURE=$measure -DBOTH_SIDES=${BOTH_SIDES:-1} -DAFTER_BLUR=${AFTER_BLUR:-${LONG_FILE:-0}} -DFLOCK=${FLOCK:-${LONG_FILE:-0}} -DSTRAIGHT=$straight"; single=0; [ "${LONG_FILE:-0}" = 0 ] || single=1; common="$common -DSINGLE=$single"; files="choose follow look picture vote wait"; [ $single = 0 ] || files="$files single"; [ $measure = 0 ] || files="$files measure focus_log card_log"
files="$files $(ls ultra*.c | grep -v pixels | sed "s/\.c//" | tr "\n" " ")"; pixels="pixels ultra_pixels"
# AFTER_BLUR=1: green again after a change of size behind a blur (ultratrack/docs/study/going-nearer.md, "White after to and fro"); no room for it in the usual file, so without being told only with LONG_FILE=1
# FLOCK=1: UltraTrack follows birds that turn, and birds in flocks (ultratrack/docs/birds.md); likewise only with LONG_FILE=1
# STRAIGHT=1: a search at the side goes where the size says at once, and a look to both sides comes only if it finds nothing (ultratrack/docs/study/focus-pulse.md); likewise only with LONG_FILE=1, and not with BOTH_SIDES=0
# These parts of -Os make this code longer, 1,800 bytes together (tried one by one and together, GCC 15.2)
less="-fno-tree-loop-im -fno-tree-sra -fno-schedule-insns2 -fipa-pta -fno-tree-dominator-opts -fno-move-loop-invariants -fno-if-conversion -fno-reorder-blocks -fno-tree-scev-cprop -fno-caller-saves -fno-tree-ter -fno-shrink-wrap"
# And these for one file each: 270 bytes together, and 114 for wait and vote. Such a choice for the other files would save about 900 more
fewer() { case $1 in ultra|ultra_size) echo -fira-algorithm=priority;; ultra_press) echo -fno-tree-loop-optimize;; ultra_scene) echo -fno-inline-functions-called-once;;
    ultra_light) echo -fno-tree-vrp -fno-optimize-sibling-calls;;
    wait|vote) echo -fno-forward-propagate -fno-inline-functions-called-once -fno-ipa-pta -fno-tree-vrp -fno-tree-phiprop;; esac; }
# For BOTH_SIDES, which needs the room, and since 2026-12-27 for all: 790 bytes, chosen in the same way. UltraTrack's frames are not dearer (ultratrack/sim/rebuild/speed.py: 6.49 ms with and without)
room() { case $1 in
    choose) echo -fno-optimize-sibling-calls -fno-tree-tail-merge;;
    follow) echo -fno-ipa-modref -fno-tree-loop-ivcanon -fno-tree-tail-merge -fno-forward-propagate -fno-optimize-sibling-calls -fno-guess-branch-probability -fno-tree-coalesce-vars;;
    look) echo -fno-inline -fno-tree-coalesce-vars -fno-tree-forwprop;;
    picture) echo -fno-tree-forwprop -fira-region=all -fno-tree-coalesce-vars -fno-optimize-sibling-calls;;
    ultra) echo -fno-section-anchors -fno-forward-propagate -fno-inline-small-functions -fno-tree-loop-ivcanon -fno-tree-fre -fno-guess-branch-probability -fno-tree-tail-merge -fno-ipa-pure-const -fweb;;
    ultra_blob) echo -fno-code-hoisting -fno-inline-functions-called-once -fno-tree-coalesce-vars -fno-tree-pre -fno-optimize-sibling-calls -fno-forward-propagate -fno-tree-forwprop -fno-tree-slsr -fno-auto-inc-dec;;
    ultra_look) echo -fno-tree-ch -fno-tree-tail-merge -fno-lra-remat;;
    ultra_press) echo -fno-code-hoisting -fno-tree-reassoc -fno-late-combine-instructions -fno-optimize-sibling-calls -fno-tree-fre -fno-tree-sink;;
    ultra_scene) echo -fno-tree-fre -fno-section-anchors -fno-tree-forwprop -fno-tree-vrp -fno-guess-branch-probability -fno-tree-loop-optimize -fno-late-combine-instructions -fno-tree-coalesce-vars;;
    ultra_size) echo -fno-tree-loop-optimize -fno-ipa-cp -fno-tree-forwprop -fno-tree-sink;;
    vote) echo -fno-cse-follow-jumps -fira-algorithm=priority -fno-if-conversion2;;
    wait) echo -fno-optimize-sibling-calls -fno-tree-coalesce-vars -fno-guess-branch-probability -fno-tree-tail-merge -fno-late-combine-instructions -fira-region=all -fno-tree-dce -fno-tree-fre -fweb;;
    esac; }
# Chosen again in the same way when the subject's size and the light had come together (2026-12-27): 200 bytes. They come last, so -f.. takes back a -fno-.. from above
again() { case $1 in
    look) echo -ftree-partial-pre -flive-range-shrinkage -fgcse-after-reload;;
    ultra) echo -fno-ssa-phiopt -fno-dce -fno-early-inlining -fno-ipa-vrp -flive-range-shrinkage -ftree-sra -fguess-branch-probability;;
    ultra_blob) echo -fno-ipa-sra;;
    ultra_grown) echo -fno-tree-forwprop -fschedule-insns -fmove-loop-invariants -freorder-blocks;;
    ultra_light) echo -fno-late-combine-instructions -ftree-dominator-opts;;
    ultra_look) echo -flive-range-shrinkage -fno-forward-propagate -fno-ipa-pta -ftree-ter;;
    ultra_press) echo -fschedule-fusion;;
    ultra_scene) echo -fschedule-fusion -ftree-fre;;
    ultra_size) echo -fno-tree-vrp -ftree-dominator-opts -freorder-blocks;;
    vote) echo -ftree-dominator-opts;;
    esac; }
source_of() { [ -f $1.c ] && echo -c $1.c || echo -I. -c ../../measure/$1.c; }
for f in $files; do small="-Os -mthumb $less $(fewer $f) $(room $f) $(again $f)"; arm-none-eabi-gcc $common $small -DNEON=$n -DORIGINAL=${3:--1} $general $(source_of $f) -o $own/$f.o; done
for f in $pixels; do small="-Os -mthumb"; if [ $n = 1 ]; then arm-none-eabi-gcc $common $small $neon -c $f.c -o $own/$f.o; else arm-none-eabi-gcc $common $small -DNEON=0 $general -c $f.c -o $own/$f.o; fi; done
arm-none-eabi-gcc $common -DNEON=$n -c hooks.S -o $own/hooks.o
arm-none-eabi-gcc $common $([ "${LONG_FILE:-0}" = 0 ] || echo -Wl,--defsym=LONG_FILE=1) $([ "${PIXELS:-0}" = 0 ] || echo -Wl,--defsym=PIXELS=1) -Wl,-T,follow.ld,$drop--build-id=none $own/hooks.o $(for f in $pixels $files; do echo $own/$f.o; done) -o $2.elf
arm-none-eabi-objcopy -O binary -j .text $2.elf $2.bin
arm-none-eabi-readelf -sW $2.elf | awk '$4 == "FUNC" && $2 ~ /[13579bdf]$/ { print substr($2, 1, 7) substr("02468ace", index("13579bdf", substr($2, 8)), 1), $2 }' > $own/thumb
arm-none-eabi-nm -n $2.elf | awk 'NR == FNR { odd[$1] = $2; next } $2 ~ /[tT]/ && $1 in odd { $1 = odd[$1] } NF == 3' $own/thumb - > $2.sym
arm-none-eabi-objdump -d $2.elf > $2.asm
