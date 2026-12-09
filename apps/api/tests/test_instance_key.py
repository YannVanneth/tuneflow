import stat

from tuneflow_api.core.instance_key import load_or_create_instance_keys


def test_creates_key_file_on_first_boot(data_dir):
    keys = load_or_create_instance_keys(data_dir)
    path = data_dir / "instance.key"
    assert path.exists()
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert keys.session_secret and keys.hmac_key


def test_reuses_existing_keys(data_dir):
    a = load_or_create_instance_keys(data_dir)
    b = load_or_create_instance_keys(data_dir)
    assert a.session_secret == b.session_secret
    token = a.fernet.encrypt(b"hello")
    assert b.fernet.decrypt(token) == b"hello"
