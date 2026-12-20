"""Initialize the operator's additional password for an existing data directory."""
import argparse
import base64
import getpass
import json
import os
import secrets
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
from odi.operator_guard import derive


def initialize_operator_access(data_root: Path, password: str) -> bool:
    directory = data_root / 'operator-secrets'
    destination = directory / 'access.json'
    if destination.exists():
        return False
    if not 1 <= len(password) <= 256:
        raise ValueError('Password must contain 1 to 256 characters')
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    salt = secrets.token_bytes(16)
    record = {'salt': base64.urlsafe_b64encode(salt).decode(),
              'digest': base64.urlsafe_b64encode(derive(password, salt)).decode()}
    fd, temporary = tempfile.mkstemp(prefix='.access-', dir=directory)
    try:
        with os.fdopen(fd, 'w') as stream:
            os.chmod(temporary, 0o600)
            json.dump(record, stream)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            if os.name == 'nt':
                os.rename(temporary, destination)
            else:
                os.link(temporary, destination)
        except FileExistsError:
            return False
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', type=Path, required=True)
    root = parser.parse_args().data_root.expanduser().resolve()
    if not root.is_dir():
        parser.error('The persistent Rehear data directory must exist')
    if (root / 'operator-secrets' / 'access.json').exists():
        print('Operator access already exists. No changes made.')
        return
    if not sys.stdin.isatty():
        parser.error('Run this command in an interactive terminal')
    password = getpass.getpass('New operator password: ')
    if password != getpass.getpass('Confirm operator password: '):
        parser.error('Passwords do not match')
    if initialize_operator_access(root, password):
        print('Operator access created.')
    else:
        print('Operator access already exists. No changes made.')


if __name__ == '__main__':
    main()
