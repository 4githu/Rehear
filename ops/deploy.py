"""Mac home deployment with staging gate on rehear.chobab.app and production on rehear.kr.

Only successful push CI on the current main can deploy.
- poll: builds new main and deploys it to staging (rehear.chobab.app) with isolated staging data.
- promote: promotes staging to production (rehear.kr) and stops staging to save resources.
- stop-staging: stops staging (and optionally rejects the revision) to save resources.
- rollback: rolls production back to the previous release.
"""
from __future__ import annotations
import argparse, contextlib, fcntl, hashlib, json, os, plistlib, re, shutil
import socket, sqlite3, subprocess, tarfile, tempfile, time, urllib.request
from pathlib import Path

SHA = re.compile(r'[0-9a-f]{40}')
PREFIXES = ('/odi/db', '/odi/files', '/odi/coaching', '/odi/xreal_rehear')
GATE_PORT = 5189


class Deferred(RuntimeError):
    pass


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    temp.chmod(0o600)
    os.replace(temp, path)


def clean_env(cfg):
    env = {k: os.environ[k] for k in ('HOME', 'LANG', 'TMPDIR') if k in os.environ}
    env['PATH'] = str(Path(cfg['node']).parent) + ':/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin'
    return env


def run(args, *, cwd=None, env=None, log=None, check=True):
    result = subprocess.run([str(a) for a in args], cwd=cwd, env=env,
                            stdout=log or subprocess.PIPE, stderr=log or subprocess.PIPE)
    if check and result.returncode:
        raise RuntimeError('Command failed: ' + Path(str(args[0])).name + ' (see local build/service log)')
    return result


def ci_passed(runs, sha, repo):
    return any(r.get('head_sha') == sha and r.get('head_branch') == 'main'
               and r.get('event') == 'push' and r.get('conclusion') == 'success'
               and r.get('name') == 'Isolated validation'
               and r.get('repository', {}).get('full_name') == repo for r in runs)


def gh(cfg, endpoint):
    result = run([cfg['gh'], 'api', endpoint], env=clean_env(cfg))
    return json.loads(result.stdout)


def checked_main(cfg):
    sha = gh(cfg, f"repos/{cfg['repo']}/git/ref/heads/main")['object']['sha']
    if not SHA.fullmatch(sha):
        raise RuntimeError('Invalid main revision')
    runs = gh(cfg, f"repos/{cfg['repo']}/actions/runs?branch=main&event=push&per_page=40")['workflow_runs']
    if not ci_passed(runs, sha, cfg['repo']):
        raise Deferred('Current main is waiting for successful CI')
    return sha


def commit_summary(cfg, sha):
    try:
        data = gh(cfg, f"repos/{cfg['repo']}/commits/{sha}")
        msg = (data.get('commit', {}).get('message') or '').splitlines()[0]
        author = data.get('commit', {}).get('author', {}).get('name') or ''
        date = data.get('commit', {}).get('author', {}).get('date') or ''
        return {'message': msg, 'author': author, 'date': date}
    except Exception:
        return {}


def request(url, *, host=None, timeout=10):
    headers = {'Host': host} if host else {}
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as response:
        return response.status, response.read()


def wait_http(url, *, host=None, timeout=40):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            return request(url, host=host, timeout=2)
        except (OSError, TimeoutError):
            time.sleep(.2)
    raise RuntimeError('Local service did not become healthy')


def extract_release(archive, destination):
    destination = Path(destination)
    with tarfile.open(archive, 'r:gz') as tar:
        names = tar.getnames()
        roots = {n.split('/')[0] for n in names}
        if len(roots) != 1:
            raise RuntimeError('Unexpected source archive layout')
        with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
            tar.extractall(temp, filter='data')
            source = Path(temp) / roots.pop()
            if not (source / 'backend/main.py').is_file() or not (source / 'frontend/package-lock.json').is_file():
                raise RuntimeError('Archive does not contain Rehear')
            os.replace(source, destination)


