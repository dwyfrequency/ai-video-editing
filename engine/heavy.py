#!/usr/bin/env python3
"""heavy.py: keeps renders, encodes and transcriptions from taking the machine down.

One 4K encode can hold 4 GB, so a few started at once (easy to do with several agents) can run a laptop out of memory.
Every heavy script goes through here:

  1. one heavy job at a time on this machine, across every session and agent (a file lock; the rest wait their turn)
  2. it doesn't start while memory is already tight. macOS often says "warning" all day with many Chrome tabs open; then a job may
     start only with 40% free, in careful mode: 6 GB at most, and stopped under 20% free
  3. the job and its children together may use 40% of the RAM (HEAVY_MAX_GB to change), or it is stopped
  4. it is stopped if macOS reports critical memory pressure
  5. it runs at low priority so the machine stays usable

  heavy.py run -- <command ...>     run any command under these rules
  heavy.py status                   memory now, and which job holds the lock
In Python:  from heavy import guard; guard()   # first thing in main: restarts the script under `run`

Exit code 75 = stopped or refused for memory. Lower the load and run it again; don't bypass the guard.
"""
import fcntl, json, os, signal, subprocess, sys, time

HOME = os.path.expanduser("~/.cache/ai-editing")
LOCK = os.path.join(HOME, "heavy.lock")
MIN_FREE = 25        # % free needed to start
KILL_FREE = 8        # % free at which a running job is stopped
CAREFUL_FREE, CAREFUL_GB, CAREFUL_KILL = 40, 6.0, 20   # the same three limits while macOS reports "warning"
SHARE = 0.40         # of the RAM, for one job and all its children


def sysctl(k):
    try:
        return int(subprocess.run(["sysctl", "-n", k], capture_output=True, text=True).stdout)
    except Exception:
        return None                      # not a Mac: the lock and the size cap still work


def ram_gb():
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9


def memory():
    """(% free, pressure level: 1 normal, 2 warning, 4 critical)"""
    f, p = sysctl("kern.memorystatus_level"), sysctl("kern.memorystatus_vm_pressure_level")
    return (100 if f is None else f), (1 if p is None else p)


def tree(pid):
    """every descendant of pid (Chrome workers start their own process group, so go by parent), and their GB"""
    kids, rss = {}, {}
    for l in subprocess.run(["ps", "-axo", "pid=,ppid=,rss="], capture_output=True, text=True).stdout.splitlines():
        p, pp, r = map(int, l.split())
        kids.setdefault(pp, []).append(p); rss[p] = r
    out, todo = [], [pid]
    while todo:
        p = todo.pop()
        if p in rss:
            out.append(p)
        todo += kids.get(p, [])
    return out, sum(rss[p] for p in out) * 1024 / 1e9


def stop(pid):
    ps = tree(pid)[0]
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for p in ps:
            try:
                os.kill(p, sig)
            except OSError:
                pass
        time.sleep(1.0)


def say(m):
    print("heavy: " + m, file=sys.stderr, flush=True)


def run(cmd):
    if os.environ.get("HEAVY_HELD"):     # already inside a guarded job: its lock and limits cover this one
        return subprocess.call(cmd)
    os.makedirs(HOME, exist_ok=True)
    fh = open(LOCK, "a+")                # the system drops the lock when this process and the job have both ended
    told = False
    while True:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB); break
        except OSError:
            if not told:
                fh.seek(0); say("waiting, another heavy job is running: " + fh.read()[:200]); told = True
            time.sleep(2)
    t0 = time.time()
    while True:
        free, lvl = memory()
        careful = lvl == 2
        if lvl < 4 and free >= (CAREFUL_FREE if careful else MIN_FREE):
            break
        if time.time() - t0 > 600:
            say(f"not starting: only {free}% memory free after 10 min. Close some apps and run it again."); return 75
        if time.time() - t0 < 3:
            say(f"memory is tight ({free}% free), waiting for it to clear")
        time.sleep(3)
    cap = float(os.environ.get("HEAVY_MAX_GB") or ram_gb() * SHARE)
    floor = KILL_FREE
    if careful:
        cap, floor = min(cap, CAREFUL_GB), CAREFUL_KILL
        say(f"memory pressure is up ({free}% free): careful mode, {cap:.0f} GB at most")
    fh.seek(0); fh.truncate(); fh.write(json.dumps({"pid": os.getpid(), "since": time.strftime("%H:%M:%S"), "cmd": " ".join(cmd)[:160]})); fh.flush()
    p = subprocess.Popen(cmd, env={**os.environ, "HEAVY_HELD": "1"}, preexec_fn=lambda: os.nice(10), pass_fds=[fh.fileno()])

    def bye(sig, _):
        stop(p.pid); sys.exit(128 + sig)
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, bye)
    peak = 0.0
    while p.poll() is None:
        free, lvl = memory(); gb = tree(p.pid)[1]; peak = max(peak, gb)
        why = f"it used {gb:.1f} GB, the limit is {cap:.1f} GB" if gb > cap else \
              f"the machine is running out of memory ({free}% free)" if lvl >= 4 or free < floor else None
        if why:
            stop(p.pid); say("STOPPED: " + why + ". Nothing else was touched."); return 75
        try:
            p.wait(1.0)
        except subprocess.TimeoutExpired:
            pass
    fh.seek(0); fh.truncate()
    if os.environ.get("HEAVY_VERBOSE"):
        say(f"peak {peak:.1f} GB in {time.time() - t0:.0f} s")
    return p.returncode if p.returncode >= 0 else 128 - p.returncode


def guard():
    """Restart this script under run(), unless it is already inside a guarded job."""
    if not os.environ.get("HEAVY_HELD"):
        os.execv(sys.executable, [sys.executable, os.path.abspath(__file__), "run", "--", sys.executable, *sys.argv])


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["run"] and len(a) > 1:
        sys.exit(run(a[2:] if a[1] == "--" else a[1:]))
    elif a == ["status"]:
        free, lvl = memory(); j = open(LOCK).read() if os.path.exists(LOCK) else ""
        print(f"{free}% memory free, pressure {({1: 'normal', 2: 'warning', 4: 'critical'}).get(lvl, lvl)}, limit per job {ram_gb() * SHARE:.0f} GB, last/current job: {j or 'none'}")
    else:
        print(__doc__); sys.exit(1)
