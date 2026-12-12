"""
Operator commands, run where the API runs (e.g. inside its container):

    python -m app.cli create-operator
    python -m app.cli enroll-mfa

create-operator   Create an Operator Console account (AdminAccount). There is
                  deliberately no signup page for these, so this is how the
                  first one is made. Prompts for the password so it never
                  lands in shell history or process lists, then enrolls the
                  operator's authenticator app (required outside dev/test).
enroll-mfa        Enroll (or re-enroll) an existing operator's authenticator
                  app, e.g. after a lost phone. Replaces the old secret and
                  recovery codes.

Both commands write an audit-log entry (actor "cli").
"""
import asyncio
import getpass
import sys

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select

from app.audit import record_audit
from app.auth import operator_mfa
from app.auth.security import hash_password
from app.config import get_settings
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
        admin = AdminAccount(email=email, name=name, password_hash=hash_password(password))
        db.add(admin)
        await db.flush()
        await record_audit(db, actor="cli", action="admin.created", entity_type="admin_account", entity_id=str(admin.id),
                           after={"email": email})
        enforced = get_settings().operator_mfa_enforced
        if enforced or input("Set up an authenticator app now? [Y/n] ").strip().lower() in ("", "y", "yes"):
            if not _enroll_interactively(admin):
                print("MFA not confirmed: nothing was created.")
                await db.rollback()
                return 1
            await record_audit(db, actor="cli", action="admin.mfa_enabled", entity_type="admin_account",
                               entity_id=str(admin.id))
        await db.commit()
    print(f"Created operator {email}. Sign in at the Operator Console.")
    return 0


def _enroll_interactively(admin: AdminAccount, attempts: int = 3) -> bool:
    secret, uri = operator_mfa.start_enrollment(admin)
    print("\nAdd this account to your authenticator app (1Password, Google Authenticator, Authy...).")
    print(f"  Setup key: {secret}")
    print(f"  Or paste this link into an app that accepts one: {uri}\n")
    for _ in range(attempts):
        code = input("Enter the 6-digit code it shows: ").strip()
        codes = operator_mfa.confirm_enrollment(admin, code)
        if codes is not None:
            print("\nRecovery codes. Each works once if you lose the device. Store them now; they won't be shown again:")
            for c in codes:
                print(f"  {c}")
            print()
            return True
        print("That code doesn't match. Check the phone's clock is automatic and try again.")
    return False


async def enroll_mfa() -> int:
    email = input("Operator email: ").strip().lower()
    async with AsyncSessionLocal() as db:
        admin = (await db.execute(select(AdminAccount).where(AdminAccount.email == email))).scalar_one_or_none()
        if admin is None:
            print("No operator with that email.")
            return 1
        operator_mfa.disable(admin)  # re-enrollment replaces the old secret and recovery codes
        if not _enroll_interactively(admin):
            print("MFA not confirmed: nothing changed.")
            await db.rollback()
            return 1
        admin.token_version += 1  # sign out sessions from before the re-enrollment
        await record_audit(db, actor="cli", action="admin.mfa_enrolled_via_cli", entity_type="admin_account",
                           entity_id=str(admin.id))
        await db.commit()
    print(f"MFA enabled for {email}. Existing sessions were signed out.")
    return 0


COMMANDS = {"create-operator": create_operator, "enroll-mfa": enroll_mfa}


def main() -> None:
    if len(sys.argv) != 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(2)
    sys.exit(asyncio.run(COMMANDS[sys.argv[1]]()))


if __name__ == "__main__":
    main()