def build_environment(cfg, release):
    env = clean_env(cfg)
    frontend = json.loads((Path(cfg['home']) / 'frontend.json').read_text())
    env.update({k: v for k, v in frontend.items() if k.startswith(('PUBLIC_', 'VITE_'))})
    env.update(BUILD_TARGET='node', DATABASE_URL=str(Path(release) / 'build-only.db'))
    return env


def prepare(cfg, sha):
    home = Path(cfg['home'])
    release = home / 'releases' / sha
    marker = release / '.prepared.json'
    if marker.is_file():
        return json.loads(marker.read_text())
    if release.exists():
        if not SHA.fullmatch(release.name) or release.is_symlink():
            raise RuntimeError('Invalid release directory')
        shutil.rmtree(release)
    release.parent.mkdir(exist_ok=True)
    archive = home / 'source.tar.gz'
    with archive.open('wb') as output:
        run([cfg['gh'], 'api', f"repos/{cfg['repo']}/tarball/{sha}"], env=clean_env(cfg), log=output)
    extract_release(archive, release)
    archive.unlink()
    if any(p.name != '.env.example' for folder in ('frontend', 'backend') for p in (release / folder).glob('.env*')):
        raise RuntimeError('Source must not contain runtime environment files')
    with (release / 'build.log').open('w') as log:
        env = build_environment(cfg, release)
        run([cfg['npm'], 'ci'], cwd=release / 'frontend', env=env, log=log)
        run([cfg['npm'], 'run', 'build'], cwd=release / 'frontend', env=env, log=log)
        digest = hashlib.sha256()
        for file in sorted((release / 'backend').glob('requirements*.txt')):
            digest.update(file.name.encode()); digest.update(file.read_bytes())
        venv = home / 'environments' / digest.hexdigest()[:24]
        if not (venv / '.ready').is_file():
            venv.parent.mkdir(exist_ok=True)
            run([cfg['base_python'], '-m', 'venv', venv], env=clean_env(cfg), log=log)
            run([venv / 'bin/python', '-m', 'pip', 'install', '-r', release / 'backend/requirements.txt'],
                env=clean_env(cfg), log=log)
            (venv / '.ready').touch()
        if not (release / 'frontend/build-node/index.js').is_file():
            raise RuntimeError('Node build missing')
    result = {'sha': sha, 'path': str(release), 'python': str(venv / 'bin/python')}
    atomic_json(marker, result)
    return result


def service_name(role, slot=None):
    return 'app.rehear.' + role + ('.' + slot if slot else '')


def stop(label, *, remove_plist=False):
    target = f'gui/{os.getuid()}/{label}'
    if run(['/bin/launchctl', 'print', target], check=False).returncode == 0:
        run(['/bin/launchctl', 'bootout', target], check=False)
    if remove_plist:
        plist = Path.home() / 'Library/LaunchAgents' / (label + '.plist')
        if plist.exists():
            plist.unlink()


def wait_closed(port, timeout=90):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=.3):
                pass
        except OSError:
            return
        time.sleep(.2)
    raise RuntimeError('Previous backend has not drained')


def start_plist(path):
    run(['/bin/launchctl', 'bootstrap', f'gui/{os.getuid()}', path])


def install_plist(cfg, label, arguments, *, interval=None):
    home = Path(cfg['home'])
    path = Path.home() / 'Library/LaunchAgents' / (label + '.plist')
    data = {'Label': label, 'ProgramArguments': [str(a) for a in arguments],
            'WorkingDirectory': str(home), 'RunAtLoad': True,
            'StandardOutPath': str(home / 'logs' / (label + '.log')),
            'StandardErrorPath': str(home / 'logs' / (label + '.error.log')),
            'EnvironmentVariables': {'PATH': clean_env(cfg)['PATH']}}
    if interval:
        data['StartInterval'] = interval
    else:
        data.update(KeepAlive=True, ThrottleInterval=5)
    stop(label)
    path.write_bytes(plistlib.dumps(data)); path.chmod(0o600)
    start_plist(path)


