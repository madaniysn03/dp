"""Commandes d'exploitation.

  python -m app.cli create-pilot-user --email pilote@exemple.ma
      Crée un compte pilote dans le service d'authentification (inscription publique désactivée).
      Le mot de passe est saisi de façon masquée et n'est ni affiché ni journalisé.

  python -m app.cli seed-public-demo [--anchor AAAA-MM-JJ]
      Crée ou recharge l'unique boutique de démonstration publique (données fictives). Requiert DATABASE_OWNER_URL.

  python -m app.cli list-leads [--state NEW]
      Affiche les demandes d'accès pilote (CSV sur la sortie standard). Requiert DATABASE_OWNER_URL.

  python -m app.cli write-demo-fixtures [--anchor AAAA-MM-JJ]
      Écrit le jeu fictif dans fixtures/demo/ (fichiers de démonstration au format des modèles CSV).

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


def _owner_session():  # type: ignore[no-untyped-def]
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    url = get_settings().database_owner_url
    if not url:
        sys.exit("DATABASE_OWNER_URL requis (rôle propriétaire, jamais utilisé par l'API).")
    return Session(create_engine(url))


def seed_public_demo(anchor: str | None) -> None:
    from datetime import date

    from app.services.lifecycle import seed_public_demo as seed

    with _owner_session() as db:
        res = seed(db, date.fromisoformat(anchor) if anchor else None)
        db.commit()
    print(f"Démo publique chargée : boutique {res['store_id']}, du {res['start']} au {res['end']}.")


def list_leads(state: str | None) -> None:
    import csv

    from sqlalchemy import select

    from app.models import Lead

    with _owner_session() as db:
        q = select(Lead).order_by(Lead.created_at.desc())
        if state:
            q = q.where(Lead.state == state)
        w = csv.writer(sys.stdout, delimiter=";")
        w.writerow(["created_at", "state", "business_name", "contact_name", "contact_email", "store_name",
                    "approximate_volume", "message"])
        for lead in db.execute(q).scalars():
            w.writerow([lead.created_at.isoformat(), lead.state, lead.business_name, lead.contact_name,
                        lead.contact_email, lead.store_name or "", lead.approximate_volume,
                        (lead.message or "").replace("\n", " ")])


def write_demo_fixtures(anchor: str | None) -> None:
    from datetime import date
    from pathlib import Path

    from app.services.demo.generator import DEMO_LABEL, generate

    names = {"PRODUCTS": "couts_produits", "ORDERS": "commandes", "DELIVERY": "livraison",
             "AD_SPEND": "depenses_publicitaires", "SETTLEMENTS": "versements",
             "SETTLEMENT_ALLOCATIONS": "allocations_versements"}
    files = generate(date.fromisoformat(anchor) if anchor else date(2026, 12, 21))
    out = Path(__file__).resolve().parents[3] / "fixtures" / "demo"
    out.mkdir(parents=True, exist_ok=True)
    for k, content in files.files.items():
        (out / f"{names[k]}.csv").write_text(content, encoding="utf-8")
    (out / "README.md").write_text(
        f"# {DEMO_LABEL}\n\nJeu entièrement fictif, généré par `python -m app.cli write-demo-fixtures` "
        f"(graine fixe, ancrage {files.anchor.isoformat()}, commandes du {files.start.isoformat()} au "
        f"{files.end.isoformat()}).\n\nAucune personne, boutique ou société de transport réelle. Aucune donnée "
        "client (nom, téléphone, adresse). Ordre d'import : couts_produits → commandes → livraison → "
        "depenses_publicitaires → versements → allocations_versements.\n", encoding="utf-8")
    print(f"Fichiers écrits dans {out}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("create-pilot-user", help="Créer un compte pilote")
    p.add_argument("--email", required=True)
    p.add_argument("--password-stdin", action="store_true", help="Lire le mot de passe sur l'entrée standard")
    for name in ("seed-public-demo", "write-demo-fixtures"):
        sub.add_parser(name).add_argument("--anchor", help="Date d'ancrage AAAA-MM-JJ (données des 60 jours précédents)")
    sub.add_parser("list-leads").add_argument("--state", choices=["NEW", "CONTACTED", "CONVERTED", "REJECTED"])
    args = parser.parse_args()
    if args.cmd == "create-pilot-user":
        pwd = sys.stdin.readline().rstrip("\n") if args.password_stdin else None
        create_pilot_user(args.email, pwd)
    elif args.cmd == "seed-public-demo":
        seed_public_demo(args.anchor)
    elif args.cmd == "list-leads":
        list_leads(args.state)
    elif args.cmd == "write-demo-fixtures":
        write_demo_fixtures(args.anchor)


if __name__ == "__main__":
    main()
