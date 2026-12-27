#!/bin/bash
# Import, analyse and decompile the unpacked segments (output: work/c/*.c, log: work/ghidra.log).
set -eo pipefail; cd "$(dirname "$0")/../.."
nice -n 19 podman run --rm --name fuji-ghidra-run --userns=keep-id --cpus 4 --memory 11g -e HOME=/tmp -v "$PWD":/w:Z localhost/fuji-ghidra \
 /opt/ghidra/support/analyzeHeadless /w/work/gproj xt2 -import /w/work/seg_230000.bin -overwrite -processor ARM:LE:32:v7 \
 -loader BinaryLoader -loader-baseAddr 0xb51000 -scriptPath /w/tools/ghidra -preScript AddSegs.java -postScript DumpC.java \
 -analysisTimeoutPerFile 5400 -max-cpu 4 > work/ghidra.log 2>&1
