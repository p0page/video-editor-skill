"""Account for private scratch files. Only named, regenerable outputs can be removed."""
import argparse
from contextlib import contextmanager, nullcontext
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import time

ROOT = Path.home() / 'Library/Caches/video-editor'
LEGACY = ROOT.with_name('chatcut-native-video')
SUPPORT = Path.home() / 'Library/Application Support/video-editor'
CACHE_DIR = LEGACY if LEGACY.is_dir() and (not ROOT.exists() or (LEGACY/'projects').is_dir()) else ROOT
PROXY_PRIORITY = 3 * 86400
SCRATCH_TTL = 30 * 86400
LEASE = 3600
PROXY = re.compile(r'v2-[0-9a-f]{64}-[0-9]+\.mp4')
OUTPUT = re.compile(
    r'index\.json|overview\.json|joins\.json|baseline\.json|'
    r'(?:overview|joins|gaps)-[0-9a-f]{24}\.jpg|(?:audio|rms20)-v2-[0-9a-f]{64}\.json|'
    r'[0-9a-f]{64}/(?:survey\.json|page-[0-9]{5,}\.jpg|\.lock)')


def regular(path):
    try:
        s = path.lstat()
        return stat.S_ISREG(s.st_mode) and s.st_nlink == 1
    except FileNotFoundError:
        return False


def children(folder):
    if folder.is_dir() and not folder.is_symlink():
        yield from folder.iterdir()


def files(folder):
    for path in children(folder):
        if regular(path):
            yield path
        elif path.is_dir() and not path.is_symlink() and not path.name.endswith('.fcpbundle'):
            yield from files(path)


def size(paths):
    return sum(p.stat().st_size for p in paths)


def project_path(name):
    if not isinstance(name, str) or not name.strip() or len(name) > 256 or not name.isprintable():
        raise ValueError('Expected a short, non-empty project ID')
    return CACHE_DIR/'projects'/hashlib.sha256(name.encode()).hexdigest()[:24]


def projects():
    if CACHE_DIR.is_symlink():
        return
    for folder in children(CACHE_DIR/'projects'):
        marker = folder/'.project'
        if folder.is_symlink() or not folder.is_dir() or not regular(marker):
            continue
        try:
            name = marker.read_text()
            if folder == project_path(name):
                yield name, folder
        except (ValueError, FileNotFoundError):
            continue


def proxy_priority(last_used, now):
    """A project can improve eviction order without triggering eviction."""
    return last_used if now - last_used < PROXY_PRIORITY else 0


