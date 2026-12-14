from tempfile import TemporaryDirectory
from unittest.mock import patch

from backend.api import app
from backend import auth

PASSWORD = "only-for-test-fixtures"


def signed_client(test, role="admin"):
    folder = TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    env = patch.dict("os.environ", SENTINELOPS_AUTH_DIR=folder.name)
    env.start()
    test.addCleanup(env.stop)
    auth.initialize()
    auth.set_account("Asha", role, PASSWORD)
    client = app.test_client()
    client.environ_base["HTTP_X_SENTINEL"] = "1"
    result = client.post("/api/login", json=dict(username="Asha", password=PASSWORD))
    test.assertEqual(result.status_code, 200)
    return client
