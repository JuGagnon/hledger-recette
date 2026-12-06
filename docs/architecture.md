# Structure du code : deux cadres à étendre

Le code est fait pour qu'on **ajoute** sans **modifier** : une nouvelle
banque, c'est un profil ou un petit module ; une nouvelle vue du tableau de
bord, c'est une fonction. Ce qui garantit la justesse des livres
(réconciliation, assertions, refus, anti-doublon) est écrit une seule fois et
partagé.

## Vue d'ensemble

| Couche | Fichier | Rôle | Vous y touchez ? |
|---|---|---|---|
| Orchestration | `scripts/import.py` | trouve les fichiers, route, anti-doublon, include | non |
| Cadre parser | `scripts/commun.py` (`Releve`, `Refus`, `executer`) | réconcilie, refuse, écrit, catégorise | non |
| Lecture | `scripts/parser_*.py` → `analyser()` | lit UN format de relevé | **oui** : profil, ou nouveau module |
| Règles | `regles/*.csv` | description → compte | **oui** |
| Contrôle | `scripts/invariants.py` | vérifie les livres après import | rarement |
| Données du tableau | `scripts/tableau_de_bord.py` → `calculer()` | séries mensuelles, cartes, transactions | non |
| Vues | sections (`SECTIONS`) | un bloc HTML chacune | **oui** : modules maison |

## Le cadre des parsers

```mermaid
flowchart LR
    F[fichier source] --> A["analyser(source, profil)<br/><b>votre code</b>"]
    A -->|Releve| E[executer — commun.py]
    A -.->|exception / Refus| R1[refusé −1]
    E --> C{soldes fournis ?}
    C -->|oui, Σ ≠| R2[refusé −1<br/>calcul affiché]
    C -->|oui, Σ =| W[journal + assertion]
    C -->|non| W2[journal sans assertion]
    W --> I[import.py : log + include]
    W2 --> I
```

Un parser expose deux fonctions, toujours les mêmes :

```python
def analyser(source: Path, profil: dict) -> Releve:   # votre code : LIRE
    ...
def convert(source, sortie, profil) -> int:           # le contrat d'import.py
    return executer(analyser, source, sortie, profil)
```

`Releve` contient les `Mouvement` (date, description, montant en signe des
livres) et, si le relevé les imprime, `date_fin`, `solde_debut` et
`solde_fin`. Fournir les soldes est ce qui rend un parser **sûr** : sans
eux, une ligne oubliée passe inaperçue ; avec eux, le fichier est refusé et
le solde final devient une assertion vérifiée par `hledger check` à chaque
exécution.

Dans `analyser()`, au moindre doute, levez `Refus("raison")` (ou laissez
passer une `ValueError`) : le fichier n'est pas journalisé et sera retenté
au prochain import.

Trois façons d'ajouter une source, de la plus simple à la plus libre :

1. **Un profil** pour `parser_csv_banque` (CSV) ou `parser_pdf_carte` (PDF
   de carte, regex). Aucun code. Voir [ecrire_un_parser.md](ecrire_un_parser.md).
2. **Copier `modeles/parser_modele.py`** dans `scripts/` et remplir ses trois
   blocs « À ADAPTER » : motifs, extraction du texte, lecture.
3. **Un module de zéro**, tant qu'il expose `analyser()` et `convert()`.

Dans tous les cas, la mise au point se fait sans rien écrire :

```bash
python3 scripts/essayer_parser.py chemin/vers/releve.pdf
```

Ce script affiche chaque mouvement lu, le compte que les règles lui donnent
(`?` = aucune règle), la réconciliation et l'assertion qui serait écrite.

## Le cadre du tableau de bord

```mermaid
flowchart LR
    L[livres<br/>main.journal] --> C["calculer(cfg) → d"]
    C --> S1[tuiles] & S2[mois] & S3[cartes] & S4["section maison<br/><b>votre code</b>"]
    S1 & S2 & S3 & S4 --> P["page(d, corps)"] --> H[tableau_de_bord.html]
```

