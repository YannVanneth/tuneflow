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


def test_empty_key_file_from_interrupted_first_boot_is_recreated(data_dir):
    data_dir.mkdir(parents=True)
    (data_dir / "instance.key").write_text("")
    keys = load_or_create_instance_keys(data_dir)
    assert keys.session_secret
    assert stat.S_IMODE((data_dir / "instance.key").stat().st_mode) == 0o600


def test_concurrent_first_boot_agrees_on_one_key(data_dir):
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: load_or_create_instance_keys(data_dir), range(8)))
    assert len({k.fernet_key for k in results}) == 1
    assert not list(data_dir.glob(".instance.key.*"))
