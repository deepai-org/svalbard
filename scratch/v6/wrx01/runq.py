"""Small-sim queue (A-sim v6): at most NMAX of our own jobs at once (each ngspice in docker --memory 6g),
start only when available memory >= 60 GB.  Queue file: one shell command per line, run from its line's cwd prefix
'<dir>|<command>'.  Lines are consumed from the top; append lines to add work.  Log: runq.log."""
import subprocess, time, sys
from pathlib import Path
H = Path(__file__).resolve().parent
Q = H / 'queue.txt'
NMAX = int(sys.argv[1]) if len(sys.argv) > 1 else 4
running = []
log = open(H / 'runq.log', 'a')


def avail_gb():
    for l in open('/proc/meminfo'):
        if l.startswith('MemAvailable'):
            return int(l.split()[1]) / 1048576
    return 0


while True:
    running = [p for p in running if p[0].poll() is None]
    lines = [l for l in Q.read_text().splitlines() if l.strip()] if Q.exists() else []
    if not lines and not running:
        break
    if lines and len(running) < NMAX and avail_gb() >= 60:
        d, cmd = lines[0].split('|', 1)
        Q.write_text('\n'.join(lines[1:]) + ('\n' if lines[1:] else ''))
        p = subprocess.Popen(cmd, shell=True, cwd=d)
        running.append((p, cmd))
        log.write(f"{time.strftime('%H:%M:%S')} start pid {p.pid}: {cmd}\n"); log.flush()
        continue
    time.sleep(20)
log.write(f"{time.strftime('%H:%M:%S')} queue empty\n")
