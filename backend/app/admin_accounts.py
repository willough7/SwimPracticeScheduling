"""Admin accounts: usernames and hashed passwords, saved in the admins table.

Only admins log in; everyone else uses the app without an account.

Passwords are never stored. Each one is run through scrypt, a hash designed
to be slow and memory-hungry, with a random salt. Checking a login means
hashing the typed password the same way and comparing the results. If the
file ever leaked, an attacker would have to guess passwords one slow hash at
a time, and the salt stops them from reusing work across accounts.

Every function that reads or changes accounts takes a database session, so the
web app (one per request, from get_db) and the command-line tool
(manage_admins.py, which opens its own) share the same code.
"""

import hashlib
import hmac
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Admin

# scrypt cost settings: about 16 MB of memory and a few dozen milliseconds per
# hash. Barely noticeable for one login, very expensive for millions of guesses.
SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1


def hash_password(password: str) -> str:
    """Returns 'scrypt$n$r$p$salt$hash'. The settings are saved with the hash so
    they can be raised later without breaking passwords hashed with the old ones."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, n, r, p, salt_hex, digest_hex = stored.split("$")
    except ValueError:
        return False
    if (algorithm != "scrypt"):
        return False
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex),
                            n=int(n), r=int(r), p=int(p))
    # compare_digest takes the same time whether the first or last character
    # differs, so response times don't hint at how close a guess was
    return hmac.compare_digest(digest.hex(), digest_hex)


# Used when a login names a username that doesn't exist, so that case takes as
# long as a wrong password for a real admin. Otherwise the response time would
# reveal which usernames are real.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def normalize_username(username: str) -> str:
    """Usernames ignore case and surrounding spaces: ' Admin ' == 'admin'."""
    return username.strip().lower()


def usernames(db: Session) -> list[str]:
    """Every admin's username, sorted."""
    # select(Admin.username) asks for just that column, so the hashes aren't loaded
    return list(db.scalars(select(Admin.username).order_by(Admin.username)))


def account_exists(db: Session, username: str) -> bool:
    return db.get(Admin, normalize_username(username)) is not None


def set_password(db: Session, username: str, password: str) -> str:
    """Creates the account, or changes its password if it exists. Returns the saved username."""
    name = normalize_username(username)
    if (name == ""):
        raise ValueError("The username can't be empty.")
    # Any password the admin wants, as long as it isn't empty
    # (the login form won't send an empty one, so it could never be used).
    if (password == ""):
        raise ValueError("The password can't be empty.")
    admin = db.get(Admin, name)   # username is the primary key
    if (admin is None):
        db.add(Admin(username=name, password_hash=hash_password(password)))
    else:
        admin.password_hash = hash_password(password)
    db.commit()
    return name


def remove_account(db: Session, username: str) -> bool:
    """Returns False if there was no such account."""
    admin = db.get(Admin, normalize_username(username))
    if (admin is None):
        return False
    db.delete(admin)
    db.commit()
    return True


def check_login(db: Session, username: str, password: str) -> str | None:
    """The admin's username if the password is right, otherwise None."""
    name = normalize_username(username)
    admin = db.get(Admin, name)
    if (admin is None):
        verify_password(password, _DUMMY_HASH)   # same amount of work either way
        return None
    return name if verify_password(password, admin.password_hash) else None
