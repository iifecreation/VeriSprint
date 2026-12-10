"""
Operator commands, run where the API runs (e.g. inside its container):

    python -m app.cli create-operator

create-operator   Create an Operator Console account (AdminAccount). There is
                  deliberately no signup page for these, so this is how the
                  first one is made. Prompts for the password so it never
                  lands in shell history or process lists.
"""
import asyncio
import getpass
import sys

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select

from app.auth.security import hash_password
from app.db.models import AdminAccount
from app.db.session import AsyncSessionLocal

MIN_PASSWORD_LENGTH = 12


async def create_operator() -> int:
    email = input("Operator email: ").strip().lower()
    try:
        TypeAdapter(EmailStr).validate_python(email)
    except ValidationError:
        print("That doesn't look like a valid email address.")
        return 1
    name = input("Name (optional): ").strip() or None

    password = getpass.getpass(f"Password (min {MIN_PASSWORD_LENGTH} characters): ")
    if len(password) < MIN_PASSWORD_LENGTH or len(set(password)) < 6:
        print(f"Password too weak: use at least {MIN_PASSWORD_LENGTH} characters with some variety.")
        return 1
    if password != getpass.getpass("Repeat password: "):
        print("Passwords don't match.")
        return 1

    async with AsyncSessionLocal() as db:
        if (await db.execute(select(AdminAccount).where(AdminAccount.email == email))).scalar_one_or_none():
            print("An operator with that email already exists — nothing changed.")
            return 1
        db.add(AdminAccount(email=email, name=name, password_hash=hash_password(password)))
        await db.commit()
    print(f"Created operator {email}. Sign in at the Operator Console.")
    return 0


COMMANDS = {"create-operator": create_operator}


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(2)
    sys.exit(asyncio.run(COMMANDS[sys.argv[1]]()))


if __name__ == "__main__":
    main()