def caddy_text(cfg, active, maintenance=False, staging=None):
    sha = active['sha'] if active else 'legacy'
    backend = active['backend_port'] if active else 8000
    frontend = active['frontend_port'] if active else 5173
    paths = ' '.join(p + ' ' + p + '/*' for p in PREFIXES)
    api = ('respond "Rehear is updating; retry shortly" 503' if maintenance
           else f'reverse_proxy 127.0.0.1:{backend} {{\n            header_up X-Forwarded-Proto https\n            header_up X-Sushi-Proto https\n        }}')

    def _has_independent_auth(slot_info) -> bool:
        if not slot_info or not slot_info.get('path'):
            return True
        return (Path(slot_info['path']) / 'backend/auth/google_oauth.py').is_file()

    if staging:
        st_sha = staging['sha']
        st_backend = staging['backend_port']
        st_frontend = staging['frontend_port']
        st_auth_port = st_backend if _has_independent_auth(staging) else 8000
        staging_block = f'''    @staging host rehear.chobab.app
    handle @staging {{
        header X-Rehear-Revision "{st_sha}"
        header X-Rehear-Env "staging"
        @st_approve path /approve /approve/*
        handle @st_approve {{
            reverse_proxy 127.0.0.1:{GATE_PORT}
        }}
        @st_private path /_ops /_ops/*
        handle @st_private {{
            respond "Not found" 404
        }}
        handle /_rehear/deployment {{
            header Content-Type application/json
            header Cache-Control no-store
            respond `{{"revision":"{st_sha}","mode":"staging"}}` 200
        }}
        @st_odi path {paths}
        handle @st_odi {{
            reverse_proxy 127.0.0.1:{st_backend} {{
                header_up X-Forwarded-Proto https
                header_up X-Sushi-Proto https
            }}
        }}
        @st_auth path /auth /auth/*
        handle @st_auth {{
            reverse_proxy 127.0.0.1:{st_auth_port} {{
                header_up X-Forwarded-Proto https
                header_up X-Sushi-Proto https
            }}
        }}
        @st_legacy_misc path /api /api/* /pronunciation /pronunciation/*
        handle @st_legacy_misc {{
            reverse_proxy 127.0.0.1:8000 {{
                header_up X-Forwarded-Proto https
                header_up X-Sushi-Proto https
            }}
        }}
        @st_docs path /openapi.json /docs /docs/* /redoc
        handle @st_docs {{
            reverse_proxy 127.0.0.1:{st_backend}
        }}
        handle {{
            reverse_proxy 127.0.0.1:{st_frontend} {{
                header_up X-Forwarded-Proto https
                header_up X-Sushi-Proto https
            }}
        }}
    }}'''
    else:
        staging_block = f'''    @staging host rehear.chobab.app
    handle @staging {{
        header X-Rehear-Env "staging-idle"
        handle /_rehear/deployment {{
            header Content-Type application/json
            header Cache-Control no-store
            respond `{{"revision":null,"mode":"idle"}}` 200
        }}
        handle {{
            reverse_proxy 127.0.0.1:{GATE_PORT}
        }}
    }}'''

    prod_auth = api if _has_independent_auth(active) else '''reverse_proxy 127.0.0.1:8000 {
            header_up X-Forwarded-Proto https
            header_up X-Sushi-Proto https
        }'''

    return f'''{{
    admin 127.0.0.1:2018
    auto_https off
}}
http://:5180 {{
    bind 127.0.0.1
{staging_block}
    header X-Rehear-Revision "{sha}"
    @private path /_ops /_ops/*
    handle @private {{
        respond "Not found" 404
    }}
    handle /_rehear/deployment {{
        header Content-Type application/json
        header Cache-Control no-store
        respond `{{"revision":"{sha}"}}` 200
    }}
    @odi path {paths}
    handle @odi {{
        {api}
    }}
    @auth path /auth /auth/*
    handle @auth {{
        {prod_auth}
    }}
    @legacy_misc path /api /api/* /pronunciation /pronunciation/*
    handle @legacy_misc {{
        reverse_proxy 127.0.0.1:8000 {{
            header_up X-Forwarded-Proto https
            header_up X-Sushi-Proto https
        }}
    }}
    @docs path /openapi.json /docs /docs/* /redoc
    handle @docs {{
        reverse_proxy 127.0.0.1:{backend}
    }}
    @rehear host rehear.kr
    handle @rehear {{
        reverse_proxy 127.0.0.1:{frontend} {{
            header_up X-Forwarded-Proto https
            header_up X-Sushi-Proto https
        }}
    }}
    handle {{
        reverse_proxy 127.0.0.1:5173
    }}
}}
'''


