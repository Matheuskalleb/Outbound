import os
import tempfile

import pytest
from cryptography.fernet import Fernet

_tmp = tempfile.mkdtemp()
os.environ.update(
    DB_PATH=os.path.join(_tmp, "test.db"), TOKEN_ENC_KEY=Fernet.generate_key().decode(),
    FREE_CREDITS="5", DRY_RUN="true", WARMUP_START="5", DAILY_CAP="5",
    RATE_SIGNUP_PER_HOUR="1000", RATE_COSTLY_PER_MIN="1000",
)
os.environ.pop("INVITE_CODE", None)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    return TestClient(app)


@pytest.fixture
def make_user(client):
    def _mk():
        r = client.post("/signup", json={"email": f"u{os.urandom(4).hex()}@t.test"}).json()
        return r["user_id"], {"X-API-Key": r["api_key"]}
    return _mk
