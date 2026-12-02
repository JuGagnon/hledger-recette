#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Range les relevés téléchargés depuis sources/_INBOX/ au bon endroit.

Les banques donnent souvent aux téléchargements des noms inutiles
(« releve(3).pdf », un UUID…). On identifie donc le relevé par son CONTENU :
chaque règle de la section « classement » de config.json liste des chaînes
qui doivent toutes apparaître dans le texte du fichier.

    python3 scripts/classer.py             range les fichiers
    python3 scripts/classer.py --dry-run   montre ce qui serait fait
    python3 scripts/classer.py --import    range puis lance import.py

Un fichier dont le contenu est déjà rangé (même SHA-256) reste dans _INBOX
avec la mention DÉJÀ RANGÉ ; un fichier non reconnu reste avec INCONNU.
import.py ignore tout ce qui est dans _INBOX.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commun import RACINE, charger_config, chemin_cfg, nfc  # noqa: E402


def texte(p: Path) -> str:
    if p.suffix.lower() == ".pdf":
        import pdfplumber
        with pdfplumber.open(p) as pdf:
            return nfc("\n".join((pg.extract_text() or "") for pg in pdf.pages[:2]))
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return nfc(p.read_text(encoding=enc)[:20000])
        except UnicodeDecodeError:
            continue
    return ""


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def identifier(p: Path, contenu: str, regles: list):
    bas = contenu.lower()
    for r in regles:
        if p.suffix.lower() not in [e.lower() for e in r.get("extensions", [p.suffix])]:
            continue
        if all(nfc(c).lower() in bas for c in r["contient"]):
            m = re.search(r["date"], contenu)
            if not m:
                return r, None
            return r, m.groupdict()
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--import", dest="importer", action="store_true")
    args = ap.parse_args()

    cfg = charger_config()
    sources = chemin_cfg(cfg, "sources")
    inbox = sources / "_INBOX"
    if not inbox.exists():
        print(f"Rien à classer ({inbox} n'existe pas).")
        return
    deja = {sha(p): p for p in sources.rglob("*") if p.is_file() and "_INBOX" not in p.parts}

    for p in sorted(inbox.iterdir()):
        if not p.is_file() or p.name.startswith("."):
            continue
        h = sha(p)
        if h in deja:
            print(f"  DÉJÀ RANGÉ  {p.name}  (= {deja[h].relative_to(sources)})")
            continue
        regle, champs = identifier(p, texte(p), cfg.get("classement", []))
        if regle is None:
            print(f"  INCONNU     {p.name}  → ajoutez une règle « classement »")
            continue
        if champs is None:
            print(f"  SANS DATE   {p.name}  ({regle['nom']}) → vérifiez la regex « date »")
            continue
        dest_dir = sources / regle["destination"].format(**champs)
        nom = regle.get("nom_fichier", "{nom}").format(nom=p.stem, **champs) + p.suffix.lower()
        dest = dest_dir / nom
        if dest.exists():
            print(f"  CONFLIT     {p.name} → {dest.relative_to(sources)} existe déjà (contenu différent)")
            continue
        print(f"  {'(simulation) ' if args.dry_run else ''}{p.name} → {dest.relative_to(sources)}")
        if not args.dry_run:
            dest_dir.mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), str(dest))
            deja[h] = dest

    if args.importer and not args.dry_run:
        sys.stdout.flush()
        subprocess.run([sys.executable, str(RACINE / "scripts" / "import.py")])


if __name__ == "__main__":
    main()
