"""Commandes d'exploitation.

  python -m app.cli create-pilot-user --email pilote@exemple.ma
      Crée un compte pilote dans le service d'authentification (inscription publique désactivée).
      Le mot de passe est saisi de façon masquée et n'est ni affiché ni journalisé.

En local, la requête admin est signée avec AUTH_JWT_SECRET (rôle service_role).
En production Supabase, définir AUTH_SERVICE_ROLE_KEY (clé secrète, jamais côté frontend)
et AUTH_ADMIN_URL=https://<projet>.supabase.co/auth/v1.
"""

import argparse
import getpass
import os
import sys
import time

import httpx
import jwt

from app.core.config import get_settings


def _service_token() -> str:
    key = os.environ.get("AUTH_SERVICE_ROLE_KEY")
    if key:
        return key
    s = get_settings()
    if not s.auth_jwt_secret:
        sys.exit("AUTH_SERVICE_ROLE_KEY ou AUTH_JWT_SECRET requis.")
    now = int(time.time())
    return jwt.encode({"role": "service_role", "iss": s.auth_jwt_issuer, "iat": now, "exp": now + 300},
                      s.auth_jwt_secret, algorithm="HS256")


def create_pilot_user(email: str, password: str | None) -> None:
    s = get_settings()
    if not s.auth_admin_url:
        sys.exit("AUTH_ADMIN_URL non défini.")
    if password is None:
        password = getpass.getpass("Mot de passe (10 caractères minimum) : ")
        if password != getpass.getpass("Confirmer : "):
            sys.exit("Les mots de passe ne correspondent pas.")
    if len(password) < 10:
        sys.exit("Mot de passe trop court (10 caractères minimum).")
    token = _service_token()
    resp = httpx.post(
        f"{s.auth_admin_url.rstrip('/')}/admin/users",
        headers={"Authorization": f"Bearer {token}", "apikey": token},
        json={"email": email, "password": password, "email_confirm": True},
        timeout=10,
    )
    if resp.status_code >= 300:
        msg = resp.json().get("msg") or resp.json().get("message") if resp.headers.get("content-type", "").startswith("application/json") else resp.text[:200]
        sys.exit(f"Échec ({resp.status_code}) : {msg}")
    print(f"Compte pilote créé : {email} (id {resp.json().get('id')})")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("create-pilot-user", help="Créer un compte pilote")
    p.add_argument("--email", required=True)
    p.add_argument("--password-stdin", action="store_true", help="Lire le mot de passe sur l'entrée standard")
    args = parser.parse_args()
    if args.cmd == "create-pilot-user":
        pwd = sys.stdin.readline().rstrip("\n") if args.password_stdin else None
        create_pilot_user(args.email, pwd)


if __name__ == "__main__":
    main()