@contextmanager
def workspace(name, out=None):
    """Hold a shared lease during project jobs. Explicit output paths stay unmanaged."""
    if not name:
        if out is None:
            raise ValueError('Provide a project ID or output directory')
        yield out
        return
    folder = project_path(name)
    if any(p.is_symlink() for p in (CACHE_DIR, folder.parent, folder, folder/'.project')):
        raise ValueError('Unexpected link in workspace')
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    marker = folder/'.project'
    if marker.exists() and not regular(marker):
        raise ValueError('Invalid project marker')
    with marker.open('a+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX if not marker.stat().st_size else fcntl.LOCK_SH)
        if not marker.exists() or not os.path.samestat(marker.stat(),os.fstat(lock.fileno())):
            raise ValueError('Workspace changed, reopen the project')
        lock.seek(0)
        saved = lock.read()
        if not saved:
            lock.write(name)
            lock.flush()
        elif saved != name:
            raise ValueError('Incorrect workspace identity')
        os.utime(marker, None)
        fcntl.flock(lock, fcntl.LOCK_SH)
        # Opportunistic expiry, no background process. Never expire the active job.
        swept = folder.parent/'.swept'
        if not swept.is_symlink() and (not swept.exists() or time.time()-swept.stat().st_mtime > 86400):
            clean(stale=True, apply=True)
            swept.touch()
        yield folder


def resume(folder):
    """Protect a managed survey during subsequent reads. Ignore external output folders."""
    folder = folder.resolve()
    if folder.parent == (CACHE_DIR/'projects').resolve() and regular(folder/'.project'):
        name = (folder/'.project').read_text()
        if folder == project_path(name).resolve():
            return workspace(name)
    return nullcontext()


def claim(folder, proxies):
    """One small set per project. The caller holds the shared proxy pool lock."""
    ref = folder/'.proxies'
    if ref.is_symlink() or (ref.exists() and not regular(ref)):
        raise ValueError('Unexpected proxy reference link')
    known = references(folder)
    names = {p.name for p in proxies if PROXY.fullmatch(p.name)}
    if names - known:
        with ref.open('a') as stream:
            stream.writelines(n+'\n' for n in sorted(names-known))


def references(folder):
    ref = folder/'.proxies'
    if not regular(ref):
        return set()
    return {n for n in ref.read_text().splitlines() if PROXY.fullmatch(n)}


def pool(root):
    return {p.name:p for p in children(root) if PROXY.fullmatch(p.name) and regular(p)}


@contextmanager
def pool_lock(root):
    lockfile = root/'.video-editor.lock'
    if lockfile.is_symlink() or (lockfile.exists() and not regular(lockfile)):
        raise ValueError('Unexpected cache lock link')
    with lockfile.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


# Cache identities are independent of the model's viewing interval.
CACHE_LIMIT = 20 * 1024**3
MIN_FREE = 10 * 1024**3


def reserve_space(root, protected, reserve=0):
    """Caller holds the cache lock. Only remove files owned by this script."""
    root = root.resolve()
    protected = {p.resolve() for p in protected}
    now = time.time()
    items = []
    for entry in pool(root).values():
        st = entry.stat()
        items.append((st.st_mtime, st.st_size, entry))
    total = sum(size for _, size, _ in items)
    def enough():
        return total + reserve <= CACHE_LIMIT and shutil.disk_usage(root).free >= MIN_FREE + reserve

    if enough():
        return
    # Read memberships only under pressure. A shared part inherits its newest active owner.
    activity = {}
    if root == CACHE_DIR.resolve():
        for _, folder in projects():
            used = proxy_priority((folder/'.project').stat().st_mtime, now)
            if used:
                for name in references(folder):
                    activity[name] = max(activity.get(name, 0), used)
    def priority(item):
        touched, _, path = item
        return activity.get(path.name, 0), touched

    for touched, size, path in sorted(items, key=priority):
        if path in protected or now - touched < LEASE:
            continue
        path.unlink(missing_ok=True)
        total -= size
        if enough():
            return
    if reserve:
        raise ValueError("Insufficient cache space. Free disk space or retry after active reads finish.")


def inventory():
    now = time.time()
    report = dict(projects=[], proxy_pools=[], retained={})
    for root in (ROOT, LEGACY):
        proxies = pool(root)
        if root.is_dir() and not root.is_symlink():
            report['proxy_pools'].append(dict(path=str(root), files=len(proxies), bytes=size(proxies.values()),
                other_bytes=size(p for p in children(root) if regular(p) and p.name not in proxies)))
    proxies = pool(CACHE_DIR)
    for name, folder in projects():
        used = (folder/'.project').stat().st_mtime
        report['projects'].append(dict(project=name, path=str(folder), bytes=size(files(folder)),
            last_used=int(used), proxy_priority=bool(proxy_priority(used, now)),
            proxy_bytes=size(proxies[n] for n in references(folder) & proxies.keys())))
    for key in ('preferences','observations','audit-history'):
        report['retained'][key] = size(files(SUPPORT/key))
    return report


def clean(name=None, *, stale=False, proxies=False, apply=False):
    """Never use paths from project data for deletion. No recursive directory removal."""
    now = time.time()
    report = dict(apply=apply, files=0, bytes=0, busy=[], shared=0, leased=0)
    def remove(p):
        if not regular(p):
            return
        length = p.stat().st_size
        if apply:
            p.unlink()
        report['files'] += 1
        report['bytes'] += length

    def clear_projects(live):
        candidates = set()
        folders = dict(projects())
        if not stale:
            target = folders.pop(name, None)
            if target is None:
                return candidates
            # Release shared claims even when the file itself is still leased.
            keep = {n for folder in folders.values() for n in references(folder)}
            folders = {name: target}
        for key, folder in folders.items():
            marker = folder/'.project'
            if stale and now-marker.stat().st_mtime <= SCRATCH_TTL:
                continue
            with marker.open() as lease:
                try:
                    fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    report['busy'].append(key)
                    continue
                if stale and now-marker.stat().st_mtime <= SCRATCH_TTL:
                    continue
                refs = references(folder) & live.keys()
                if not stale:
                    report['shared'] = len(refs & keep)
                    candidates = refs - keep
                # Do not walk arbitrary directories or follow anything in a project manifest.
                for p in list(children(folder)):
                    if OUTPUT.fullmatch(p.name):
                        remove(p)
                    elif re.fullmatch('[0-9a-f]{64}',p.name) and p.is_dir() and not p.is_symlink():
                        for part in list(children(p)):
                            if OUTPUT.fullmatch(p.name+'/'+part.name):
                                remove(part)
                        if apply and not any(p.iterdir()):
                            p.rmdir()
                # Retain ownership after scratch expiry for reactivation and explicit cleanup.
                if stale and refs:
                    continue
                pending = {n for n in candidates if now-live[n].stat().st_mtime < LEASE}
                if pending:
                    if apply and pending != refs:
                        with tempfile.TemporaryDirectory(dir=folder) as tmp:
                            manifest = Path(tmp)/'.proxies'
                            manifest.write_text(''.join(n+'\n' for n in sorted(pending)))
                            os.replace(manifest,folder/'.proxies')
                    continue
                remove(folder/'.proxies')
                if apply and list(folder.iterdir()) == [marker]:
                    marker.unlink()
                    folder.rmdir()
        return candidates

    for root in (ROOT, LEGACY):
        if not root.is_dir() or root.is_symlink() or (root/'projects').is_symlink():
            continue
        if root != CACHE_DIR and not proxies:
            continue
        with pool_lock(root) if apply else nullcontext():
            live = pool(root)
            selected = live.keys() if proxies else clear_projects(live)
            for key in selected:
                age = now-live[key].stat().st_mtime
                if age < LEASE:
                    report['leased'] += 1
                else:
                    remove(live[key])
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest='action',required=True)
    status = cmd.add_parser('status')
    status.add_argument('--inspect', type=Path, help='Also measure an external folder, read-only')
    cmd.add_parser('path').add_argument('--project',required=True)
    purge = cmd.add_parser('clean')
    scope = purge.add_mutually_exclusive_group(required=True)
    scope.add_argument('--project')
    scope.add_argument('--proxies',action='store_true')
    scope.add_argument('--stale',action='store_true')
    purge.add_argument('--apply',action='store_true')
    args = parser.parse_args()
    try:
        if args.action == 'path':
            with workspace(args.project) as folder:
                print(folder.resolve())
        elif args.action == 'status':
            info = inventory()
            if args.inspect:
                if not args.inspect.is_dir() or args.inspect.is_symlink():
                    parser.error('Expected a regular directory')
                info['external_read_only'] = sorted(
                    [(p.name, p.stat().st_size if regular(p) else size(files(p)))
                     for p in children(args.inspect) if not p.is_symlink()],key=lambda r:-r[1])
            print(json.dumps(info,ensure_ascii=False,indent=2))
        else:
            print(json.dumps(clean(args.project,stale=args.stale,proxies=args.proxies,apply=args.apply)))
    except (OSError,ValueError) as e:
        sys.exit('storage: '+str(e))
