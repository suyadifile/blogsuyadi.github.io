#!/usr/bin/env python3
"""Create the first admin identity interactively; never pass passwords on CLI."""
import getpass
import re
import sys
import uuid

from argon2 import PasswordHasher
from sqlalchemy import select

from app.database import SessionLocal
from app.models import AdminUser

def main():
    email=input("Admin email: ").strip().lower()
    if not re.fullmatch(r"[^@\\s]+@[^@\\s]+\\.[^@\\s]+",email):
        print("Format email tidak valid.",file=sys.stderr);return 2
    name=input("Display name: ").strip()
    password=getpass.getpass("Password admin (min 16 chars): ")
    confirm=getpass.getpass("Ulangi password: ")
    if len(password)<16 or password!=confirm:
        print("Password minimal 16 karakter dan harus cocok.",file=sys.stderr);return 2
    with SessionLocal() as db:
        if db.scalar(select(AdminUser).where(AdminUser.email_normalized==email)):
            print("Admin email sudah ada.",file=sys.stderr);return 2
        db.add(AdminUser(id=str(uuid.uuid4()),email_normalized=email,display_name=name or "Administrator",password_hash=PasswordHasher().hash(password),status="active"))
        db.commit()
    print("Admin berhasil dibuat. Simpan akses dengan aman.")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
