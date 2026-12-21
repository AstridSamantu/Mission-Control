#!/usr/bin/env python3
"""Bring the loopback interface up inside a fresh network namespace (no 'ip' tool needed).

Used by tools/package.py to run run_all.sh with no network:
    unshare -n bash -c 'python3 tools/lo_up.py && ./run_all.sh'
Only 127.0.0.1 works inside; every outside address is unreachable.
"""
import fcntl
import socket
import struct

SIOCGIFFLAGS, SIOCSIFFLAGS, IFF_UP = 0x8913, 0x8914, 0x1
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
flags = struct.unpack("16sH", fcntl.ioctl(s, SIOCGIFFLAGS, struct.pack("16sH", b"lo", 0))[:18])[1]
fcntl.ioctl(s, SIOCSIFFLAGS, struct.pack("16sH", b"lo", flags | IFF_UP))
print("loopback up")