def proxy(cfg, active, maintenance=False, staging=None):
    home = Path(cfg['home'])
    new = home / 'Caddyfile.next'
    new.write_text(caddy_text(cfg, active, maintenance, staging=staging))
    run([cfg['caddy'], 'validate', '--config', new, '--adapter', 'caddyfile'])
    os.replace(new, home / 'Caddyfile')
    if run(['/bin/launchctl', 'print', f'gui/{os.getuid()}/app.rehear.ingress'], check=False).returncode:
        install_plist(cfg, 'app.rehear.ingress', [cfg['caddy'], 'run', '--config', home / 'Caddyfile', '--adapter', 'caddyfile'])
        wait_http('http://127.0.0.1:5180/_rehear/deployment', host='rehear.kr')
    else:
        run([cfg['caddy'], 'reload', '--address', '127.0.0.1:2018', '--config', home / 'Caddyfile', '--adapter', 'caddyfile'])


def prepare_staging_data(cfg):
    home = Path(cfg['home'])
    prod = home / 'data'
    staging = home / 'staging-data'
    if staging.exists():
        shutil.rmtree(staging)
    (staging / 'db').mkdir(parents=True, mode=0o755)
    (staging / 'storage').mkdir(parents=True, mode=0o755)
    with sqlite3.connect(f"file:{prod / 'db/odi.db'}?mode=ro", uri=True) as src, sqlite3.connect(staging / 'db/odi.db') as dst:
        src.backup(dst)
    media_src = prod / 'storage/odi'
    media_dst = staging / 'storage/odi'
    if media_src.exists():
        # APFS copy-on-write clone on macOS: instant and zero extra disk until modified.
        res = run(['/bin/cp', '-cR', str(media_src), str(media_dst)], check=False)
        if res.returncode != 0:
            shutil.copytree(media_src, media_dst)
    else:
        media_dst.mkdir(parents=True, exist_ok=True)
    sec_src = prod / 'operator-secrets'
    sec_dst = staging / 'operator-secrets'
    if sec_src.is_dir():
        sec_dst.mkdir(mode=0o700, exist_ok=True)
        for fname in ('access.json', 'providers.json'):
            f = sec_src / fname
            if f.is_file():
                shutil.copy2(f, sec_dst / fname)
                os.chmod(sec_dst / fname, 0o600)
    return staging


def cleanup_staging_data(cfg):
    staging = Path(cfg['home']) / 'staging-data'
    if staging.exists():
        shutil.rmtree(staging, ignore_errors=True)


def _backend_pg_dsn(cfg) -> str | None:
    p = Path(cfg['home']) / 'backend.json'
    if not p.is_file():
        return None
    try:
        data = json.loads(p.read_text())
        dsn = data.get('REHEAR_DATABASE_URL') or ''
        return dsn if isinstance(dsn, str) and dsn.startswith(('postgresql://', 'postgres://')) else None
    except Exception:
        return None


def _pg_bin(name: str) -> str:
    for candidate in (f'/opt/homebrew/opt/postgresql@17/bin/{name}', f'/opt/homebrew/bin/{name}', f'/usr/local/bin/{name}'):
        if Path(candidate).is_file():
            return candidate
    return name


