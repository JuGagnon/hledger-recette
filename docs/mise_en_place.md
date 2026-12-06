# Mise en place : de la démo à vos comptes

Comptez une soirée pour le premier compte, puis une heure par institution.

## 1. Créer votre copie privée

Ne forkez pas ce dépôt sur GitHub pour y mettre vos données : un fork d'un
dépôt public est public. Faites une copie locale qui n'a pas de remote public :

```bash
git clone <ce-dépôt> ~/finances && cd ~/finances
git remote remove origin             # plus aucun lien vers le dépôt public
```

Ouvrez ensuite `.gitignore` et **retirez le bloc « DONNÉES PERSONNELLES »**.
Dans votre copie privée, vous **voulez** versionner `imported/`,
`import_log.json`, `journal/imports.journal`, `config.json` et vos journaux.
C'est l'historique git qui vous sert de sauvegarde (principe n° 1).

Si vous voulez une sauvegarde distante, prenez un dépôt **privé** (GitHub,
GitLab, Gitea auto-hébergé) ou un disque chiffré. Les relevés PDF eux-mêmes
peuvent rester hors du dépôt (`chemins.sources` peut pointer n'importe où).

Supprimez les données de démo :

```bash
rm -rf exemples/sources imported import_log.json journal/imports.journal tableau_de_bord.html
```

## 2. Organiser les relevés sources

```
sources/
├── _INBOX/                          téléchargements bruts, à ranger
└── 2026/
    ├── Comptes/MaBanque/            cheque_2026-01.csv …
    ├── Cartes/MaCarte/              releve_2026-01.pdf …
    └── Placements/MonCourtier/
```

Les sources sont en **lecture seule** : on ne modifie jamais un relevé. Dans
`config.json`, `chemins.sources` pointe vers ce dossier.

## 3. Plan comptable

Éditez `journal/main.journal`. Gardez une hiérarchie à 2 ou 3 niveaux
(`Expenses:Alimentation:Epicerie`). Le tableau de bord regroupe au niveau 2.
Déclarez chaque compte avec `account` : `hledger check --strict` repérera
alors une faute de frappe dans une règle.

Les noms de comptes sont libres : rien dans le code n'en dépend, sauf ceux
que vous indiquez dans `config.json` (`compte`, `compte_tampon`,
`comptes_exclus`, `prefixe_cartes`) et dans les règles.

## 4. Premier compte : le compte chèque (CSV)

1. Téléchargez un mois en CSV. Ouvrez-le dans un éditeur de texte (pas un
   tableur) : notez l'encodage, le séparateur, les noms de colonnes, le
   format de date, le séparateur décimal.
2. Ajoutez un profil dans `config.json → profils`, d'après `banque_exemple_cheque`.
3. Ajoutez une route dans `config.json → sources` (motif glob relatif au dossier sources).
4. Testez sans rien écrire dans les livres :
   ```bash
   python3 scripts/parser_csv_banque.py sources/2026/Comptes/MaBanque/cheque_2026-01.csv mon_profil
   ```
5. Comparez le total au relevé.

## 5. Les cartes de crédit (PDF)

Voir [ecrire_un_parser.md](ecrire_un_parser.md). En bref : on lance
`parser_pdf_carte.py releve.pdf mon_profil`, qui affiche le texte extrait et
marque `TX` les lignes reconnues, et on ajuste la regex jusqu'à « OK ».

## 6. Soldes d'ouverture

Pour chaque compte, la veille du premier relevé importé, ajoutez dans
`journal/ouvertures_ajustements.journal` le solde lu sur ce premier relevé
(solde précédent pour une carte). Sans ça, les assertions de solde échouent,
et c'est normal.

## 7. Premier import

```bash
git add -A && git commit -m "Configuration initiale"
python3 scripts/import.py
python3 scripts/invariants.py
git add -A && git commit -m "Import initial"
```

## 8. Catégoriser

Commencez par les paiements de cartes et les virements internes. Faites
ensuite le reste par ordre de montant décroissant. Voir [categorisation.md](categorisation.md).
Visez « Divers < 5 % des dépenses », pas zéro.

## 9. Le reste à votre rythme

- talons de paie (brut, impôts, cotisations : pour un vrai taux d'épargne) ;
- comptes de placement (virements entrants et sortants ; les valeurs de marché vont dans `valeur_nette`) ;
- `classer.py` dès que les téléchargements s'accumulent ;
- les paiements récurrents (`python3 scripts/abonnements.py`) ; écartez les faux positifs par `abonnements.ignorer` dans `config.json` ;
- le [module fiscal](fiscal.md) pour vos placements : PBR, gains en capital, quoi vendre avant le 31 décembre ;
- vos propres vues du tableau de bord, et des parsers pour les formats coriaces : voir [architecture.md](architecture.md).

Chaque nouvelle source suit le même cycle : profil → test isolé → route →
commit → import → invariants → commit.
