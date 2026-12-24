from tidakeep.core.clients.auth import AuthClient, AuthClientAndroid
from tidakeep.core.constants import AUTH_METHOD_ANDROID
from tidakeep.core.models.tidal.responses import (
    AuthDeviceResponse,
    AuthResponse,
    AuthResponseWithRefresh,
    AuthTokenResponse,
    SessionResponse,
)
from tidakeep.core.types import AuthMethod


class AuthAPI:
    """
    Validated auth endpoints, one client per login method.

    A token issued by a method can only be refreshed by the client of the
    same method, so `refresh_token` takes the `AuthData.auth_method`.
    """

    def __init__(
        self,
        device_client: AuthClient | None = None,
        android_client: AuthClientAndroid | None = None,
    ) -> None:
        self._device = device_client or AuthClient()
        self._android = android_client or AuthClientAndroid()

    def logout_token(self, access_token: str) -> None:
        self._device.logout_token(access_token)

    def refresh_token(
        self, refresh_token: str, method: AuthMethod
    ) -> AuthResponse | AuthTokenResponse:
        client = self._device
        model = AuthResponse
        if method == AUTH_METHOD_ANDROID:
            client = self._android
            model = AuthTokenResponse
        return model.model_validate(client.refresh_token(refresh_token))

    def get_device_auth(self) -> AuthDeviceResponse:
        return AuthDeviceResponse.model_validate(self._device.get_device_auth())

    def get_device_auth_token(self, device_code: str) -> AuthResponseWithRefresh:
        return AuthResponseWithRefresh.model_validate(
            self._device.get_auth(device_code)
        )

    def get_android_auth_url(self) -> tuple[str, str]:
        """Return the authorization URL and the PKCE code verifier."""
        return self._android.get_auth_url()

    def get_android_auth_token(
        self, callback_url: str, verifier: str
    ) -> AuthTokenResponse:
        return AuthTokenResponse.model_validate(
            self._android.get_auth(callback_url, verifier)
        )

    def get_session(self, access_token: str) -> SessionResponse:
        return SessionResponse.model_validate(self._android.get_session(access_token))