def prepare_staging_pg(cfg, prod_dsn: str) -> str:
    staging_dsn = 'postgresql:///rehear_staging'
    env = clean_env(cfg)
    run([_pg_bin('dropdb'), '--if-exists', '--force', 'rehear_staging'], env=env, check=False)
    run([_pg_bin('createdb'), 'rehear_staging'], env=env)
    dump = subprocess.run([_pg_bin('pg_dump'), '--no-owner', '--no-acl', prod_dsn], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if dump.returncode != 0:
        raise RuntimeError('pg_dump for staging failed')
    restore = subprocess.run([_pg_bin('psql'), '-v', 'ON_ERROR_STOP=1', staging_dsn], input=dump.stdout, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if restore.returncode != 0:
        raise RuntimeError('psql restore for staging failed')
    return staging_dsn


def data_snapshot(cfg, label, *, source=None):
    home = Path(cfg['home'])
    source = Path(source) if source else home / 'data'
    db_source = Path(cfg['legacy_backend']) / 'odi/db/odi.db' if source == Path(cfg['legacy_backend']) else source / 'db/odi.db'
    target = home / 'backups' / (time.strftime('%Y%m%d-%H%M%S') + '-' + str(time.time_ns())[-6:] + '-' + label)
    target.mkdir(parents=True, mode=0o700)
    pg_dsn = _backend_pg_dsn(cfg)
    if pg_dsn:
        with (target / 'odi.pg.sql').open('wb') as out:
            run([_pg_bin('pg_dump'), '--no-owner', '--no-acl', pg_dsn], env=clean_env(cfg), log=out)
    if db_source.is_file():
        with sqlite3.connect(f'file:{db_source}?mode=ro', uri=True) as src, sqlite3.connect(target / 'odi.db') as dst:
            src.backup(dst)
            if dst.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or dst.execute('PRAGMA foreign_key_check').fetchall():
                raise RuntimeError('Database integrity verification failed')
    media = source / 'storage/odi'
    if any(p.is_symlink() for p in media.rglob('*')):
        raise RuntimeError('Media contains symlinks; inspect before snapshot')
    shutil.copytree(media, target / 'storage/odi')
    def hashes(folder):
        return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in folder.rglob('*') if p.is_file()}
    before, after = hashes(media), hashes(target / 'storage/odi')
    if before != after:
        raise RuntimeError('Media snapshot did not verify')
    atomic_json(target / 'verification.json', {'media_files': len(before), 'integrity': 'ok', 'foreign_key_violations': 0})
    return target


def read_state(home):
    path = Path(home) / 'state.json'
    state = json.loads(path.read_text()) if path.is_file() else {'active': None, 'previous': None, 'staging': None, 'rejected': []}
    state.setdefault('staging', None)
    state.setdefault('rejected', [])
    return state


def check_idle(active):
    if active:
        _, body = request(f"http://127.0.0.1:{active['backend_port']}/_ops/health")
        h = json.loads(body)
        if h['active_sessions'] or h['active_jobs']:
            raise Deferred('Active Rehear presentation or analysis; keeping current release')


def launch_release(cfg, release, slot, *, data_root=None, origin='https://rehear.kr', mode='production', database_url=None):
    home = Path(cfg['home'])
    active = {**release, 'slot': slot, 'backend_port': 8181 if slot == 'a' else 8182,
              'frontend_port': 5181 if slot == 'a' else 5182,
              'data_root': str(data_root or (home / 'data')),
              'origin': origin, 'mode': mode}
    if database_url:
        active['database_url'] = database_url
    atomic_json(home / f'slot-{slot}.json', active)
    for role in ('backend', 'frontend'):
        install_plist(cfg, service_name(role, slot), [cfg['base_python'], home / 'bin/runtime.py', role, slot, home / 'config.json'])
    _, body = wait_http(f"http://127.0.0.1:{active['backend_port']}/_ops/health", timeout=60)
    if json.loads(body)['revision'] != release['sha']:
        raise RuntimeError('Backend revision mismatch')
    wait_http(f"http://127.0.0.1:{active['frontend_port']}/", timeout=60)
    return active


def stop_release(active):
    if active:
        for role in ('backend', 'frontend'):
            stop(service_name(role, active['slot']), remove_plist=True)
        if active.get('backend_port'):
            wait_closed(active['backend_port'])


def smoke(cfg, active, *, host='rehear.kr'):
    _, body = request('http://127.0.0.1:5180/_rehear/deployment', host=host)
    if json.loads(body)['revision'] != active['sha']:
        raise RuntimeError('Ingress revision mismatch')
    status, body = request('http://127.0.0.1:5180/', host=host)
    if status != 200 or b'<html' not in body.lower():
        raise RuntimeError('Frontend smoke failed')
    status, body = request('http://127.0.0.1:5180/odi/db/health', host=host)
    if status != 200 or json.loads(body).get('status') != 'ok':
        raise RuntimeError('ODI smoke failed')


def prune_generated_artifacts(cfg):
    """Bound generated release/snapshot storage; preserve active, previous, staging and initial data."""
    home = Path(cfg['home']); state = read_state(home)
    protected = {r['sha'] for r in (state.get('active'), state.get('previous'), state.get('staging')) if r}
    releases = sorted((p for p in (home / 'releases').iterdir()
                       if p.is_dir() and not p.is_symlink() and SHA.fullmatch(p.name)),
                      key=lambda p: p.stat().st_mtime, reverse=True)
    keep = protected | {p.name for p in releases[:1]}
    for release in releases:
        if release.name not in keep:
            shutil.rmtree(release)
    backups = sorted((p for p in (home / 'backups').iterdir()
                      if p.is_dir() and not p.is_symlink()
                      and re.fullmatch(r'[0-9]{8}-[0-9]{6}-[0-9]{6}-[0-9a-f]{10}', p.name)),
                     key=lambda p: p.stat().st_mtime, reverse=True)
    for backup in backups[3:]:
        shutil.rmtree(backup)


def stage(cfg, release):
    home = Path(cfg['home']); state = read_state(home)
    old_active = state['active']
    old_staging = state.get('staging')
    slot = 'b' if old_active and old_active['slot'] == 'a' else 'a'
    if old_staging:
        stop_release(old_staging)
    staging_data = prepare_staging_data(cfg)
    prod_pg = _backend_pg_dsn(cfg)
    staging_pg = prepare_staging_pg(cfg, prod_pg) if prod_pg else None
    staged = None
    try:
        staged = launch_release(cfg, release, slot, data_root=staging_data,
                                origin='https://rehear.chobab.app', mode='staging',
                                database_url=staging_pg)
        staged['commit'] = commit_summary(cfg, release['sha'])
        staged['staged_at'] = time.time()
        proxy(cfg, old_active, staging=staged)
        smoke(cfg, staged, host='rehear.chobab.app')
    except BaseException:
        stop_release(staged or {'slot': slot, 'backend_port': 8181 if slot == 'a' else 8182})
        proxy(cfg, old_active, staging=None)
        cleanup_staging_data(cfg)
        raise
    state['staging'] = staged
    atomic_json(home / 'state.json', state)
    atomic_json(home / 'last-result.json', {'status': 'staged', 'sha': staged['sha'], 'at': time.time()})
    print('STAGED', staged['sha'], flush=True)
    return staged


def stop_staging(cfg, *, reject=False):
    home = Path(cfg['home']); state = read_state(home)
    staged = state.get('staging')
    if staged:
        stop_release(staged)
        if reject:
            rejected = set(state.get('rejected', []))
            rejected.add(staged['sha'])
            state['rejected'] = sorted(rejected)
    cleanup_staging_data(cfg)
    state['staging'] = None
    proxy(cfg, state.get('active'), staging=None)
    atomic_json(home / 'state.json', state)
    atomic_json(home / 'last-result.json', {'status': 'staging_stopped', 'at': time.time()})
    print('STAGING_STOPPED', flush=True)


def activate(cfg, release, *, rollback=False):
    home = Path(cfg['home']); state = read_state(home); old = state['active']
    if state.get('staging'):
        stop_release(state['staging'])
        cleanup_staging_data(cfg)
    check_idle(old)
    proxy(cfg, old, maintenance=True, staging=None)
    try:
        time.sleep(.25)
        check_idle(old)
    except BaseException:
        proxy(cfg, old, staging=None); raise
    new = None
    slot = 'b' if old and old['slot'] == 'a' else 'a'
    try:
        stop_release(old)
        data_snapshot(cfg, release['sha'][:10])
        new = launch_release(cfg, release, slot)
        new['commit'] = commit_summary(cfg, release['sha'])
        new['deployed_at'] = time.time()
        proxy(cfg, new, staging=None)
        smoke(cfg, new, host='rehear.kr')
    except BaseException:
        stop_release(new or {'slot': slot, 'backend_port': 8181 if slot == 'a' else 8182})
        if old:
            restored = launch_release(cfg, old, old['slot'])
            proxy(cfg, restored, staging=None)
        raise
    rejected = set(state.get('rejected', []))
    if rollback and old:
        rejected.add(old['sha'])
    else:
        rejected.discard(new['sha'])
    atomic_json(home / 'state.json', {'active': new, 'previous': old, 'staging': None, 'rejected': sorted(rejected)})
    for name in ('deploy.py', 'runtime.py', 'staging_gate.py'):
        source = Path(new['path']) / 'ops' / name
        if source.is_file():
            target = home / 'bin' / name
            shutil.copy2(source, target.with_suffix('.next'))
            os.replace(target.with_suffix('.next'), target)
    atomic_json(home / 'last-result.json', {'status': 'deployed', 'sha': new['sha'], 'at': time.time()})
    try:
        prune_generated_artifacts(cfg)
    except OSError:
        print('Generated storage cleanup deferred', flush=True)
    print('DEPLOYED', new['sha'], flush=True)
    return new


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    parser.add_argument('action', choices=['prepare', 'stage', 'promote', 'stop-staging', 'deploy', 'poll', 'rollback', 'status'])
    parser.add_argument('--retry', action='store_true')
    parser.add_argument('--reject', action='store_true')
    args = parser.parse_args(); cfg = json.loads(Path(args.config).read_text()); home = Path(cfg['home'])
    with (home / 'deploy.lock').open('a') as lock:
        lock_flags = fcntl.LOCK_EX | fcntl.LOCK_NB if args.action == 'poll' else fcntl.LOCK_EX
        try:
            fcntl.flock(lock, lock_flags)
        except BlockingIOError:
            return
        state = read_state(home)
        try:
            if args.action == 'status':
                print(json.dumps(state)); return
            if args.action == 'stop-staging':
                stop_staging(cfg, reject=args.reject); return
            if args.action == 'promote':
                staged = state.get('staging')
                if not staged:
                    raise RuntimeError('No staging release waiting for promotion')
                release = {'sha': staged['sha'], 'path': staged['path'], 'python': staged['python']}
                activate(cfg, release); return
            if args.action == 'rollback':
                if not state['previous']:
                    raise RuntimeError('No previous independent release')
                activate(cfg, state['previous'], rollback=True); return
            if args.action == 'poll' and not (home / 'enabled').is_file():
                return
            sha = checked_main(cfg)
            if args.action == 'prepare':
                print('PREPARED', prepare(cfg, sha)['sha']); return
            if state['active'] and state['active']['sha'] == sha:
                return
            if args.action in ('poll', 'stage') and state.get('staging') and state['staging']['sha'] == sha:
                return
            if sha in state.get('rejected', []) and not args.retry:
                raise Deferred('Main revision previously rejected/rolled back; waiting for a new main')
            if not state['active']:
                raise Deferred('Initial data cutover must be completed by the operator first')
            release = prepare(cfg, sha)
            if checked_main(cfg) != sha:
                raise Deferred('Main changed while building; next poll will build the new revision')
            if args.action in ('poll', 'stage'):
                stage(cfg, release)
            else:
                activate(cfg, release)
        except Deferred as exc:
            atomic_json(home / 'last-result.json', {'status': 'deferred', 'reason': str(exc), 'at': time.time()})
            print('DEFERRED', str(exc), flush=True)
        except BaseException as exc:
            atomic_json(home / 'last-result.json', {'status': 'failed', 'error_type': type(exc).__name__, 'at': time.time()})
            raise


if __name__ == '__main__':
    main()
