from datetime import datetime
from typing import Annotated

import typer

from tidakeep.cli.console import console
from tidakeep.cli.state import get_tidakeep
from tidakeep.core.api.service import (
    LoginDone,
    LoginExpired,
    LoginPending,
    LogoutStatus,
    RefreshStatus,
)

auth_command = typer.Typer(
    name="auth", help="Manage Tidal authentication.", no_args_is_help=True
)


@auth_command.command(help="Login with your Tidal account.")
def login(
    NO_BROWSER: Annotated[
        bool,
        typer.Option("--no-browser", "-n", help="Do not open browser."),
    ] = False,
):
    auth = get_tidakeep().auth

    if auth.is_logged_in:
        console.print("[dim_info]Already logged in.")
        raise typer.Exit()

    device_auth = auth.start_login()

    uri = f"https://{device_auth.verificationUriComplete}"

    if not NO_BROWSER:
        typer.launch(uri)

    console.print(f"Go to '{uri}' and complete authentication!")

    status_text = "Authenticating..."

    with console.status(status_text) as status:
        for event in auth.poll_login(device_auth):
            match event:
                case LoginPending(seconds_left=time_left):
                    minutes, seconds = time_left // 60, int(time_left % 60)
                    status.update(
                        f"{status_text} time left: {minutes:.0f}:{seconds:02d}"
                    )
                case LoginDone():
                    status.console.print("[success]Logged in!")
                case LoginExpired():
                    status.console.print(
                        "\n[error]Time for authentication has expired."
                    )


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
