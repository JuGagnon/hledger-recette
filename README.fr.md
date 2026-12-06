# hledger-recette

🇬🇧 [English version](README.md)

**Une recette pour tenir ses finances personnelles en texte brut** : les relevés
PDF/CSV de vos banques sont convertis par de petits parsers Python en
journaux [hledger](https://hledger.org), contrôlés par des invariants, puis
résumés dans un tableau de bord HTML autonome.

Ce dépôt n'est pas un logiciel clé en main, mais une **méthode** éprouvée
sur plusieurs années de relevés réels. Il contient du code qui marche et une
démo complète sur des données fictives, que vous adapterez à vos banques.

```mermaid
flowchart LR
    A[Relevés PDF / CSV<br/>téléchargés] -->|classer.py| B[sources/AAAA/type/institution]
    B -->|import.py<br/>+ parsers| C[imported/*.journal<br/>un par relevé]
    C --> D[journal/main.journal]
    M[journaux manuels<br/>ouvertures, ajustements] --> D
    D -->|invariants.py<br/>hledger check| E{OK ?}
    E -->|oui| F[tableau_de_bord.py] --> G[tableau_de_bord.html]
    E -->|non| H[git restore<br/>corriger le parser]
```

## Pourquoi cette approche

- **Vos données restent chez vous.** Pas d'agrégateur, pas de mot de passe
  bancaire confié à un tiers : vous téléchargez vos relevés, le reste est local.
- **Texte brut + git** : chaque changement est visible dans un diff et
  réversible. Une erreur de catégorisation, c'est un `git restore`.
- **Le relevé fait foi.** Chaque relevé de carte est réconcilié au cent
  près, et son solde final est écrit comme *assertion* hledger : si les
  livres s'écartent du relevé, `hledger check` échoue.
- **Les journaux générés ne s'éditent jamais.** On corrige le parser ou une
  règle, puis on réimporte. Les livres sont donc toujours reproductibles à
  partir des relevés.

## Démarrage rapide (5 minutes, données fictives)

Prérequis : Python ≥ 3.8 et, en option, [hledger](https://hledger.org/install.html).

```bash
git clone <ce-dépôt> mes-finances && cd mes-finances
python3 -m pip install -r requirements.txt     # pdfplumber
cp config.example.json config.json
python3 scripts/import.py                      # 6 relevés fictifs → 50 transactions
python3 scripts/invariants.py                  # ✅ Tous les invariants tiennent.
python3 scripts/tableau_de_bord.py && open tableau_de_bord.html
hledger -f journal/main.journal bal -M --depth 2   # si hledger est installé
```

Puis :

```bash
python3 scripts/verifier_regles.py             # ce qui tombe encore dans Divers
python3 scripts/abonnements.py                 # paiements récurrents, coût annuel, hausses
python3 exemples/generer_exemples.py --inbox   # 2 « téléchargements » mal nommés
python3 scripts/classer.py --import            # rangés par leur contenu, puis importés
git clean -fdX && git clean -fd exemples/      # remettre la démo à zéro
```

Et pour vos placements, le module fiscal (gains en capital, perte apparente,
quoi vendre avant le 31 décembre) :

```bash
python3 scripts/fiscal_calculer.py --dossier exemples/fiscal --annee 2026 --au 2026-12-07 --brouillon
python3 -m unittest discover -s tests -t .     # tests unitaires
```

## Structure

```
├── config.example.json      chemins, routes fichier → parser, profils de banques,
│                            règles de classement, valeur nette (hors-livres)
├── regles/categorisation.csv   motif regex → compte (la première règle gagne)
├── journal/
│   ├── main.journal         devises, plan comptable, include
│   ├── ouvertures_ajustements.journal   soldes d'ouverture, relevés manquants
│   └── imports.journal      GÉNÉRÉ : un include par relevé importé
├── imported/                GÉNÉRÉ : un .journal par relevé (ne jamais éditer)
├── import_log.json          GÉNÉRÉ : anti-doublon (SHA-256 de chaque relevé)
├── scripts/
│   ├── commun.py            montants, catégorisation, écriture/lecture des journaux
│   ├── parser_csv_banque.py export CSV de compte bancaire (piloté par profil)
│   ├── parser_pdf_carte.py  relevé PDF de carte, regex + réconciliation + assertion
│   ├── essayer_parser.py    mise au point d'un parser sur un fichier, sans rien écrire
│   ├── import.py            script maître (routage, anti-doublon, include)
│   ├── classer.py           range _INBOX/ en reconnaissant le CONTENU des fichiers
│   ├── invariants.py        contrôles après chaque import
│   ├── verifier_regles.py   aide à vider Expenses:Divers
│   ├── tableau_de_bord.py   page HTML autonome
│   ├── abonnements.py       paiements récurrents (section du tableau de bord + rapport texte)
│   ├── fiscal/              module fiscal : PBR, perte apparente, déclencheurs (fonctions pures)
│   ├── fiscal_calculer.py   gains en capital de l'année + quoi faire avant le 31 décembre
│   └── fiscal_taux.py       taux de change de la Banque du Canada (seul accès réseau)
├── fiscal/parametres/       calendriers de bourse, taux d'inclusion (à relire chaque année)
├── modeles/                 squelettes à copier : parser_modele.py, section_modele.py
├── exemples/                générateur + relevés fictifs (Banque Exemple, Carte Exemple),
│                            exemples/fiscal/ : placements fictifs (Courtier Exemple)
├── tests/                   tests unitaires : python3 -m unittest discover -s tests -t .
├── docs/                    la méthode en détail (voir ci-dessous)
└── CLAUDE.md.example        consignes pour travailler avec un assistant IA
```

## La documentation

| Document | Pour |
|---|---|
| [docs/principes.md](docs/principes.md) | **À lire en premier.** Les règles qui évitent le double comptage et les livres faux. |
| [docs/mise_en_place.md](docs/mise_en_place.md) | Passer de la démo à vos propres comptes, étape par étape. |
| [docs/architecture.md](docs/architecture.md) | La structure du code : ajouter une banque ou une vue du tableau de bord sans rien casser. |
| [docs/ecrire_un_parser.md](docs/ecrire_un_parser.md) | Profils CSV/PDF, contrat d'un parser, mise au point des regex. |
| [docs/categorisation.md](docs/categorisation.md) | Écrire les règles, vider Divers, recatégoriser sans rien casser. |
| [docs/routine_mensuelle.md](docs/routine_mensuelle.md) | Les 10 minutes par mois une fois tout en place. |
| [docs/notes_institutions.md](docs/notes_institutions.md) | Pièges connus de relevés de banques canadiennes. |
| [docs/fiscal.md](docs/fiscal.md) | Module fiscal : PBR, gains en capital, perte apparente, déclencheurs de fin d'année. |
| [docs/travailler_avec_une_ia.md](docs/travailler_avec_une_ia.md) | Faire écrire parsers et règles par un assistant (Claude Code, etc.). |

## ⚠️ Vos données ne vont PAS dans ce dépôt public

Ce dépôt est un **gabarit**. Vos vrais livres vivent dans une copie
**privée**, sans remote public. Le `.gitignore` fourni exclut d'office relevés,
journaux générés et `config.json`. Voir [docs/mise_en_place.md](docs/mise_en_place.md#1-créer-votre-copie-privée).

## Licence

MIT — voir [LICENSE](LICENSE). Aucune garantie : ce n'est pas un conseil
financier, et c'est à vous de vérifier vos chiffres (c'est précisément ce que
la méthode vous aide à faire).
