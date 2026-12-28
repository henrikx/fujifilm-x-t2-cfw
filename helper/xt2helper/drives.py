"""The memory cards the computer can see. Lists them, mounts and unmounts; never formats, never powers a reader off. One class for each system, all with: drives(), mount(drive), unmount(drive)."""
import json, os, plistlib, subprocess, sys, time

LIMIT = 33000000000             # a card sold as 32 GB. A drive that is larger is not shown, so nobody can choose it, and it is never unmounted

class Drive:
    """key: what the system calls the volume. serial: its volume serial number; empty or 0 on a card that the X-T2 formatted, so it never tells two cards apart by itself. root: where it is mounted, or None. fs: 'FAT32', 'EXFAT' or what else it says."""
    def __init__(self, key, name, label, size, serial, fs, root, readonly=False, whole=None, single=True):
        self.key, self.name, self.label, self.size, self.serial, self.fs, self.root, self.readonly, self.whole, self.single = key, name, label, size, serial, fs, root, readonly, whole or key, single
    def where(self):
        """The same as long as the same card stays in the same reader."""
        return self.key, self.serial, self.size
    def text(self):
        return f'{self.size / 1e9:.0f} GB  ·  {self.label or self.name.strip() or "?"}  ·  {self.root or self.key}'

def run(*command):
    try: p = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    except (OSError, subprocess.TimeoutExpired): return None
    return p.stdout if p.returncode == 0 else None

class Linux:
    SYSTEM = ('/boot', '/efi', '/usr', '/home', '/var', '/etc', '/opt', '/sysroot', '/ostree', '/nix')        # with all that is in them

    def look(self):
        for columns in ('PATH,NAME,RM,SIZE,FSTYPE,FSVER,UUID,LABEL,VENDOR,MODEL,TRAN,TYPE,MOUNTPOINT,MOUNTPOINTS,RO', 'PATH,NAME,RM,SIZE,FSTYPE,FSVER,UUID,LABEL,VENDOR,MODEL,TRAN,TYPE,MOUNTPOINT,RO', 'PATH,NAME,RM,SIZE,FSTYPE,UUID,LABEL,VENDOR,MODEL,TRAN,TYPE,MOUNTPOINT,RO'):
            out = run('lsblk', '-J', '-b', '-o', columns)
            if out: return json.loads(out.decode('utf-8', 'replace'))['blockdevices']
        return []

    def sd(self, disk):
        """A slot of the computer's own says 'not removable'; there the kernel knows whether it is an SD card or memory that is soldered in."""
        try:
            with open(f'/sys/block/{disk["name"]}/device/type') as f: return f.read().strip() == 'SD'
        except OSError: return False

    def mounts(self, part):
        """Where it is mounted; an older lsblk tells of one place only."""
        return [m for m in [part.get('mountpoint')] + (part.get('mountpoints') or []) if m]

    def runs(self, part):
        """Whether the system runs from it, or from something inside it: an encrypted part, a volume group."""
        return any(m in ('/', '[SWAP]') or any((m + '/').startswith(s + '/') for s in self.SYSTEM) for m in self.mounts(part)) or any(map(self.runs, part.get('children') or []))

    def drives(self):
        out, yes = [], (True, 1, '1')
        for disk in self.look():
            if disk.get('type') != 'disk' or not (disk.get('rm') in yes or str(disk['name']).startswith('mmcblk') and self.sd(disk)): continue
            parts = disk.get('children') or [disk]
            if int(disk.get('size') or 0) > LIMIT or self.runs(disk): continue
            for p in parts:
                if p.get('type') not in ('part', 'disk') or not p.get('fstype'): continue
                kind = p['fstype'].lower()
                fs = {'exfat': 'EXFAT', 'vfat': str(p.get('fsver') or self.version(p)).upper()}.get(kind, kind.upper())
                out.append(Drive(p['path'], f'{disk.get("vendor") or ""} {disk.get("model") or ""}'.strip() or disk['name'], p.get('label') or '', int(p['size']), p.get('uuid') or '', fs, next(iter(self.mounts(p)), None),
                                 p.get('ro') in yes, disk['path'], len(parts) == 1))
        return out

    def version(self, part):
        """For an older lsblk that does not tell FAT16 from FAT32."""
        out = run('udevadm', 'info', '--query=property', '--name', part['path']) or b''
        return 'FAT32' if b'ID_FS_VERSION=FAT32' in out else 'FAT?'

    def mount(self, drive):
        return run('udisksctl', 'mount', '--no-user-interaction', '-b', drive.key) is not None

    def unmount(self, drive):
        return run('udisksctl', 'unmount', '--no-user-interaction', '-b', drive.key) is not None

