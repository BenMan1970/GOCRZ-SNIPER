"""Niveaux de référence (ouvertures) et classification de zone Premium/Discount."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import pandas as pd

from .config import (
    WEEK_OPEN_GAP_BY_ASSET_MIN,
    ZONE_EXTREMES_OVERRIDE_REF,
    ZONE_FAVORABLE_MODE,
)
from .indicators import is_valid_df
from .timeutil import midnight_ny, trading_week_start

# Tolérance entre l'ouverture théorique de la semaine et la 1re bougie disponible.
_WEEK_OPEN_GAP = timedelta(hours=2)


def midnight_open(df_m15: pd.DataFrame, now: datetime) -> float | None:
    """Open de la bougie M15 de 00:00 NY du jour courant (None si absente)."""
    if not is_valid_df(df_m15):
        return None
    target = pd.Timestamp(midnight_ny(now))
    if target not in df_m15.index:
        return None
    return float(df_m15.loc[target, "open"])


def weekly_open(df_m15: pd.DataFrame, now: datetime, ticker: str | None = None) -> float | None:
    """Open de la 1re bougie M15 après dimanche 17:00 NY (ouverture hebdomadaire).

    Calculée depuis le M15 : disponible dès l'ouverture de la semaine, alors que
    la bougie D du jour est incomplète (donc absente) dimanche soir et lundi.
    """
    if not is_valid_df(df_m15):
        return None
    start = pd.Timestamp(trading_week_start(now))
    bars = df_m15[df_m15.index >= start]
    minutes = WEEK_OPEN_GAP_BY_ASSET_MIN.get(ticker)
    max_gap = _WEEK_OPEN_GAP if minutes is None else timedelta(minutes=minutes)
    if bars.empty or bars.index[0] - start > max_gap:
        return None
    return float(bars["open"].iloc[0])


@dataclass(frozen=True)
class Zone:
    label: str        # EXT HIGH | PREMIUM | EQUILIBRE | DISCOUNT | EXT LOW
    ref: str          # MO (midnight open) | D1 (milieu du range de la veille)
    premium: bool
    discount: bool
    d1_side: int = 0  # -1 : moitié basse du range D-1 ; +1 : moitié haute ; 0 : au milieu

    def favorable(self, is_bull: bool) -> bool:
        """Zone favorable : on achète en discount, on vend en premium.

        En mode "MO_OR_D1", la moitié du range de la veille compte aussi : un prix au-dessus
        du midnight open mais dans la moitié basse du range D-1 reste un achat « en discount ».
        """
        by_ref = self.discount if is_bull else self.premium
        if ZONE_FAVORABLE_MODE == "MO_OR_D1":
            return by_ref or self.via_d1(is_bull)
        return by_ref

    def via_d1(self, is_bull: bool) -> bool:
        """Vrai si la zone n'est favorable QUE grâce au range D-1 (le midnight open dit non)."""
        by_ref = self.discount if is_bull else self.premium
        by_d1 = self.d1_side < 0 if is_bull else self.d1_side > 0
        return by_d1 and not by_ref and ZONE_FAVORABLE_MODE == "MO_OR_D1"


def classify_zone(
    price: float, mid_open: float | None, pdh: float, pdl: float
) -> Zone:
    """Zone du prix. Référence : midnight open ; repli : milieu du range D-1.

    Un prix hors du range de la veille est EXT HIGH / EXT LOW (si ZONE_EXTREMES_OVERRIDE_REF).
    Sinon, l'ancienne règle exigeait aussi d'être du bon côté du midnight open, ce qui
    classait PREMIUM un prix situé sous le PDL (et DISCOUNT un prix au-dessus du PDH).
    """
    if mid_open is not None:
        ref, pivot = "MO", mid_open
    else:
        ref, pivot = "D1", (pdh + pdl) / 2.0
    d1_mid = (pdh + pdl) / 2.0
    d1_side = -1 if price < d1_mid else (1 if price > d1_mid else 0)

    if ZONE_EXTREMES_OVERRIDE_REF:
        ext_high, ext_low = price > pdh, price < pdl
    else:
        ext_high = price > pdh and price > pivot
        ext_low = price < pdl and price < pivot

    if ext_high:
        label = "EXT HIGH"
    elif ext_low:
        label = "EXT LOW"
    elif price > pivot:
        label = "PREMIUM"
    elif price < pivot:
        label = "DISCOUNT"
    else:
        label = "EQUILIBRE"
    return Zone(
        label=label,
        ref=ref,
        premium=label in ("EXT HIGH", "PREMIUM"),
        discount=label in ("EXT LOW", "DISCOUNT"),
        d1_side=d1_side,
    )
