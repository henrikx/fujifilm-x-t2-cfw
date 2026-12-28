"""One guide at a time for each folder: two could write to the same card, behind the back of each other.
The lock is the system's own, so it goes when the process does, however it ends. The file also has the address of the page, for a second start."""
import errno, os, stat
try: import fcntl
except ImportError: fcntl = None; import msvcrt
FAR = 1 << 20                                   # Windows: a locked part of a file can't be read, so what is locked is far behind the text

class Alone:
    def __init__(self, folder): self.path, self.fd = os.path.join(folder, 'running'), None
    def take(self):
        """None when this is the only one, and it stays so while this process runs. Else the address of the one that runs, '' if it has none."""
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0), 0o600)
        except OSError: return None             # the folder can't be written to: the guide says so itself
        try:
            if fcntl: fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            else: os.lseek(self.fd, FAR, os.SEEK_SET); msvcrt.locking(self.fd, msvcrt.LK_NBLCK, 1)
        except OSError as e:
            if e.errno not in (errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK, errno.EDEADLK): return None           # a file system without locks
            os.lseek(self.fd, 0, os.SEEK_SET); said = os.read(self.fd, 500).decode('ascii', 'replace').strip(); os.close(self.fd); self.fd = None
            return said if said.startswith('http://127.0.0.1:') else ''
        try: os.ftruncate(self.fd, 0); fcntl and os.fchmod(self.fd, 0o600)
        except OSError: pass
        return None
    def say(self, address):
        """Whoever has the address can answer in the place of the user: it is only written where nobody else can read it."""
        if self.fd is not None and private(self.fd): os.lseek(self.fd, 0, os.SEEK_SET); os.write(self.fd, address.encode())

def private(fd):
    """Whether only this user can read the open file. Windows has no such mode: there it is as private as the folder."""
    s = os.fstat(fd); return os.name == 'nt' or not s.st_mode & (stat.S_IRWXG | stat.S_IRWXO) and s.st_uid == os.getuid()
