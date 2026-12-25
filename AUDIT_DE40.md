# Audit DE40 (DE30_EUR) et correctifs — 25 décembre 2026

## Pourquoi DE40 manquait le 24/12
OANDA publie DE30 fermé les 24, 25, 31 décembre et 1er janvier. Dernière bougie : 23/12 20:45 UTC.
Aucun code ne peut produire un signal sans cotation.

## Corrigé
| # | Défaut | Correction |
|---|---|---|
| 1 | Fériés et pauses quotidiennes affichés comme anomalie (DE40, indices US, or, forex) | « MARCHÉ FERMÉ » (`config.SESSIONS`) |
| 2 | Weekly Open jamais calculé pour DE40 (ouvre plus de 2 h après dimanche 17:00 NY) | Tolérance 210 min pour DE40 seul |
| 3 | Force devise calculée sur moins de 28 paires sans le dire | Avertissement avec la liste |
| 4 | KPI « ADX 3/3 » comptait les signaux expirés | Non expirés, comme les autres |
| 5 | HMA plate puis montante déclarée « flip » | Plus de flip sans bascule réelle |
| 6 | Statuts recalculés à l'heure d'affichage | Figés à l'heure du scan |

**Le n° 2 change des résultats DE40** (biais, score, certains signaux deviennent « setup en formation »).

## Vérification
- `tests/test_seances_et_correctifs.py` : 28 tests.
- Ancien contre nouveau code, 383 scans simulés (12 256 analyses) : hors Weekly Open DE40, seuls des libellés
  « données périmées » deviennent « marché fermé ».
- 1 920 analyses sur données dégradées : aucune exception. Affichage Streamlit vérifié (AppTest).
- Relecture indépendante : un défaut trouvé (panne après réouverture étiquetée « fermé » pendant 30 min),
  corrigé ensuite ; ce dernier changement est couvert par les tests, pas par une seconde relecture.
- Versions de `requirements.txt`, Python 3.13, pyflakes propre.

## Non vérifié
- Aucun appel à l'API OANDA (pas de jeton) : toutes les données des tests sont simulées.
- Vos tests existants ne sont pas dans l'archive : **lancez `pytest` avant de déployer**. Un test qui attendrait
  « données périmées » pendant une pause ou un férié désormais modélisé échouera.

## À entretenir
- `config.SESSION_EXCEPTIONS` s'arrête au 18/01/2027. Sources : pages « Holiday trading hours » et
  « Hours of operation » d'OANDA (https://www.oanda.com/bvi-en/cfds/holiday-trading-hours), à vérifier pour
  votre entité OANDA. Une date absente donne « données périmées », comme avant.

## Laissé volontairement
- Méthode de trading (poids, seuils, biais, ADR, qui inclut les séances écourtées) : la changer serait un choix
  de stratégie, pas une correction.
