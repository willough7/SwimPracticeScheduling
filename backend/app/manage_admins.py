"""Manage admin accounts from the command line. This is how the very first
account is made (nobody can log in to the website before one exists); after
that, logged-in admins can also manage accounts from the website.

Run from the backend folder:

    python -m app.manage_admins add <username>      create an account, or change its password
    python -m app.manage_admins remove <username>
    python -m app.manage_admins list
    python -m app.manage_admins import-json         copy accounts from the old admins.json

It uses the same database as the server (DATABASE_URL, or swim.db by default).

Passwords are typed at a prompt, never on the command line (where they'd end
up in your shell history). In a normal terminal the typing is hidden. Git Bash
doesn't give Python a real console, so there the typing shows on screen
instead; clear the screen afterwards if anyone is looking.
"""

import argparse
import getpass
import json
import sys
from pathlib import Path

from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app import admin_accounts
from app.db import SessionLocal, engine
from app.models import Admin

# Where admin accounts were kept before the database
OLD_ADMINS_FILE = Path(__file__).resolve().parent.parent / "admins.json"


def ask_password(prompt: str) -> str:
    # getpass hides what you type, but needs a real console. Git Bash's
    # terminal isn't one, and there getpass can hang without showing a prompt,
    # so fall back to a normal (visible) prompt.
    if (sys.stdin.isatty()):
        return getpass.getpass(prompt)
    return input(prompt)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.manage_admins",
                                     description="Manage admin accounts.")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="create an admin account, or change its password")
    add.add_argument("username")
    remove = commands.add_parser("remove", help="delete an admin account")
    remove.add_argument("username")
    commands.add_parser("list", help="show all admin usernames")
    commands.add_parser("import-json", help="copy accounts from the old admins.json file")
    args = parser.parse_args(argv)

    # The tables come from the migrations. On a brand-new database they haven't
    # been run yet, so say what to do instead of crashing with a SQL error.
    if (not inspect(engine).has_table("admins")):
        print("The database has no tables yet. From the backend folder, run:\n"
              "    alembic upgrade head\n"
              "then try this again.")
        return 1
    with SessionLocal() as db:
        return run_command(args, db)


def run_command(args: argparse.Namespace, db: Session) -> int:

    if (args.command == "add"):
        if (not sys.stdin.isatty()):
            print("Note: this terminal can't hide typing, so the password will show as you type.",
                  flush=True)
        password = ask_password("Password: ")
        if (password != ask_password("Repeat password: ")):
            print("The passwords don't match. Nothing was saved.")
            return 1
        try:
            name = admin_accounts.set_password(db, args.username, password)
        except ValueError as error:
            print(error)
            return 1
        print(f"Saved admin account '{name}'.")
        return 0

    if (args.command == "remove"):
        if (admin_accounts.remove_account(db, args.username)):
            print(f"Removed admin account '{admin_accounts.normalize_username(args.username)}'.")
            return 0
        print("There's no admin account with that username.")
        return 1

    if (args.command == "import-json"):
        return import_json(db)

    names = admin_accounts.usernames(db)
    print("\n".join(names) if names else "No admin accounts yet.")
    return 0


def import_json(db: Session) -> int:
    """Copy accounts from admins.json into the database, hashes and all, so
    nobody needs a new password. Accounts already in the database are skipped."""
    if (not OLD_ADMINS_FILE.exists()):
        print(f"There's no {OLD_ADMINS_FILE.name} to import.")
        return 1
    accounts: dict[str, str] = json.loads(OLD_ADMINS_FILE.read_text())   # username -> hash
    imported = []
    for username, password_hash in accounts.items():
        if (not admin_accounts.account_exists(db, username)):
            db.add(Admin(username=username, password_hash=password_hash))
            imported.append(username)
    db.commit()
    print(f"Imported: {', '.join(imported)}." if imported else "Nothing new to import.")
    print(f"Once you've checked you can log in, {OLD_ADMINS_FILE.name} can be deleted.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
