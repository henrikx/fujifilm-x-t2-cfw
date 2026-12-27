#!/bin/bash
# The cards for measure/try_card_log.py in work/cards/: 4 GB (as files with holes), FAT32 in the first 64 or 200 MB.
set -euo pipefail
out=$(cd "$(dirname "$0")/.." && pwd)/work/cards; mkdir -p "$out"; cd "$out"
part=$(mktemp); trap 'rm -f "$part" "$part".*' EXIT
card() { truncate -s 0 $1.img; truncate -s 4G $1.img; printf "label: dos\nstart=8192,size=$2,type=c\n" | sfdisk -q $1.img; dd if="$part" of=$1.img bs=512 seek=8192 conv=notrunc,sparse status=none; }
truncate -s 200M "$part"; mkfs.vfat -h 8192 -F 32 -s 1 "$part" >/dev/null
head -c 300000 /dev/urandom > "$part.jpg"; printf 'XT2 LOG 1 MS 1000 BUILD 5\r\nfrom before\r\n' > "$part.txt"
mmd -i "$part" ::DCIM ::DCIM/100_FUJI; mcopy -i "$part" "$part.jpg" ::DCIM/100_FUJI/DSCF0007.JPG; mcopy -i "$part" "$part.txt" ::XT2LOG.TXT; card fat 409600
truncate -s 0 "$part"; truncate -s 64M "$part"; mkfs.vfat -h 8192 -F 32 -s 1 "$part" >/dev/null
mmd -i "$part" ::DCIM ::DCIM/100_FUJI; head -c 70000000 /dev/zero > "$part.big"; mcopy -i "$part" "$part.big" ::FILL.BIN 2>/dev/null || true
for n in 1 2 3; do free=$(mdir -i "$part" :: | grep "bytes free" | tr -dc 0-9); [ "${free:-0}" -gt 0 ] || break; head -c "$free" /dev/zero > "$part.big"; mcopy -i "$part" "$part.big" ::FILL$n.BIN; done; mdir -i "$part" :: | tail -1; card full 131072
