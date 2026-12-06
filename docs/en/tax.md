# Tax module: capital gains and year-end

*Translation of [fiscal.md](../fiscal.md). If the two differ, the French version is authoritative.*

For your Canadian investment accounts, this module computes each security's
**adjusted cost base** (ACB, *PBR* in French), the year's **capital gains
and losses**, **superficial losses**, and what is left to do before
December 31: which securities to sell at a loss, from when, and until which
day.

> **A traceable estimate, not tax advice.** Every number says where it comes
> from and how certain it is. Tax slips (T5008, RL-18) and notices of
> assessment are authoritative. When in doubt, ask a professional.

## Try it on the demo

```bash
python3 scripts/fiscal_calculer.py --dossier exemples/fiscal --annee 2026 --au 2026-12-07 --brouillon
```

The demo (`exemples/fiscal/`, fictional data from a *Courtier Exemple*)
holds one non-registered account and one TFSA, and shows every case: a gain
on an estimated opening position, a loss partly **lost** because the
security was bought back in the TFSA within the window, a loss **added to
the ACB** of a repurchase, an expired call option, DRIPs, a return of
capital. The report ends with the three year-end triggers; the details go to
`exemples/fiscal/sorties/fiscal_2026.json`.

`--au` ("as of") is required: the calculation never reads the clock, so the
same folder gives the same result today and a year from now. `--brouillon`
("draft") allows parameters nobody has reviewed yet (see
[below](#parameters-reviewed-by-a-human)).

## What the module does, and what it doesn't

| Does | Not yet (`non_implemente` sections of the JSON) |
|---|---|
| Average ACB per security, across all non-registered accounts | Dividends, interest, distributions |
| Capital gains and losses, in CAD, on the settlement date | Deductible carrying charges |
| Superficial losses, including through a TFSA, an RRSP or an affiliated person | TFSA / RRSP room |
| **Bought** options (buy, sell, expiry) | Written options, exercise, assignment (blocked) |
| Return of capital, consolidation, split, exchange | Form T1135, crypto-assets |
| Reconciling quantities with statements | Reconciling with tax slips |
| Triggers D1, D5, D6 | Other triggers (contributions, minimum tax…) |

## Input files

The module knows no broker. Your statements are first translated (by hand,
by a parser or by an AI) into a few **canonical** CSV files, in a folder of
your own: `fiscal/donnees/` by default, ignored by git in the public
repository. In your private copy, version it. Column and value names are in
French; the tables below translate them.

### `comptes.csv` (accounts, required)

| column | content |
|---|---|
| `compte` | free name, the same everywhere (`Courtier:Marge`) |
| `regime` | `non_enregistre` (non-registered), `celi` (TFSA), `reer` (RRSP), `celiapp` (FHSA), `ferr` (RRIF), `cri` (LIRA), `frv` (LIF), `reee` (RESP), `rpdb` (DPSP) or `affilie` (affiliated person) |

Only `non_enregistre` accounts have an ACB. The others matter for
superficial losses: declare them all, or a TFSA repurchase will go unnoticed.
`affilie` is an affiliated person's account (spouse, a corporation you
control) if you know its purchases.

### `operations.csv` (transactions, required)

| column | content |
|---|---|
| `date_operation` | trade date: used for the **exchange rate** |
| `date_reglement` | settlement date: the **tax** date. Leave empty for a buy, sell or expiry: computed from the market calendar (T+1) |
| `compte` | an account from `comptes.csv` |
| `evt` | event type, see below |
| `titre` | symbol; option: `UNDERLYING\|C\|STRIKE\|YYYY-MM-DD` (`P` for a put) |
| `quantite` | shares or contracts, **positive** |
| `devise` | currency: `CAD`, `USD`… |
| `montant` | **gross** amount, positive, without fees (total premium for an option) |
| `frais` | commission, positive |
| `ratio` | consolidation or split: new quantity ÷ old |
| `titre_nouveau`, `decision` | exchange: the security received, and `roulement` (tax-deferred rollover) or `disposition` (taxable; `montant` = fair market value) |
| `statut` | `confirme` by default; `estime` if the figure does not come from a statement |
| `note` | free text |

`evt` values: `achat` (buy), `vente` (sell), `distribution_reinvestie`
(DRIP), `rc` (return of capital, `quantite` 0), `regroupement`
(consolidation), `fractionnement` (split), `echange` (exchange),
`transfert_nature_entrant` / `transfert_nature_sortant` (in-kind transfer
in / out), `expiration` (expiry).

The direction comes from `evt`, never from a sign: a negative quantity or
amount is rejected.

### Optional files

| file | columns | used for |
|---|---|---|
| `ouvertures.csv` | `date,compte,titre,quantite,pbr_cad,statut,note` | positions held before your first transactions, total ACB in CAD |
| `avoirs.csv` | `date,compte,titre,quantite,valeur_cad` | holdings from your statements: quantity reconciliation, market values |
| `achats_periodiques.csv` | `compte,titre,frequence,fin,drip` | scheduled purchases, to suspend before a loss sale |
| `saisies.json` | `aucune_personne_affiliee`, `taux_marginal`, `marches` | see below |
| `taux/USD_CAD.csv` | `date,taux` | Bank of Canada rates: `python3 scripts/fiscal_taux.py 2026` |

`saisies.json` (user inputs):

```json
{
 "aucune_personne_affiliee": true,
 "taux_marginal": "0.37",
 "marches": {"EXQ": "us"}
}
```

- `aucune_personne_affiliee` ("no affiliated person"): without this
  declaration every loss stays `provisoire`, since a purchase by your spouse
  could make it superficial.
- `taux_marginal`: combined (federal + provincial) marginal rate; without
  it, D1 lists the losses without putting a figure on the tax saving.
- `marches`: by default, a USD security or an option trades in the United
  States, the rest in Canada. Correct an interlisted security here.

## The rules applied

**Average ACB.** A security's ACB is the average cost of all units held
across *all* your non-registered accounts. A purchase costs
`amount + fees`; a sale removes `ACB × quantity sold / quantity held`. A
foreign-currency trade is converted at the trade-date rate.

**Settlement date.** A sale counts in the year it settles, not the year it
trades. The superficial-loss window is also counted in settlement dates.

**Superficial loss.** For a loss sale settled on day J: S = quantity sold,
P = quantity acquired in [J − 30, J + 30] in *all* your accounts (TFSA and
RRSP included) and by an affiliated person, B = quantity held at J + 30. The
denied loss is `loss × min(S, P, B) / S`. If the repurchase is in a
non-registered account, it is added to the repurchase's ACB: it comes back
on the next sale. If it is in a TFSA or an RRSP, **it is lost forever**.

**Statuses.** Every number carries a status, weakest to strongest:
`bloque` (blocked) < `provisoire` (provisional) < `estime` (estimated) <
`confirme` (confirmed) < `rapproche` (reconciled with a slip). A total takes
the weakest status of its parts. A superficial-loss window still open, or
extending past the last statement received, is `provisoire`.

**Blocking.** When the result would be wrong without saying so, the
security is **blocked**: it produces no figure, only the reason. Causes:
negative quantity (a transaction is missing), quantity that does not match
`avoirs.csv`, missing exchange rate, consolidation without a ratio, exchange
without a decision, transfer in without an ACB, unreadable line. The year's
total is then flagged `INCOMPLET`. A partial result that says what is
missing beats a complete but wrong total.

## Year-end triggers

- **D6, last trading day**: the last trading day whose settlement still
  falls within the year, per market. A sale made after it counts for the
  following year.
- **D5, selling at a loss without a superficial loss**: for each
  non-registered security, the first safe trade date (settlement at least
  31 days after the last purchase, wherever it was made), the date until
  which nothing must be bought back, and recurring purchases (DRIPs,
  scheduled purchases) to suspend. If no registered account holds the
  security, selling the **whole** position and buying nothing back for
  30 days is enough, even after a recent purchase (B = 0).
- **D1, losses to harvest**: only if the year's net gains are positive.
  Unrealized losses that can still be sold within the year are listed,
  largest first, until the gains are covered. With no gains to offset, D1
  stays off: harvesting a loss would only carry it forward.

Unrealized losses come from the market values of the last statement
(`avoirs.csv`): they are dated and `estime`. If your statements stop before
`--au`, D5 is `provisoire` and the report asks you to check with the broker
that nothing was bought since.

## Parameters reviewed by a human

`fiscal/parametres/` holds what changes from year to year and a program must
not guess:

- `calendriers.json`: exchange holidays and non-settlement days, per market.
  A day can be open for trading and closed for settlement (in Canada,
  September 30 and November 11; in the United States, Columbus Day and
  Veterans Day). Outside the years covered, the calculation blocks instead
  of assuming there is no holiday: add the next year before December.
- `<year>.json`: the capital gains inclusion rate.

Every value carries its source and `verifie_par_humain` ("verified by a
human"). The published files are set to `false`: check them against the
source, then set them to `true`. Until then, D5 and D6 show as `brouillon`
and only appear with `--brouillon`, and D1 does not compute the tax saving.

## The output: `fiscal_<year>.json`

Written to `<folder>/sorties/` (ignored by git). It is **deterministic**:
sorted keys and lists, amounts as strings rounded to the cent, no time of
day. Same inputs, same bytes: a dashboard, a yearly file or an AI can read
it, and a `git diff` shows what changed. Sections not computed yet are
present with `"statut": "non_implemente"`, so that a reader does not take
them for zeros. `provenance` gives the SHA-256 of every input file.

## Moving to your own accounts

1. Create `fiscal/donnees/` with `comptes.csv`, then `ouvertures.csv` for
   positions whose history you cannot recover (`statut` `estime` if the ACB
   comes from memory or an old spreadsheet).
2. Write one parser per broker that produces `operations.csv` and
   `avoirs.csv` from its statements (see
   [writing_a_parser.md](writing_a_parser.md) and the broker quirks in
   [institution_notes.md](institution_notes.md#online-brokers-eg-wealthsimple)).
3. Download the rates: `python3 scripts/fiscal_taux.py 2025 2026 --dossier fiscal/donnees`.
4. Review `fiscal/parametres/` and set `verifie_par_humain` to `true`.
5. Run the calculation for a year **already filed** and compare it with your
   return and your slips. A gap of a few dollars per security (rounding,
   fees) is normal; a larger one almost always reveals a missing
   transaction.

## Pitfalls we hit

- **Settlement date, not trade date.** A sale made on December 30 may
  settle the following year; and a repurchase on the 31st *trading* day can
  fall inside the 30-day *settlement* window.
- **The TFSA counts.** A DRIP or scheduled purchase in a TFSA, 10 days after
  a loss sale in the non-registered account, makes part of the loss
  superficial, and that part is lost.
- **Rounding residue.** Some brokers buy fractions to 4 decimals and show
  the full sale to 3: the calculation is left with 0.0004 units the broker
  no longer has. Below 0.001 units, a quantity in a registered account
  counts as zero; non-registered accounts stay exact.
- **A guessed calendar is wrong.** A bank holiday shifts settlement by one
  day, and with it the end of the window and the last day of the year.
- **An expired option does not settle.** It is dated on the first settlement
  day after expiry; otherwise an option bought on its expiry day (settling
  the next day) would expire before being held.
