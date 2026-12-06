#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Génère tableau_de_bord.html — une page autonome, sans dépendance externe.

    python3 scripts/tableau_de_bord.py && open tableau_de_bord.html

Ce que les livres savent : revenus, dépenses, épargne, soldes de cartes.
Ce qu'ils ne savent pas (valeurs de marché, maison, REER de l'employeur…)
vient de config.json, section « valeur_nette » — une ligne par mois, à la main.

Structure (pour ajouter vos propres vues sans toucher à ce fichier) :

    calculer(cfg)  → d     un dict de données, calculé UNE fois : séries
                           mensuelles, catégories, cartes, et les transactions
                           brutes (d["txs"]) pour les sections maison ;
    SECTIONS[nom](d) → HTML  une fonction par bloc de la page ;
    page(d, corps) → HTML  l'enveloppe : titre, styles, clair/sombre.

L'ordre des sections vient de « tableau_de_bord.sections » (config.json).
Des sections maison se branchent par « tableau_de_bord.modules » : chaque
fichier listé expose un dict SECTIONS = {"nom": fonction}. Modèle commenté :
modeles/section_modele.py. Briques réutilisables : bloc(), tuile(),
barre(), argent(), pct(), svg_ligne().
"""
from __future__ import annotations

import html
import importlib.util
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commun import RACINE, charger_config, lire_livres  # noqa: E402

SORTIE = RACINE / "tableau_de_bord.html"
ORDRE_DEFAUT = ["tuiles", "valeur_nette", "mois", "categories", "cartes"]


def mois_de(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def argent(x, devise="$") -> str:
    v = float(x)
    s = f"{abs(v):,.0f}".replace(",", "\u202f")
    return f"{'−' if v < 0 else ''}{s}\u00a0{devise}"


def exclu(compte: str, exclus: list) -> bool:
    return any(compte == e or compte.startswith(e + ":") for e in exclus)


def calculer(cfg: dict) -> dict:
    tb = cfg.get("tableau_de_bord", {})
    exclus = tb.get("comptes_exclus", [])
    niveau = tb.get("niveau_categories", 2)
    devise = tb.get("devise", "CAD")
    txs = lire_livres(RACINE / "journal" / "main.journal")

    rev, dep = defaultdict(Decimal), defaultdict(Decimal)
    cat = defaultdict(lambda: defaultdict(Decimal))
    for t in txs:
        m = mois_de(t.date)
        for p in t.postings:
            if p.montant is None or p.devise != devise or exclu(p.compte, exclus):
                continue
            if p.compte.startswith("Revenues"):
                rev[m] -= p.montant
            elif p.compte.startswith("Expenses"):
                dep[m] += p.montant
                cat[":".join(p.compte.split(":")[:niveau])][m] += p.montant

    # « debut » : premier mois complet des livres (les mois d'avant ne
    # contiennent que des bouts de relevés et faussent le taux d'épargne).
    tous = sorted(m for m in set(rev) | set(dep) if m >= tb.get("debut", ""))
    # On écarte le mois en cours s'il n'est pas terminé.
    if tous and tous[-1] == mois_de(date.today()) and not tb.get("inclure_mois_courant"):
        tous = tous[:-1]
    mois = tous[-tb.get("mois", 12):]

    lignes = []
    for m in mois:
        e = rev[m] - dep[m]
        lignes.append({"mois": m, "revenus": rev[m], "depenses": dep[m], "epargne": e,
                       "taux": (e / rev[m] * 100) if rev[m] else None})
    tot_r = sum((l["revenus"] for l in lignes), Decimal(0))
    tot_d = sum((l["depenses"] for l in lignes), Decimal(0))
    n = max(len(mois), 1)
    categories = sorted(
        ((c, sum((v[m] for m in mois), Decimal(0)) / n) for c, v in cat.items()),
        key=lambda kv: -kv[1])

    # Cartes : solde des livres et dernière assertion (= relevé)
    cartes = {}
    for t in sorted(txs, key=lambda t: t.date):
        for p in t.postings:
            if p.compte.startswith(tb.get("prefixe_cartes", "Liabilities:CarteCredit")):
                c = cartes.setdefault(p.compte, {"solde": Decimal(0), "releve": None,
                                                 "date": None, "ok": None})
                c["solde"] += p.montant or 0
                if p.assertion is not None:
                    c["releve"], c["date"] = p.assertion, t.date
                    c["ok"] = c["solde"] == p.assertion

    vn = cfg.get("valeur_nette", [])
    return {"lignes": lignes, "tot_r": tot_r, "tot_d": tot_d, "n": n,
            "taux": (tot_r - tot_d) / tot_r * 100 if tot_r else None,
            "categories": [c for c in categories if c[1] > 0], "cartes": cartes,
            "valeur_nette": vn, "titre": tb.get("titre", "Finances personnelles"),
            "exclus": exclus,
            # Pour les sections maison :
            "mois": mois, "devise": devise, "txs": txs, "cfg": cfg}


def svg_ligne(points: list, l=640, h=180) -> str:
    if len(points) < 2:
        return "<p class='muet'>Ajoutez au moins deux mois dans « valeur_nette » (config.json).</p>"
    vals = [p["valeur"] for p in points]
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.1 or 1
    lo, hi = lo - pad, hi + pad
    xs = [40 + i * (l - 60) / (len(points) - 1) for i in range(len(points))]
    ys = [h - 25 - (v - lo) / (hi - lo) * (h - 45) for v in vals]
    chemin = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(zip(xs, ys)))
    aire = chemin + f" L{xs[-1]:.1f},{h - 25} L{xs[0]:.1f},{h - 25} Z"
    etiquettes = "".join(
        f"<text x='{x:.1f}' y='{h - 6}' text-anchor='middle'>{html.escape(p['mois'][2:])}</text>"
        for x, p in zip(xs, points) if len(points) <= 12 or points.index(p) % 3 == 0)
    pts = "".join(f"<circle cx='{x:.1f}' cy='{y:.1f}' r='3'><title>{p['mois']} : {argent(p['valeur'])}</title></circle>"
                  for x, y, p in zip(xs, ys, points))
    return (f"<svg viewBox='0 0 {l} {h}' class='courbe' role='img' aria-label='Valeur nette'>"
            f"<path d='{aire}' class='aire'/><path d='{chemin}' class='trait'/>{pts}{etiquettes}</svg>")


def pct(x) -> str:
    return "—" if x is None else f"{x:.0f}\u00a0%"


def concorde(c: dict) -> str:
    if c["ok"] is None:
        return "—"
    return "✓" if c["ok"] else '<span class="neg">écart</span>'


# ── Briques ──────────────────────────────────────────────────────────────────

def bloc(titre: str, contenu: str) -> str:
    """Un encadré de la page, avec son titre."""
    return f"<section><h2>{html.escape(titre)}</h2>{contenu}</section>"


def tuile(libelle: str, valeur: str, sous: str = "") -> str:
    """Un chiffre clé (à placer dans <div class="tuiles">…</div>)."""
    return (f'<div class="tuile"><div class="lib">{libelle}</div>'
            f'<div class="val">{valeur}</div><div class="sous">{sous}</div></div>')


def barre(fraction: float, classe: str = "dep") -> str:
    """Barre horizontale proportionnelle (0 à 1) ; classe « rev » ou « dep »."""
    return f'<span class="b {classe}" style="width:{max(0.0, min(fraction, 1.0)) * 100:.1f}%"></span>'


# ── Sections ─────────────────────────────────────────────────────────────────
# Une section = une fonction d → HTML, enregistrée sous un nom. Ce nom sert
# dans « tableau_de_bord.sections » pour choisir et ordonner les blocs.

SECTIONS = {}


def section(nom: str):
    def enregistrer(f):
        SECTIONS[nom] = f
        return f
    return enregistrer


@section("tuiles")
def s_tuiles(d: dict) -> str:
    vn = d["valeur_nette"]
    vn_txt = argent(vn[-1]["valeur"]) if vn else "—"
    vn_delta = ""
    if len(vn) >= 2:
        delta = vn[-1]["valeur"] - vn[max(0, len(vn) - 13)]["valeur"]
        vn_delta = f"<span class='{'pos' if delta >= 0 else 'neg'}'>{'+' if delta >= 0 else ''}{argent(delta)}</span> sur {min(12, len(vn) - 1)} mois"
    dettes = sum((c["solde"] for c in d["cartes"].values()), Decimal(0))
    vn_sous = vn_delta or (vn[-1]["mois"] if vn else "config.json → valeur_nette")
    tuiles = [
        tuile("Valeur nette", vn_txt, vn_sous),
        tuile("Taux d'épargne", pct(d["taux"]), f"{d['n']} derniers mois complets"),
        tuile("Dépenses / mois", argent(d["tot_d"] / d["n"]), "moyenne, hors comptes exclus"),
        tuile("Cartes de crédit", argent(-dettes), "solde dû selon les livres"),
    ]
    return '\n    <div class="tuiles">\n      ' + "\n      ".join(tuiles) + "\n    </div>"


@section("valeur_nette")
def s_valeur_nette(d: dict) -> str:
    return bloc("Valeur nette", svg_ligne(d["valeur_nette"]))


@section("mois")
def s_mois(d: dict) -> str:
    lignes = d["lignes"]
    max_flux = max([float(max(l["revenus"], l["depenses"])) for l in lignes] or [1]) or 1
    rangs = "".join(f"""
      <tr><td>{l['mois']}</td>
        <td class="num">{argent(l['revenus'])}</td><td class="num">{argent(l['depenses'])}</td>
        <td class="num {'pos' if l['epargne'] >= 0 else 'neg'}">{argent(l['epargne'])}</td>
        <td class="num">{pct(l['taux'])}</td>
        <td class="barres">{barre(float(l['revenus']) / max_flux, 'rev')}
            {barre(float(l['depenses']) / max_flux, 'dep')}</td></tr>"""
                    for l in reversed(lignes))
    return bloc("Mois par mois",
                '<div class="muet leg"><span class="rev"></span>revenus<span class="dep"></span>dépenses</div>\n'
                '<table><thead><tr><th>Mois</th><th class="num">Revenus</th><th class="num">Dépenses</th>'
                '<th class="num">Épargne</th><th class="num">Taux</th><th></th></tr></thead>'
                f"<tbody>{rangs}</tbody></table>")


@section("categories")
def s_categories(d: dict) -> str:
    max_cat = float(d["categories"][0][1]) if d["categories"] else 1
    cats = "".join(f"""
      <div class="cat"><span class="nom">{html.escape(c.split(':', 1)[-1])}</span>
        <span class="piste">{barre(float(v) / max_cat)}</span>
        <span class="num">{argent(v)}</span></div>""" for c, v in d["categories"])
    return bloc("Dépenses par catégorie — moyenne mensuelle",
                cats or "<p class='muet'>Aucune dépense.</p>")


@section("cartes")
def s_cartes(d: dict) -> str:
    cartes = "".join(f"""
      <tr><td>{html.escape(nom.split(':', 2)[-1])}</td><td class="num">{argent(-c['solde'])}</td>
        <td class="num">{argent(-c['releve']) if c['releve'] is not None else '—'}</td>
        <td>{c['date'] or '—'}</td>
        <td>{concorde(c)}</td></tr>"""
                     for nom, c in sorted(d["cartes"].items()))
    return bloc("Cartes de crédit",
                '<table><thead><tr><th>Carte</th><th class="num">Livres</th><th class="num">Dernier relevé</th>'
                f"<th>Date</th><th>Concorde</th></tr></thead><tbody>{cartes}</tbody></table>\n"
                "<p class=\"muet\">« Livres » inclut les achats postérieurs au dernier relevé ; "
                "« Concorde » compare les livres au relevé à la date du relevé.</p>")


def charger_modules(cfg: dict) -> dict:
    """Sections maison : chaque fichier de « tableau_de_bord.modules » expose
    SECTIONS = {"nom": fonction(d) → HTML}."""
    sections = dict(SECTIONS)
    for rel in cfg.get("tableau_de_bord", {}).get("modules", []):
        chemin = RACINE / rel
        spec = importlib.util.spec_from_file_location("section_" + chemin.stem, chemin)
        module = importlib.util.module_from_spec(spec)
        # Inscrit avant exécution : une dataclass du module en a besoin.
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        sections.update(getattr(module, "SECTIONS", {}))
    return sections


# ── La page ──────────────────────────────────────────────────────────────────

def page(d: dict, corps: str) -> str:
    exclus = ", ".join(html.escape(e) for e in d["exclus"]) or "aucun"
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(d['titre'])}</title>
<style>
:root{{--fond:#f7f6f3;--carte:#fff;--texte:#1d1d1f;--muet:#6e6e73;--ligne:#e4e2dd;--rev:#3d7a5a;--dep:#c4683f;--accent:#2f5d8a}}
@media (prefers-color-scheme:dark){{:root{{--fond:#161616;--carte:#202020;--texte:#ececec;--muet:#9a9a9a;--ligne:#333;--rev:#6fb58e;--dep:#e08a62;--accent:#7aa7d6}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--fond);color:var(--texte);font:15px/1.5 -apple-system,system-ui,"Segoe UI",sans-serif}}
main{{max-width:980px;margin:0 auto;padding:32px 20px 60px}}h1{{font-size:26px;margin:0}}h2{{font-size:16px;margin:0 0 14px;color:var(--muet);font-weight:600;text-transform:uppercase;letter-spacing:.04em}}
.muet,.sous{{color:var(--muet);font-size:13px}}section{{background:var(--carte);border:1px solid var(--ligne);border-radius:12px;padding:20px;margin-top:18px}}
.tuiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;margin-top:22px}}
.tuile{{background:var(--carte);border:1px solid var(--ligne);border-radius:12px;padding:16px}}.lib{{color:var(--muet);font-size:13px}}.val{{font-size:26px;font-weight:650;margin:2px 0;font-variant-numeric:tabular-nums}}
table{{width:100%;border-collapse:collapse}}td,th{{padding:7px 6px;border-bottom:1px solid var(--ligne);text-align:left}}th{{color:var(--muet);font-weight:500;font-size:13px}}
.num{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}.pos{{color:var(--rev)}}.neg{{color:var(--dep)}}
.barres{{width:30%}}.b{{display:block;height:6px;border-radius:3px;margin:2px 0}}.rev{{background:var(--rev)}}.dep{{background:var(--dep)}}
.cat{{display:grid;grid-template-columns:170px 1fr 100px;gap:12px;align-items:center;padding:5px 0}}.piste{{background:var(--ligne);border-radius:3px}}.piste .b{{margin:0;height:10px}}
.courbe{{width:100%;height:auto}}.courbe .trait{{fill:none;stroke:var(--accent);stroke-width:2.5}}.courbe .aire{{fill:var(--accent);opacity:.1}}.courbe circle{{fill:var(--accent)}}.courbe text{{fill:var(--muet);font-size:11px}}
.leg span{{display:inline-block;width:10px;height:10px;border-radius:2px;margin:0 4px 0 12px;vertical-align:-1px}}
</style></head><body><main>
<h1>{html.escape(d['titre'])}</h1>
<div class="muet">Généré le {date.today().isoformat()} · comptes exclus des vues : {exclus}</div>
{corps}
</main></body></html>"""


def rendre(d: dict, sections: dict, ordre: list) -> str:
    blocs = []
    for nom in ordre:
        if nom not in sections:
            print(f"  ⚠️  section inconnue « {nom} » (connues : {', '.join(sorted(sections))})")
            continue
        blocs.append(sections[nom](d))
    return page(d, "\n".join(blocs))


def main():
    cfg = charger_config()
    ordre = cfg.get("tableau_de_bord", {}).get("sections", ORDRE_DEFAUT)
    SORTIE.write_text(rendre(calculer(cfg), charger_modules(cfg), ordre), encoding="utf-8")
    print(f"→ {SORTIE}")


if __name__ == "__main__":
    main()
