# Module fiscal : gains en capital et fin d'année

Ce module calcule, pour vos comptes de placement canadiens, le **prix de base
rajusté** (PBR) de chaque titre, les **gains et pertes en capital** de
l'année, la **perte apparente**, et ce qu'il reste à faire avant le
31 décembre : quels titres vendre à perte, à partir de quand, et jusqu'à
quel jour.

> **Estimation traçable, pas un avis fiscal.** Chaque nombre dit d'où il
> vient et à quel point il est sûr. Les feuillets (T5008, RL-18) et les avis
> de cotisation font foi. En cas de doute, consultez un professionnel.

## Essayer sur la démo

```bash
python3 scripts/fiscal_calculer.py --dossier exemples/fiscal --annee 2026 --au 2026-12-07 --brouillon
```

La démo (`exemples/fiscal/`, données fictives d'un *Courtier Exemple*)
contient un compte non enregistré et un CELI, et montre tous les cas : un
gain sur une position d'ouverture estimée, une perte en partie **perdue**
parce que le titre a été racheté au CELI dans la fenêtre, une perte
**reportée dans le PBR** d'un rachat, une option d'achat expirée, des DRIP,
un remboursement de capital. Le rapport se termine par les trois
déclencheurs de fin d'année ; le détail part dans
`exemples/fiscal/sorties/fiscal_2026.json`.

`--au` est obligatoire : le calcul ne lit jamais l'horloge, donc le même
dossier donne le même résultat aujourd'hui et dans un an. `--brouillon`
autorise les paramètres que personne n'a encore relus (voir
[plus bas](#des-paramètres-relus-par-un-humain)).

## Ce que le module fait, et ce qu'il ne fait pas

| Fait | Pas encore (sections `non_implemente` du JSON) |
|---|---|
| PBR moyen par titre, tous comptes non enregistrés confondus | Dividendes, intérêts, distributions |
| Gains et pertes en capital, en CAD, à la date de règlement | Frais de placement déductibles |
| Perte apparente, y compris par un CELI, un REER ou une personne affiliée | Plafonds CELI / REER |
| Options **achetées** (achat, vente, expiration) | Options vendues, exercice, assignation (bloquées) |
| Remboursement de capital, regroupement, fractionnement, échange | Formulaire T1135, cryptoactifs |
| Rapprochement des quantités avec les relevés | Rapprochement avec les feuillets |
| Déclencheurs D1, D5, D6 | Autres déclencheurs (cotisations, impôt minimum…) |

## Les fichiers d'entrée

Le module ne connaît aucun courtier. Vos relevés sont d'abord traduits
(à la main, par un parser ou par une IA) en quelques fichiers CSV
**canoniques**, dans un dossier à vous : par défaut `fiscal/donnees/`,
ignoré par git dans le dépôt public. Dans votre copie privée, versionnez-le.

### `comptes.csv` (obligatoire)

| colonne | contenu |
|---|---|
| `compte` | nom libre, le même partout (`Courtier:Marge`) |
| `regime` | `non_enregistre`, `celi`, `reer`, `celiapp`, `ferr`, `cri`, `frv`, `reee`, `rpdb` ou `affilie` |

Seuls les comptes `non_enregistre` ont un PBR. Les autres servent à la perte
apparente : déclarez-les tous, sinon un rachat au CELI passera inaperçu.
`affilie` désigne le compte d'une personne affiliée (conjoint, société que
vous contrôlez) si vous en connaissez les achats.

### `operations.csv` (obligatoire)

| colonne | contenu |
|---|---|
| `date_operation` | jour de l'opération : sert au **taux de change** |
| `date_reglement` | jour du règlement : date **fiscale**. Vide pour un achat, une vente ou une expiration : calculée avec le calendrier du marché (T+1) |
| `compte` | un compte de `comptes.csv` |
| `evt` | voir ci-dessous |
| `titre` | symbole ; option : `SOUS-JACENT\|C\|EXERCICE\|AAAA-MM-JJ` (`P` pour une option de vente) |
| `quantite` | parts ou contrats, **positive** |
| `devise` | `CAD`, `USD`… |
| `montant` | montant **brut**, positif, sans les frais (prime totale pour une option) |
| `frais` | commission, positive |
| `ratio` | regroupement ou fractionnement : nouvelle quantité ÷ ancienne |
| `titre_nouveau`, `decision` | échange : le titre reçu, et `roulement` (report d'impôt) ou `disposition` (imposable ; `montant` = juste valeur marchande) |
| `statut` | `confirme` par défaut ; `estime` si le chiffre ne vient pas d'un relevé |
| `note` | libre |

Valeurs de `evt` : `achat`, `vente`, `distribution_reinvestie` (DRIP),
`rc` (remboursement de capital, `quantite` 0), `regroupement`,
`fractionnement`, `echange`, `transfert_nature_entrant`,
`transfert_nature_sortant`, `expiration`.

Le sens vient de `evt`, jamais du signe : une quantité ou un montant négatif
est refusé.

### Fichiers facultatifs

| fichier | colonnes | sert à |
|---|---|---|
| `ouvertures.csv` | `date,compte,titre,quantite,pbr_cad,statut,note` | positions détenues avant vos premières opérations, PBR total en CAD |
| `avoirs.csv` | `date,compte,titre,quantite,valeur_cad` | positions de vos relevés : rapprochement des quantités, valeurs de marché |
| `achats_periodiques.csv` | `compte,titre,frequence,fin,drip` | achats programmés, à suspendre avant une vente à perte |
| `saisies.json` | `aucune_personne_affiliee`, `taux_marginal`, `marches` | voir ci-dessous |
| `taux/USD_CAD.csv` | `date,taux` | taux de la Banque du Canada : `python3 scripts/fiscal_taux.py 2026` |

`saisies.json` :

```json
{
 "aucune_personne_affiliee": true,
 "taux_marginal": "0.37",
 "marches": {"EXQ": "us"}
}
```

- `aucune_personne_affiliee` : sans cette déclaration, toute perte reste
  `provisoire`, puisqu'un achat de votre conjoint peut la rendre apparente.
- `taux_marginal` : taux marginal combiné (fédéral + provincial) ; sans lui,
  D1 liste les pertes sans chiffrer l'économie d'impôt.
- `marches` : par défaut, un titre en USD ou une option se négocie aux
  États-Unis, le reste au Canada. Corrigez ici un titre interlisté.

## Les règles appliquées

**PBR moyen.** Le PBR d'un titre est le coût moyen de toutes les parts
détenues dans *l'ensemble* de vos comptes non enregistrés. Un achat coûte
`montant + frais` ; une vente retire `PBR × quantité vendue / quantité
détenue`. Une vente en devise est convertie au taux du jour de l'opération.

**Date de règlement.** Une vente compte pour l'année de son règlement, pas
de son opération. La fenêtre de perte apparente se compte aussi en dates de
règlement.

**Perte apparente.** Pour une vente à perte réglée le jour J :
S = quantité vendue, P = quantité acquise dans [J − 30, J + 30] dans
*tous* vos comptes (CELI et REER compris) et chez une personne affiliée,
B = quantité détenue à J + 30. La perte refusée vaut
`perte × min(S, P, B) / S`. Si le rachat est en compte non enregistré, elle
s'ajoute au PBR du rachat : elle reviendra à la vente suivante. S'il est dans
un CELI ou un REER, **elle est perdue pour toujours**.

**Statuts.** Chaque nombre porte un statut, du plus faible au plus fort :
`bloque` < `provisoire` < `estime` < `confirme` < `rapproche`. Un total
prend le statut le plus faible de ses parties. Une fenêtre de perte
apparente encore ouverte, ou qui dépasse le dernier relevé reçu, est
`provisoire`.

**Blocages.** Quand le calcul serait faux sans le dire, le titre est
**bloqué** : il ne produit aucun chiffre, seulement la raison. Les causes :
quantité négative (une opération manque), quantité qui ne concorde pas avec
`avoirs.csv`, taux de change manquant, regroupement sans ratio, échange sans
décision, transfert entrant sans PBR, ligne illisible. Le total de l'année
est alors marqué `INCOMPLET`. Un calcul partiel qui dit ce qui manque vaut
mieux qu'un total complet faux.

## Les déclencheurs de fin d'année

- **D6, dernier jour d'opération** : le dernier jour de bourse dont le
  règlement tombe encore dans l'année, par marché. Une vente faite après
  compte pour l'année suivante.
- **D5, vendre à perte sans perte apparente** : pour chaque titre non
  enregistré, la première date d'opération sûre (règlement au moins 31 jours
  après le dernier achat, où qu'il soit), la date jusqu'à laquelle il ne faut
  rien racheter, et les achats récurrents (DRIP, achats programmés) à
  suspendre. Si aucun compte enregistré ne détient le titre, vendre **toute**
  la position et ne rien racheter pendant 30 jours suffit, même après un
  achat récent (B = 0).
- **D1, pertes à récolter** : seulement si les gains nets de l'année sont
  positifs. Les pertes latentes vendables dans l'année sont listées, la plus
  grosse d'abord, jusqu'à couvrir les gains. Sans gains à compenser, D1 reste
  éteint : récolter une perte ne ferait que la reporter.

Les pertes latentes viennent des valeurs de marché du dernier relevé
(`avoirs.csv`) : elles sont datées et `estime`. Si vos relevés s'arrêtent
avant `--au`, D5 est `provisoire` et le rapport vous demande de vérifier
chez le courtier qu'aucun achat n'a eu lieu depuis.

## Des paramètres relus par un humain

`fiscal/parametres/` contient ce qui change d'une année à l'autre et qu'un
programme ne doit pas deviner :

- `calendriers.json` : jours fériés de bourse et jours sans règlement, par
  marché. Un jour peut être ouvert en bourse et fermé au règlement (au
  Canada, le 30 septembre et le 11 novembre ; aux États-Unis, Columbus Day et
  Veterans Day). Hors des années couvertes, le calcul se bloque au lieu de
  supposer qu'il n'y a pas de férié : ajoutez l'année suivante avant décembre.
- `<annee>.json` : le taux d'inclusion des gains en capital.

Chaque valeur porte sa source et `verifie_par_humain`. Les fichiers publiés
sont à `false` : relisez-les contre la source, puis passez-les à `true`.
Tant que ce n'est pas fait, D5 et D6 s'affichent comme `brouillon` et ne
sortent qu'avec `--brouillon`, et D1 ne chiffre pas l'économie d'impôt.

## La sortie : `fiscal_<annee>.json`

Écrite dans `<dossier>/sorties/` (ignoré par git). Elle est
**déterministe** : clés et listes triées, montants en chaînes arrondies au
cent, aucune heure. Mêmes entrées, mêmes octets : un tableau de bord, un
dossier annuel ou une IA peuvent la lire, et un `git diff` montre ce qui a
changé. Les sections pas encore calculées y figurent avec
`"statut": "non_implemente"`, pour qu'un lecteur ne les prenne pas pour des
zéros. `provenance` donne l'empreinte SHA-256 de chaque fichier d'entrée.

## Passer à vos propres comptes

1. Créez `fiscal/donnees/` avec `comptes.csv`, puis `ouvertures.csv` pour
   les positions dont vous ne retrouverez pas l'historique (`statut`
   `estime` si le PBR vient de votre mémoire ou d'un vieux tableur).
2. Écrivez un parser par courtier qui produit `operations.csv` et
   `avoirs.csv` à partir de ses relevés (voir
   [ecrire_un_parser.md](ecrire_un_parser.md) et les particularités de
   courtiers dans [notes_institutions.md](notes_institutions.md#courtiers-en-ligne-ex-wealthsimple)).
3. Téléchargez les taux : `python3 scripts/fiscal_taux.py 2025 2026 --dossier fiscal/donnees`.
4. Relisez `fiscal/parametres/` et passez `verifie_par_humain` à `true`.
5. Lancez le calcul pour une année **déjà déclarée** et comparez avec votre
   déclaration et vos feuillets. Un écart de quelques dollars par titre
   (arrondis, frais) est normal ; un écart plus gros révèle presque toujours
   une opération manquante.

## Pièges rencontrés

- **La date de règlement, pas la date d'opération.** Une vente faite le
  30 décembre se règle parfois l'année suivante ; et un rachat le 31e jour
  « d'opération » peut tomber dans la fenêtre de 30 jours « de règlement ».
- **Le CELI compte.** Un DRIP ou un achat programmé dans un CELI, 10 jours
  après une vente à perte dans le compte non enregistré, rend une partie de
  la perte apparente, et cette partie est perdue.
- **Les résidus d'arrondi.** Certains courtiers achètent des fractions à
  4 décimales et affichent la vente totale à 3 : il reste au calcul
  0,0004 part que le courtier n'a plus. Sous 0,001 part, une quantité en
  compte enregistré est tenue pour nulle ; les comptes non enregistrés
  restent exacts.
- **Un calendrier deviné est faux.** Un férié bancaire décale le règlement
  d'un jour, donc la fin de la fenêtre et le dernier jour de l'année.
- **Une option expirée ne se règle pas.** Elle est datée du premier jour de
  règlement qui suit l'échéance ; sinon une option achetée le jour même de
  son échéance (réglée le lendemain) expirerait avant d'être détenue.
