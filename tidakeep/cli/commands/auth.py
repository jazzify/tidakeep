import asyncio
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
from tidakeep.core.exceptions import AuthClientError
from tidakeep.core.models.credentials import AuthData

auth_command = typer.Typer(
    name="auth", help="Manage Tidal authentication.", no_args_is_help=True
)


async def _login_android(
    auth_service: AuthService, no_browser: bool = False
) -> AuthData:
    """Login through the Android app PKCE flow (unlocks 24-bit Hi-Res)."""
    uri, verifier = auth_service.start_android_login()

    console.print("[bold]1.[/] Log in to Tidal at this URL:")
    console.print(uri, style="cyan", soft_wrap=True, highlight=False)
    console.print(
        "[bold]2.[/] You'll land on a page that may look empty or show an error. "
        "That's expected."
    )
    console.print(
        "[bold]3.[/] Copy the [bold]full address[/] of that page and paste it below."
    )

    if not no_browser:
        typer.launch(uri)

    callback_url = typer.prompt("Redirect URL or code").strip()

    try:
        with console.status("Authenticating..."):
            return await auth_service.complete_android_login(callback_url, verifier)
    except AuthClientError as e:
        console.print(f"[error]Login failed: {e.error}")
        console.print("Run the command again to get a new login URL.")
        raise typer.Exit(code=1)


async def _login_device(
    auth_service: AuthService, no_browser: bool = False
) -> AuthData:
    """Legacy TV device-code login (audio quality capped at 16-bit FLAC 44.1 KHz)."""
    device_auth = await auth_service.start_device_login()
    uri = f"https://{device_auth.verificationUriComplete}"

    console.print(f"Go to '{uri}' and complete authentication!")
    if not no_browser:
        typer.launch(uri)

    with console.status("Authenticating...") as status:
        async for event in auth_service.poll_device_login(device_auth):
            match event:
                case LoginPending(seconds_left=time_left):
                    minutes, seconds = divmod(int(time_left), 60)
                    status.update(
                        f"Authenticating... time left: {minutes}:{seconds:02d}"
                    )
                case LoginDone(auth_data):
                    return auth_data
                case LoginExpired():
                    break

    console.print("[error]Time for authentication has expired.")
    raise typer.Exit(code=1)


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
            help="Use the Android login (up to 24-bit Hi-Res). The default TV login is capped at 16-bit FLAC.",
        ),
    ] = False,
):
    auth = get_tidakeep().auth

    if auth.is_logged_in:
        console.print(
            "[dim_info]Already logged in. Run 'auth logout' first to switch methods."
        )
        raise typer.Exit()

    login_flow = _login_android if android else _login_device
    try:
        auth_data = asyncio.run(login_flow(auth, no_browser))
        console.print(f"[bold green]Logged in! ({auth_data.auth_method})")
    except AuthClientError as e:
        console.print(f"[error]Login failed: {e.error}")
        raise typer.Exit(code=1)
    typer.Exit(code=0)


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
    result = asyncio.run(get_tidakeep().auth.logout(force=force))

    if result.error is not None:
        console.print(f"[error]Logout request failed: {result.error}")

    match result.status:
        case LogoutStatus.NO_SESSION:
            console.print("[warning]No active session found.")
        case LogoutStatus.LOGGED_OUT:
            console.print("[success]Logged out successfully!")
        case LogoutStatus.FORCED:
            console.print(
                "[warning]Logged out locally. The token may still be valid on Tidal's side."
            )
        case LogoutStatus.RETAINED:
            console.print("[warning]Still logged in. Use --force to log out locally.")
            raise typer.Exit(code=1)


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
            help="Refresh if the token expires within this many seconds.",
            metavar="seconds",
            min=0,
        ),
    ] = 0,
):
    try:
        result = asyncio.run(
            get_tidakeep().auth.refresh(force=force, early_expire=early_expire_time)
        )
    except AuthClientError as e:
        console.print(f"[error]Refresh failed: {e.error}")
        raise typer.Exit(code=1)

    match result.status:
        case RefreshStatus.NOT_LOGGED_IN:
            console.print("[error]Not logged in. Run 'auth login' first.")
            raise typer.Exit(code=1)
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
