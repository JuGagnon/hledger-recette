#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Script maître d'importation.

Parcourt le dossier des relevés sources, envoie chaque nouveau fichier au
parser désigné par la config (section « sources »), écrit un journal par
relevé dans imported/ et l'inclut dans journal/imports.journal.

    python3 scripts/import.py              importe les nouveaux fichiers
    python3 scripts/import.py --dry-run    montre ce qui serait importé
    python3 scripts/import.py --force      réimporte tout (après correction d'un parser
                                           ou des règles de catégorisation)
    python3 scripts/import.py --status     résumé des fichiers déjà importés

Anti-doublon : import_log.json, indexé par chemin RELATIF au dossier sources,
retient le SHA-256 de chaque fichier importé. Un fichier inchangé est sauté ;
un même contenu sous un autre nom (re-téléchargement) aussi.

import_log.json, imported/ et journal/imports.journal sont COUPLÉS :
on les committe et on les restaure ensemble, jamais un seul.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import importlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commun import RACINE, charger_config, chemin_cfg, nfc  # noqa: E402

IMPORTED = RACINE / "imported"
JOURNAL_IMPORTS = RACINE / "journal" / "imports.journal"
IMPORT_LOG = RACINE / "import_log.json"
EXTENSIONS = {".csv", ".pdf", ".xlsx", ".ofx", ".qfx"}


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for bloc in iter(lambda: f.read(65536), b""):
            h.update(bloc)
    return h.hexdigest()


def charger_log() -> dict:
    return json.loads(IMPORT_LOG.read_text(encoding="utf-8")) if IMPORT_LOG.exists() else {}


def sauver_log(log: dict):
    IMPORT_LOG.write_text(json.dumps(dict(sorted(log.items())), indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")


def route(rel: str, cfg: dict):
    """Première route de la config dont le motif correspond au chemin relatif."""
    for r in cfg["sources"]:
        if fnmatch.fnmatch(rel.lower(), nfc(r["motif"]).lower()):
            return r
    return None


def assurer_journal_imports():
    """main.journal inclut imports.journal : il doit exister, même vide."""
    if not JOURNAL_IMPORTS.exists():
        JOURNAL_IMPORTS.write_text("; GÉNÉRÉ par import.py — un include par relevé importé.\n",
                                   encoding="utf-8")


def ajouter_include(sortie: Path, dry_run: bool):
    assurer_journal_imports()
    ligne = "include " + nfc(str(Path("..") / sortie.relative_to(RACINE)))
    existantes = {nfc(l.strip()) for l in JOURNAL_IMPORTS.read_text(encoding="utf-8").splitlines()}
    if ligne in existantes or dry_run:
        return
    with open(JOURNAL_IMPORTS, "a", encoding="utf-8") as f:
        f.write(ligne + "\n")


# Ce que l'import peut modifier, et donc ce qui doit être committé avant.
# Les relevés sources n'en font pas partie : classer.py y ajoute des fichiers.
FICHIERS_LIVRES = ["journal", "imported", "import_log.json", "regles", "scripts", "config.json"]


def arbre_git_propre() -> bool:
    """Règle n° 1 : on committe les livres AVANT d'importer, pour pouvoir revenir en arrière."""
    try:
        r = subprocess.run(["git", "status", "--porcelain", "--"] + FICHIERS_LIVRES, cwd=RACINE,
                           capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        print("  ℹ️  Pas de dépôt git : aucune sauvegarde automatique possible. "
              "Recommandé : git init && git commit.")
        return True
    return not r.stdout.strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--ignorer-git", action="store_true",
                    help="importer même si l'arbre git n'est pas propre (déconseillé)")
    args = ap.parse_args()

    cfg = charger_config()
    sources = chemin_cfg(cfg, "sources")
    log = charger_log()

    if args.status:
        total = sum(v.get("transactions", 0) for v in log.values())
        print(f"{len(log)} fichiers importés, {total} transactions")
        for k, v in sorted(log.items()):
            print(f"  {v['importe_le']}  {v['transactions']:>4} tx  {k}")
        return

    if not args.dry_run and not args.ignorer_git and not arbre_git_propre():
        sys.exit("  ⛔ Livres non committés (journal/, imported/, regles/…). Committez d'abord (git add -A && git commit), "
                 "puis relancez. (--ignorer-git pour passer outre.)")

    fichiers = sorted(p for p in sources.rglob("*")
                      if p.is_file() and p.suffix.lower() in EXTENSIONS
                      and "_INBOX" not in p.parts and not p.name.startswith("."))
    stats = {"importe": 0, "a_jour": 0, "vide": 0, "erreur": 0, "non_route": 0, "tx": 0}
    non_routes = []
    hash_connus = {v["hash"]: k for k, v in log.items()}

    for f in fichiers:
        rel = nfc(f.relative_to(sources).as_posix())
        r = route(rel, cfg)
        if r is None:
            stats["non_route"] += 1
            non_routes.append(rel)
            continue
        h = sha256(f)
        if not args.force:
            if log.get(rel, {}).get("hash") == h:
                stats["a_jour"] += 1
                continue
            if h in hash_connus and hash_connus[h] != rel:
                print(f"  ⏭️  {rel} : même contenu déjà importé sous {hash_connus[h]}")
                stats["a_jour"] += 1
                continue
        sortie = IMPORTED / Path(rel).with_suffix(".journal")
        if args.dry_run:
            print(f"  → {rel}  ({r['parser']} / {r['profil']})")
            continue

        module = importlib.import_module(r["parser"])
        try:
            n = module.convert(f, sortie, cfg["profils"][r["profil"]])
        except Exception as e:  # un parser ne doit jamais faire tomber tout l'import
            print(f"  ❌ {rel} : {type(e).__name__}: {e}")
            n = -1
        if n < 0:
            stats["erreur"] += 1  # NON journalisé : sera retenté
            continue
        log[rel] = {"hash": h, "importe_le": datetime.now().strftime("%Y-%m-%d"),
                    "sortie": nfc(sortie.relative_to(RACINE).as_posix()), "transactions": n}
        hash_connus[h] = rel
        if n == 0:
            stats["vide"] += 1
            continue
        ajouter_include(sortie, args.dry_run)
        stats["importe"] += 1
        stats["tx"] += n

    if not args.dry_run:
        sauver_log(log)
        assurer_journal_imports()

    print(f"\n  Importés : {stats['importe']} fichiers ({stats['tx']} transactions)")
    print(f"  À jour : {stats['a_jour']}   Vides : {stats['vide']}   Erreurs : {stats['erreur']}")
    if non_routes:
        print(f"  Non routés ({len(non_routes)}) — ajoutez une route dans config.json « sources » :")
        for rel in non_routes:
            print(f"    • {rel}")
    if stats["erreur"]:
        print("\n  ⚠️  Des fichiers ont été refusés. Un ⚠️ n'est JAMAIS ignoré : corrigez, puis relancez.")
    print("\n  Ensuite : python3 scripts/invariants.py")


if __name__ == "__main__":
    main()