class Mac:
    def info(self, name):
        out = run('diskutil', 'info', '-plist', name)
        try: return plistlib.loads(out) if out else {}
        except Exception: return {}

    def drives(self):
        out = run('diskutil', 'list', '-plist')
        found = []
        try: disks = plistlib.loads(out)['AllDisksAndPartitions'] if out else []
        except Exception: return []
        for disk in disks:
            whole = self.info(disk['DeviceIdentifier'])
            if not (whole.get('RemovableMedia') or whole.get('Removable')) or whole.get('VirtualOrPhysical') == 'Virtual' or whole.get('BusProtocol') == 'Disk Image' or whole.get('SystemImage') or int(whole.get('Size') or whole.get('TotalSize') or 0) > LIMIT: continue
            parts = disk.get('Partitions') or [disk]
            for p in parts:
                i = self.info(p['DeviceIdentifier'])
                if not i.get('FilesystemType'): continue
                fs = {'exfat': 'EXFAT', 'msdos': 'FAT32' if 'FAT32' in str(i.get('FilesystemName', '')) + str(i.get('FilesystemUserVisibleName', '')) else 'FAT?'}.get(i['FilesystemType'], i['FilesystemType'].upper())
                found.append(Drive(i.get('DeviceNode', p['DeviceIdentifier']), whole.get('MediaName') or '', i.get('VolumeName') or '', int(i.get('Size') or i.get('TotalSize') or 0), i.get('VolumeUUID') or '', fs,
                                   i.get('MountPoint') or None, i.get('WritableVolume') is False and bool(i.get('MountPoint')), whole.get('DeviceNode'), len(parts) == 1))
        return found

    def mount(self, drive):
        return run('diskutil', 'mount', drive.key) is not None

    def unmount(self, drive):
        return run('diskutil', 'unmount', drive.key) is not None

class Windows:
    REMOVABLE, LOCK, DISMOUNT = 2, 0x90018, 0x90020

    def __init__(self):
        import ctypes
        self.c, self.k = ctypes, ctypes.WinDLL('kernel32', use_last_error=True)
        self.k.CreateFileW.restype = ctypes.c_void_p

    def drives(self):
        c, out, bits = self.c, [], self.k.GetLogicalDrives()
        old = c.c_uint32(); self.k.SetThreadErrorMode(1, c.byref(old))          # no box "there is no disk in the drive"
        for k in range(26):
            root = chr(65 + k) + ':\\'
            if not bits >> k & 1 or self.k.GetDriveTypeW(root) != self.REMOVABLE: continue
            label, fs, serial, flags = c.create_unicode_buffer(261), c.create_unicode_buffer(261), c.c_uint32(), c.c_uint32()
            if not self.k.GetVolumeInformationW(root, label, 261, c.byref(serial), None, c.byref(flags), fs, 261): continue
            size = c.c_uint64()
            if not self.k.GetDiskFreeSpaceExW(root, None, c.byref(size), None) or size.value > LIMIT: continue
            out.append(Drive(root, 'USB/SD', label.value, size.value, f'{serial.value:08X}', fs.value.upper(), root, bool(flags.value & 0x80000)))
        return out

    def mount(self, drive):
        return os.path.isdir(drive.root)                # Windows mounts again at the first look

    def unmount(self, drive):
        """Writes everything out and dismounts the volume. The reader keeps its power."""
        c, k = self.c, self.k
        handle = k.CreateFileW('\\\\.\\' + drive.root[:2], c.c_uint32(0xc0000000), 3, None, 3, 0, None)
        if handle in (None, c.c_void_p(-1).value): return False
        handle, n, good = c.c_void_p(handle), c.c_uint32(), False
        try:
            k.FlushFileBuffers(handle)
            for _ in range(20):
                if k.DeviceIoControl(handle, self.LOCK, None, 0, None, 0, c.byref(n), None):
                    good = bool(k.DeviceIoControl(handle, self.DISMOUNT, None, 0, None, 0, c.byref(n), None)); break
                time.sleep(0.25)
        finally: k.CloseHandle(handle)
        return good

def system():
    return Windows() if sys.platform == 'win32' else Mac() if sys.platform == 'darwin' else Linux()
