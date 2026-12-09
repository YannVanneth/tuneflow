import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def data_dir(tmp_path):
    return tmp_path / "data"


@pytest.fixture()
def app(data_dir):
    from tuneflow_api.main import create_app

    return create_app(data_dir=data_dir, database_url=f"sqlite:///{data_dir}/test.db")


@pytest.fixture()
def client(app):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db(app):
    with TestClient(app):
        session = app.state.session_factory()
        try:
            yield session
        finally:
            session.close()
