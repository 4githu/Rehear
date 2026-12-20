import importlib.util
import os
import stat
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from odi.operator_guard import derive, password_record


def test_operator_access_initialization_is_write_once_and_uses_existing_guard(tmp_path, monkeypatch):
    script = Path(__file__).resolve().parents[2] / 'ops' / 'operator_access.py'
    spec = importlib.util.spec_from_file_location('operator_access_init', script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setenv('REHEAR_DATA_ROOT', str(tmp_path))
    assert module.initialize_operator_access(tmp_path, 'synthetic-operator-password')
    destination = tmp_path / 'operator-secrets' / 'access.json'
    original = destination.read_bytes()
    assert b'synthetic-operator-password' not in original
    salt, digest = password_record()
    assert derive('synthetic-operator-password', salt) == digest
    assert not module.initialize_operator_access(tmp_path, 'different-test-password')
    assert destination.read_bytes() == original
    if os.name == 'posix':
        assert stat.S_IMODE(destination.stat().st_mode) == 0o600
        assert stat.S_IMODE(destination.parent.stat().st_mode) == 0o700

    other_root = tmp_path / 'concurrent'
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda password: module.initialize_operator_access(other_root, password), ['first-password', 'second-password']))
    assert sorted(results) == [False, True]
    monkeypatch.setenv('REHEAR_DATA_ROOT', str(other_root))
    salt, digest = password_record()
    assert derive('first-password' if results[0] else 'second-password', salt) == digest
