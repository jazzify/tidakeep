from datetime import datetime
from typing import Annotated

import typer

from tidakeep.cli.console import console
from tidakeep.cli.state import get_tidakeep
from tidakeep.core.api import AuthService
from tidakeep.core.api.service import (
    LoginDone,
    LoginExpired,
    LoginPending,
    LogoutStatus,
    RefreshStatus,
)
from tidakeep.core.models.credentials import AuthData

auth_command = typer.Typer(
    name="auth", help="Manage Tidal authentication.", no_args_is_help=True
)


def _login_android(auth_service: AuthService, no_browser: bool = False) -> AuthData:
    """Login through the Android app PKCE flow (unlocks 24-bit Hi-Res)."""
    uri, verifier = auth_service.start_android_login()
    if not no_browser:
        typer.launch(uri)

    console.print("[bold]1.[/] Open this URL in your browser and log in to Tidal:")
    console.print(uri, style="cyan", soft_wrap=True)
    console.print(
        "[bold]2.[/] After logging in, the browser will redirect to "
        "[cyan]https://tidal.com/android/login/auth?code=...[/]"
    )
    console.print("   The page may look empty or show an error - that is normal.")
    console.print(
        "[bold]3.[/] Copy the [bold]full URL[/] from the browser address bar "
        "and paste it below."
    )
    callback_url = typer.prompt("Redirect URL (or just the code)")
    return auth_service.complete_android_login(callback_url, verifier)


def _login_device(auth_service: AuthService, no_browser: bool = False) -> AuthData:
    """Legacy TV device-code login (audio quality capped at 16-bit FLAC)."""

    device_auth = auth_service.start_device_login()

    uri = f"https://{device_auth.verificationUriComplete}"

    if not no_browser:
        typer.launch(uri)

    console.print(f"Go to '{uri}' and complete authentication!")

    status_text = "Authenticating..."
    with console.status(status_text) as status:
        for event in auth_service.poll_device_login(device_auth):
            match event:
                case LoginPending(seconds_left=time_left):
                    minutes, seconds = time_left // 60, int(time_left % 60)
                    status.update(
                        f"{status_text} time left: {minutes:.0f}:{seconds:02d}"
                    )
                case LoginDone(auth_data):
                    status.console.print("[success]Logged in!")
                    return auth_data
                case LoginExpired():
                    status.console.print(
                        "\n[error]Time for authentication has expired."
                    )
    raise typer.Exit()


@auth_command.command(help="Login with your Tidal account.")
def login(
    no_browser: Annotated[
        bool,
        typer.Option("--no-browser", "-n", help="Do not open browser."),
    ] = False,
    android: Annotated[
        bool,
        typer.Option(
            "--android",
            help="Use the new android login instead of the legacy TV device-code flow with audio quality capped at 16-bit FLAC.",
        ),
    ] = False,
):
    auth = get_tidakeep().auth

    if auth.is_logged_in:
        console.print("[dim_info]Already logged in.")
        raise typer.Exit()

    if android:
        auth_data = _login_android(auth_service=auth, no_browser=no_browser)
    else:
        auth_data = _login_device(auth_service=auth, no_browser=no_browser)

    console.print(f"[bold green]Logged in! ({auth_data.auth_method})")


@auth_command.command(help="Logout and remove token from app.")
def logout(
    force: Annotated[
        bool,
        typer.Option(
            "--force",
            "-f",
            help="Clears local auth data even if the server request fails.",
        ),
    ] = False,
):
    result = get_tidakeep().auth.logout(force=force)

    if result.error is not None:
        console.print(f"[error]Logout request failed: {result.error}")

    match result.status:
        case LogoutStatus.NO_SESSION:
            console.print("[warning]No active session found.")
        case LogoutStatus.LOGGED_OUT:
            console.print("[success]Logged out successfully!")
        case LogoutStatus.FORCED:
            console.print("[success]Token removed!")
        case LogoutStatus.RETAINED:
            console.print("[warning]Local session retained. Use --force to override.")


@auth_command.command(help="Refreshes your token in app.")
def refresh(
    force: Annotated[
        bool,
        typer.Option(
            "--force", "-f", help="Refresh token even when it is still valid."
        ),
    ] = False,
    early_expire_time: Annotated[
        int,
        typer.Option(
            "--early-expire",
            "-e",
            help="Time to expire the token earlier",
            metavar="seconds",
        ),
    ] = 0,
):
    result = get_tidakeep().auth.refresh(force=force, early_expire=early_expire_time)

    match result.status:
        case RefreshStatus.NOT_LOGGED_IN:
            console.print("[error]Not logged in.")
            raise typer.Exit()
        case RefreshStatus.STILL_VALID:
            expiry_time = datetime.fromtimestamp(result.auth_data.expires_at)
            remaining = expiry_time - datetime.now()
            hours, remainder = divmod(remaining.seconds, 3600)
            minutes, _ = divmod(remainder, 60)
            console.print(
                f"[dim_info]Auth token expires in {remaining.days}d {hours}h {minutes}m"
            )
        case RefreshStatus.REFRESHED:
            console.print("[dim_info]Auth token has been refreshed!")
