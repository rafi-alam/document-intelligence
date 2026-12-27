"""Manages users from the command line: python -m app.cli --help

There is no endpoint for this. Whoever can run commands on the server decides who gets in.
"""

import argparse
import sys
from getpass import getpass

from app.db.session import get_session_factory
from app.models.enums import UserRole
from app.services.errors import InvalidUserError
from app.services.users import UserService


def _ask_password() -> str:
    # getpass shows nothing while typing, which can look as if the keyboard does not work.
    print("Type the password and press Enter. Nothing appears while you type.")
    password = getpass("Password: ")
    if getpass("Password again: ") != password:
        raise InvalidUserError("The two passwords are not the same.")
    return password


def _run(arguments: argparse.Namespace, users: UserService) -> str:
    username = arguments.username
    match arguments.command:
        case "create-user":
            user = users.create(username, _ask_password(), UserRole(arguments.role))
            return f"User {user.username} was created as {user.role.value}."
        case "set-password":
            users.get(username)  # Fails before asking when the name is wrong.
            users.set_password(username, _ask_password())
            return "The password was changed. Every session of this user has ended."
        case "disable-user":
            users.set_active(username, False)
            return f"User {username} can no longer sign in."
        case _:
            users.set_active(username, True)
            return f"User {username} can sign in again."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Manage users.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("create-user", "Add a person"),
        ("set-password", "Give a person a new password"),
        ("disable-user", "Stop a person from signing in"),
        ("enable-user", "Let a disabled person sign in again"),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("username")
        if name == "create-user":
            command.add_argument(
                "--role",
                choices=[role.value for role in UserRole],
                default=UserRole.EDITOR.value,
                help="viewer can only look; editor can also upload and correct (default)",
            )
    arguments = parser.parse_args(argv)
    try:
        with get_session_factory()() as session:
            print(_run(arguments, UserService(session)))
    except InvalidUserError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
