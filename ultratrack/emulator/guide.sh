#!/bin/bash
# What a user does with the camera, run in the emulated one: before every build that goes to a camera, after all/build.sh. About 25 minutes (12 of them the back button scenes; they have not all been run together yet); 0 only if everything is good.
#   ultratrack/emulator/guide.sh [BUILD ...]     BUILD: the word given to all/build.sh, locked if none is given; stock: Fuji's firmware alone; or a folder with a /, as work/try/all-long. A build with the long file (locked-long) also gets the scenes af_s_...: UltraTrack in AF-S, ultratrack/emulator/single.py
# Where a scene is wrong Fuji's firmware does the same scene: after many presses the emulator may take no more, with that one as well. The same from the same press on is told and doesn't count.
# The scenes are in guide.py and, the last two, in ours_short_search.py. SCENES="side_1 long" for some only, JOBS=2 with little memory (one takes 0.7 GB). What each did: work/guide/SCENE-BUILD.txt, or in the folder GUIDE (a / in it, inside of work/, for this run alone: its .txt are deleted)
set -uo pipefail
cd "$(dirname "$0")/../.."
if [ "$(cat emulator/patches/*.patch | sha256sum)" != "$(cat "${EMULATOR:-work}/emu-target/release-emulator/lib_native.so.patches" 2>/dev/null)" ]; then echo "the emulator is not built with these patches: emulator/build-python.sh"; exit 2; fi
builds=("$@"); [ $# = 0 ] && builds=(locked)
place() { [[ $1 = */* ]] && echo "${1%/}" || echo "work/all-$1"; }
long() { [[ $1 = *-long || $1 = */* && $(stat -c %s "$(place "$1")/ffboot.bin") = 262144 ]]; }                              # with the long file
name() { n=$(basename "$1"); echo "${n#all-}"; }
for b in "${builds[@]}"; do
  [ "$b" = stock ] || { [ -f "$(place "$b")/ffboot.bin" ] && sha256sum "$(place "$b")/ffboot.bin"; } || { echo "$(place "$b") is not built"; exit 2; }
done
export WALL_SECONDS=1500 GUIDE=${GUIDE:-work/guide}
mkdir -p "$GUIDE"
one() {
  build=$2; set -- "$1" "$(name "$2")"
  out=$GUIDE/$1-$2.txt
  case $1 in
    from_side|between_scans)                                   # these say only what they see: judged here
      emulator/python.sh ultratrack/emulator/ours_short_search.py "$1" "$build" > "$out" 2>&1
      if grep -q 'THE CAMERA STANDS STILL' "$out"; then word='WRONG, THE CAMERA STANDS STILL'
      elif grep -q 'THE EMULATOR STOPS' "$out" || ! grep -q '^failure null' "$out"; then word='WRONG, not run to the end'
      elif [ "$1" = between_scans ] && [ "$(grep -c 'ASKED' "$out")" != 2 ]; then word='WRONG, the ask between two scans did not come up'
      else word=good; fi
      echo "$2 $1: $word" >> "$out";;
    *) scene "$1" "$2" "$build";;
  esac
  if tail -n 1 "$out" | grep -q "^$2 $1: good"; then tail -n 1 "$out"; return; fi
  if [ "$2" != stock ] && [[ $1 != af_s_* ]] && [ "$1" != from_side ] && [ "$1" != between_scans ]; then
    scene "$1" stock stock
    if [ "$(wrong "$out")" = "$(wrong "$GUIDE/$1-stock.txt")" ] && wrong "$out" | grep -q 'no request' && ! wrong "$out" | grep -qv 'no request or no result\|no picture'; then
      echo "$2 $1: presses stop working, from the same one on as with Fuji's firmware alone: not ours. $(wrong "$out" | head -n 1)"; return
    fi
  fi
  grep '^ *[0-9]* WRONG:' "$out" | cut -c1-200
  tail -n 1 "$out"
  return 1
}
scene() {                                                      # SCENE NAME BUILD. Fuji's only once for all builds
  (flock 9; [ "$2" = stock ] && [ -s "$GUIDE/$1-stock.txt" ] || emulator/python.sh ultratrack/emulator/guide.py "$1" "$3" > "$GUIDE/$1-$2.txt" 2>&1) 9> "$GUIDE/$1-$2.lock"
}
wrong() { sed -n 's/^ *[0-9]* WRONG: \(.*\) | lens .*/\1/p' "$1"; }
export -f one scene wrong name
rm -f "$GUIDE"/*.txt "$GUIDE"/*.lock
af_s=$(grep -o '^def af_s_[a-z_]*' ultratrack/emulator/single.py | cut -c5-)
for s in ${SCENES:-lists sides middle long side_0 side_1 side_11 side_12 in_a_scan after_full after_burst next_press on_first half_first on_first_no_ae half_first_no_ae on_picture both_picture on_burst both_burst both_focus side_again side_picture grows shrinks there_and_back grows_side grows_at_side grows_picture grows_again from_side between_scans $af_s}; do
  for b in "${builds[@]}"; do [[ $s = af_s_* ]] && ! long "$b" || [ "$b $s" = 'stock from_side' ] || [ "$b $s" = 'stock between_scans' ] || echo "$s $b"; done
done | xargs -P "${JOBS:-4}" -L 1 bash -c 'one "$0" "$1"' && echo 'THE GUIDE: all good' || { echo 'THE GUIDE: WRONG, see above'; exit 1; }
