#!/usr/bin/env python3
"""Decode a Fujifilm FWUP DAT: strip the 0x200+ header, invert every body byte."""
import sys, struct
src, dst = sys.argv[1:3]
d = open(src, 'rb').read()
print('header words after model table:', [hex(x) for x in struct.unpack('<5I', d[0x200:0x214])])
open(dst, 'wb').write(bytes(d).translate(bytes(255 - i for i in range(256))))
