import base64
import logging
from os import environ

from requests import request

from tidakeep.core.constants import AUTH_URL, BASE64_DEVICE_AUTH, ENV_AUTH
from tidakeep.core.exceptions import AuthClientError
from tidakeep.core.types import JSON

log = logging.getLogger("tidakeep")


def get_auth_credentials() -> tuple[str, str]:
    client_id, client_secret = base64.b64decode(BASE64_DEVICE_AUTH).decode().split(";")
    env_value = environ.get(ENV_AUTH, None)
    if env_value:
        client_id, client_secret = env_value.split(";")
    log.debug(f"{client_id=}, {bool(env_value)=}")
    return client_id, client_secret


CLIENT_ID, CLIENT_SECRET = get_auth_credentials()


class AuthClient:
    def __init__(self) -> None:
        self.auth_url = AUTH_URL
        self.client_id = CLIENT_ID
        self.client_secret = CLIENT_SECRET

    def get_device_auth(self) -> JSON:
        res = request(
            "POST",
            f"{self.auth_url}/device_authorization",
            data={"client_id": self.client_id, "scope": "r_usr+w_usr+w_sub"},
        )

        res.raise_for_status()

        return res.json()

    def get_auth(self, device_code: str) -> JSON:
        res = request(
            "POST",
            f"{self.auth_url}/token",
            data={
                "client_id": self.client_id,
                "device_code": device_code,
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "scope": "r_usr+w_usr+w_sub",
            },
            auth=(self.client_id, self.client_secret),
        )

        json_data = res.json()

        if res.status_code != 200:
            raise AuthClientError(**json_data)

        return json_data

    def refresh_token(self, refresh_token: str) -> JSON:
        res = request(
            "POST",
            f"{self.auth_url}/token",
            data={
                "client_id": self.client_id,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
                "scope": "r_usr+w_usr+w_sub",
            },
            auth=(self.client_id, self.client_secret),
        )

        res.raise_for_status()

        return res.json()

    def logout_token(self, access_token: str) -> None:
        res = request(
            "POST",
            "https://api.tidal.com/v1/logout",
            headers={"authorization": f"Bearer {access_token}"},
        )

        res.raise_for_status()
