"""Per-install secrets generated on first boot and stored in the data volume."""

import base64
import hashlib
import hmac
import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from cryptography.fernet import Fernet

KEY_FILENAME = "instance.key"


@dataclass(frozen=True)
class InstanceKeys:
    fernet_key: str
    session_secret: str
    hmac_key: str

    @property
    def fernet(self) -> Fernet:
        return Fernet(self.fernet_key.encode())


def install_id(hmac_key: str) -> str:
    """A short id for this install (8 hex), derived from its secret key: stable across restarts, different
    for every install, and revealing nothing about the key. It goes into the label of every machine this
    install rents, so two installs sharing one Vast.ai account never touch each other's machines."""
    return hmac.new(hmac_key.encode(), b"install", hashlib.sha256).hexdigest()[:8]


def load_or_create_instance_keys(data_dir: Path) -> InstanceKeys:
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / KEY_FILENAME
    if path.exists() and path.stat().st_size > 0:
        return InstanceKeys(**json.loads(path.read_text()))
    # Missing, or empty because a previous first boot was interrupted before anything was
    # written (nothing can have been encrypted with a key that was never saved).

    keys = InstanceKeys(
        fernet_key=Fernet.generate_key().decode(),
        session_secret=secrets.token_urlsafe(48),
        hmac_key=base64.urlsafe_b64encode(os.urandom(32)).decode(),
    )
    # Write a temp file, fsync it, then rename it into place, so the key file is either
    # absent or complete, never half-written.
    tmp = data_dir / f".{KEY_FILENAME}.{secrets.token_hex(8)}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(keys.__dict__, f)
        f.flush()
        os.fsync(f.fileno())
    try:
        if path.exists() and path.stat().st_size == 0:  # leftover from an interrupted first boot
            path.unlink(missing_ok=True)
        os.link(tmp, path)  # fails if another process (api/worker) created it first
    except FileExistsError:
        return InstanceKeys(**json.loads(path.read_text()))
    finally:
        tmp.unlink(missing_ok=True)
    return keys