- `calculer()` lit les livres **une fois** et prépare `d` : mois affichés,
  revenus et dépenses par mois, catégories, cartes, et toutes les
  transactions (`d["txs"]`) pour ce que les vues de base ne calculent pas.
- Une **section** est une fonction `d → HTML`. Celles de base : `tuiles`,
  `valeur_nette`, `mois`, `categories`, `cartes`.
- `page()` enveloppe le tout (titre, styles, mode clair ou sombre).

Ajouter une vue :

1. Copier `modeles/section_modele.py` (deux exemples qui marchent :
   `a_classer` et `plus_grosses_depenses`).
2. Écrire une fonction qui retourne `bloc("Titre", html)`. Les briques
   `tuile()`, `barre()`, `argent()`, `pct()` et `svg_ligne()` gardent le style
   commun.
3. L'enregistrer dans le dict `SECTIONS` du module.
4. Dans `config.json` → `tableau_de_bord` : le chemin du module dans
   `modules`, le nom de la section dans `sections` (c'est aussi l'ordre
   d'affichage).

```json
"tableau_de_bord": {
  "modules":  ["scripts/mes_sections.py"],
  "sections": ["tuiles", "mois", "ma_vue", "cartes"]
}
```

Une section ne fait que **lire** `d` : le tableau de bord n'écrit jamais
dans les livres. Pour une donnée que les livres ne connaissent pas (valeur
d'une maison, cible d'épargne), ajoutez votre propre clé dans `config.json`
et lisez-la par `d["cfg"]`.

### Exemple complet : les paiements récurrents

`scripts/abonnements.py` est une section maison branchée dans la démo
(`"modules"`, `"sections": [… "abonnements" …]`). Il regroupe les dépenses
de `d["txs"]` par description et garde celles qui reviennent chaque mois,
chaque trimestre ou chaque année : montant, prochain prélèvement, coût
annuel, hausse de prix, paiement « variable » (électricité) ou « arrêté »
(un abonnement résilié qui ne revient plus, à vérifier). Le même fichier se
lance seul pour un rapport texte : `python3 scripts/abonnements.py`.

Réglages facultatifs dans `config.json` :

```json
"abonnements": {
  "ignorer": ["^RETRAIT GAB"],
  "min_occurrences": 3
}
```

`ignorer` écarte des descriptions par regex (un retrait mensuel au guichet
n'est pas un abonnement). La date de référence est la dernière transaction
des livres, jamais l'horloge.

Ce qu'il sait reconnaître :

- un logiciel facturé en devise, dont le montant en CAD bouge un peu avec
  le taux (ni « variable » ni fausse hausse) ;
- un changement de forfait (le nouveau prix devient le coût annuel), et
  l'ancien forfait affiché à part, arrêté ; un supplément d'usage facturé
  une fois sous le même nom ne casse pas la série ;
- deux abonnements facturés sous le même nom à des dates différentes ;
- une description qui change un peu (« Logiciel » puis « Logiciel
  (Éditeur Inc) ») : le texte entre parenthèses est ignoré ;
- un trou dans l'historique : seule compte la suite régulière la plus
  récente.

« Arrêté » se juge à la dernière date du compte qui paie : une carte dont le
relevé du mois n'est pas encore importé ne fait pas de faux arrêts. Ce
qu'il lui faut : trois paiements pour un mensuel ou un trimestriel, deux
pour un annuel (à quelques jours de la même date, montants à ±10 % ; deux
achats au même commerce à un an d'écart ne suffisent pas). Une prime
d'assurance annuelle n'apparaît donc qu'après un an de livres.

## Ce qui ne bouge pas

Quel que soit ce que vous ajoutez, ces garanties tiennent parce qu'elles
sont hors de votre code : un fichier refusé n'est jamais journalisé, un
fichier déjà importé n'est pas réimporté, un journal généré porte
l'avertissement de ne pas être édité, et `invariants.py` vérifie l'ensemble
après chaque import. Voir [principes.md](principes.md).
