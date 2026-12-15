"""Week 9: the login. Tokens are signed with a key made here, so no Entra ID tenant and no model are needed.
Every way a token can be wrong must be refused, and the roles must turn into exactly the areas they name."""
import importlib
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

# It runs in the app's own environment, the one in the image:
#   cd 01_Product_Engineering/challenge && uv run python ../../use_case/evals/login.py
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "01_Product_Engineering" / "challenge"))

TENANT, CLIENT = "test-tenant", "fiberly-app"
ISSUER = f"https://login.microsoftonline.com/{TENANT}/v2.0"
KEY, OTHER_KEY = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))


@contextmanager
def app_with(**env):
    """The app module imported with these settings, the keys pointed at ours, and everything put back afterwards."""
    with mock.patch.dict(os.environ, env):
        import app
        app = importlib.reload(app)
        if app.KEYS:
            app.KEYS = mock.Mock(get_signing_key_from_jwt=lambda token: mock.Mock(key=KEY.public_key()))
        yield app


def token(key=KEY, **claims) -> str:
    return jwt.encode({"oid": "op-1", "aud": CLIENT, "iss": ISSUER, "exp": time.time() + 600, **claims}, key, algorithm="RS256")


def request(tok: str | None):
    return mock.Mock(headers={"authorization": f"Bearer {tok}"} if tok else {})


def run() -> dict[str, tuple[bool, str]]:
    with app_with(ENTRA_TENANT_ID=TENANT, ENTRA_CLIENT_ID=CLIENT) as app:
        roles = {
            "one area": (["Fiberly.Area.ZADAR"], ["ZADAR"]),
            "two areas": (["Fiberly.Area.ZADAR", "Fiberly.Area.OSIJEK"], ["ZADAR", "OSIJEK"]),
            "all areas": (["Fiberly.All"], None),
            "no roles": ([], []),
            "unknown role": (["Fiberly.Admin"], []),
        }
        wrong = {"roles": [], "areas": []}
        for name, (given, expected) in roles.items():
            if app.operator(request(token(roles=given))) != ("op-1", expected):
                wrong["roles"].append(name)
        bad = {
            "another key": token(key=OTHER_KEY),
            "wrong issuer": token(iss="https://login.microsoftonline.com/someone-else/v2.0"),
            "wrong audience": token(aud="another-app"),
            "expired": token(exp=time.time() - 10),
            "no token": None,
        }
        accepted = []
        for name, tok in bad.items():
            try:
                app.operator(request(tok))
                accepted.append(name)
            except jwt.PyJWTError:
                pass
    with app_with(FIBERLY_SOURCE="databases", ENTRA_TENANT_ID=TENANT, ENTRA_CLIENT_ID=CLIENT) as app:
        served = sorted(kwargs["api_name"] for _, kwargs in app.app._deferred_apis)
    importlib.reload(app)  # back to how the environment has it

    return {
        "login roles": (not wrong["roles"], f"{len(roles) - len(wrong['roles'])} of {len(roles)} role sets give exactly "
                        f"their areas; no role or an unknown one gives none" + (f"; WRONG: {wrong['roles']}" if wrong["roles"] else "")),
        "login refusals": (not accepted, f"{len(bad) - len(accepted)} of {len(bad)} bad tokens refused ({', '.join(bad)})"
                           + (f"; ACCEPTED: {accepted}" if accepted else "")),
        "prod endpoints": (served == ["answer_from_records", "why"], f"in prod the app serves {served}"),
    }


if __name__ == "__main__":
    for name, (passed, detail) in run().items():
        print(f"{name}: {'pass' if passed else 'FAIL'}, {detail}")
