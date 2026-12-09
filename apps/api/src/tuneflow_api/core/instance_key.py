"""Per-install secrets generated on first boot and stored in the data volume."""

import base64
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


def load_or_create_instance_keys(data_dir: Path) -> InstanceKeys:
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / KEY_FILENAME
    if path.exists():
        return InstanceKeys(**json.loads(path.read_text()))

    keys = InstanceKeys(
        fernet_key=Fernet.generate_key().decode(),
        session_secret=secrets.token_urlsafe(48),
        hmac_key=base64.urlsafe_b64encode(os.urandom(32)).decode(),
    )
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(keys.__dict__, f)
    return keys
