"""On conserve les essais de calendrier et de MVRV qui complètent les cinq règles de l'étude."""

import numpy as np
import pandas as pd

from .errors import ConfigError, DataError
from .exposure import (Exposure, MonthOfYear, TurnOfMonth, Weekday, average_momentum,
                       MONDAY, TUESDAY, WEDNESDAY, FRIDAY, SATURDAY, SUNDAY)

# Second jour des réunions ordinaires de la Fed. On écarte les décisions d'urgence de mars 2020.
FOMC = pd.to_datetime("""
2018-01-31 2018-03-21 2018-05-02 2018-06-13 2018-08-01 2018-09-26 2018-11-08 2018-12-19
2019-01-30 2019-03-20 2019-05-01 2019-06-19 2019-07-31 2019-09-18 2019-10-30 2019-12-11
2020-01-29 2020-04-29 2020-06-10 2020-07-29 2020-09-16 2020-11-05 2020-12-16
2021-01-27 2021-03-17 2021-04-28 2021-06-16 2021-07-28 2021-09-22 2021-11-03 2021-12-15
2022-01-26 2022-03-16 2022-05-04 2022-06-15 2022-07-27 2022-09-21 2022-11-02 2022-12-14
2023-02-01 2023-03-22 2023-05-03 2023-06-14 2023-07-26 2023-09-20 2023-11-01 2023-12-13
2024-01-31 2024-03-20 2024-05-01 2024-06-12 2024-07-31 2024-09-18 2024-11-07 2024-12-18
2025-01-29 2025-03-19 2025-05-07 2025-06-18 2025-07-30 2025-09-17 2025-10-29 2025-12-10
2026-01-28 2026-03-18 2026-04-29 2026-06-17 2026-07-29 2026-09-16 2026-10-28 2026-12-09
""".split())


class WeekdaysOnly(Exposure):
    needs_btc = False

    def decide(self, held, known, mvrv):
        return pd.Series(held.weekday.isin(Weekday.days_held), index=known.index)


class Weekend(Exposure):
    history = 9

    def decide(self, held, known, mvrv):
        momentum = average_momentum(known, (2, 3, 4, 5, 6, 7))
        saturday = (held.weekday == SATURDAY) & (momentum > 0)
        sunday = (held.weekday == SUNDAY) & (momentum < 0)
        return saturday | sunday


class FourthFriday(Exposure):
    """On garde le quatrième vendredi comme hypothèse calendaire."""
    history = 40

    def friday(self, held):
        first = held - pd.to_timedelta(held.day - 1, unit="D")
        return first + pd.to_timedelta((FRIDAY - first.weekday) % 7 + 21, unit="D")

    def decide(self, held, known, mvrv):
        distance = pd.Series((held - self.friday(held)).days, index=known.index)
        # Le premier du mois, le dernier cours connu est celui de la veille.
        month_end = known.where(known.index.day == 1).ffill()
        move = known / month_end - 1
        trend = move.where(distance == -6).ffill(limit=3)
        return ((distance.between(-6, -3) & (trend > 0))
                | ((distance == -1) & (move <= 0)))


class LastFriday(FourthFriday):
    """Les options mensuelles sur Deribit expirent le dernier vendredi, parfois le cinquième."""

    def friday(self, held):
        last = held + pd.offsets.MonthEnd(0)
        return last - pd.to_timedelta((last.weekday - FRIDAY) % 7, unit="D")


class Split(Exposure):
    """On réserve une part au BTC et on répartit le reste investi entre les autres actifs."""
    columns = ("panier", "btc")

    def check(self, config):
        if config.n != "all" or config.weighting != "equal" or config.constraints:
            raise ConfigError("Pour cette rotation, choisissez tous les actifs à poids égaux et sans plafond.")

    def allocate(self, weights, parts):
        if "BTC" not in weights or len(weights) < 2:
            raise ConfigError("La rotation demande le BTC et au moins un autre actif admissible.")
        target = weights.copy()
        target[:] = parts.panier / (len(target) - 1)
        target["BTC"] = parts.btc
        target["USDT"] = max(0.0, 1 - parts.panier - parts.btc)
        return target


class Rotation(Split):
    def decide(self, held, known, mvrv):
        btc = {SUNDAY: 2 / 3, MONDAY: 1, TUESDAY: 1 / 3, WEDNESDAY: 2 / 3}
        other = {FRIDAY: 2 / 3, SATURDAY: 1}
        days = pd.Series(held.weekday, index=known.index)
        # Le jeudi, les deux parts sont nulles et on garde tout en USDT.
        return pd.DataFrame({"btc": days.map(btc).fillna(0), "panier": days.map(other).fillna(0)})


class Fed(Split):
    def decide(self, held, known, mvrv):
        if held.max() > pd.Timestamp("2026-12-31") or held.max() < FOMC.min():
            raise DataError("Complétez le calendrier des réunions de la Fed.")
        meeting = held.isin(FOMC).astype(float)
        return pd.DataFrame({"btc": meeting / 6, "panier": meeting * 5 / 6}, index=known.index)


class CalendarMix(Split):
    """On donne un septième du capital à chacune des règles du mélange initial."""
    history = MonthOfYear.history

    def decide(self, held, known, mvrv):
        # Cinq règles portent sur le BTC seul. Les deux autres achètent aussi le panier.
        single = (Weekday, Weekend, TurnOfMonth, MonthOfYear, FourthFriday)
        parts = Rotation(self.days).decide(held, known, mvrv) + Fed(self.days).decide(held, known, mvrv)
        for rule in single:
            parts["btc"] += rule(self.days).decide(held, known, mvrv)
        return parts / 7


class MvrvZscore(Exposure):
    """On suit 143 couples de seuils et on investit la fraction des couples acheteurs."""
    needs_mvrv = True
    needs_btc = False

    def decide(self, held, known, mvrv):
        rolling = mvrv.rolling(365)
        self.level = mvrv
        self.zscore = (mvrv - rolling.mean()) / rolling.std(ddof=0)
        if not np.isfinite(self.zscore.reindex(known.index)).all():
            raise DataError("Le MVRV standardisé exige 365 valeurs et un écart-type non nul.")
        score = self.zscore.to_numpy()
        low, high = (grid.ravel() for grid in np.meshgrid(np.arange(-16, -3) / 10, np.arange(30, 41) / 10))
        invested = np.zeros(low.size, dtype=bool)
        share = np.zeros(score.size)
        for i in range(1, score.size):
            before, now = score[i - 1], score[i]
            leave = ((before > high) & (now <= high)) | ((before > low) & (now <= low))
            invested = (invested & ~leave) | ((before < low) & (now >= low))
            share[i] = invested.mean()
        return pd.Series(share, index=mvrv.index).reindex(known.index)

    def details(self, btc):
        return {"mvrv_known": self.level, "mvrv_zscore": self.zscore}


EXTRA_RULES = {"days_only": WeekdaysOnly, "weekend": Weekend, "rotation": Rotation,
               "fourth_friday": FourthFriday, "last_friday": LastFriday, "fomc": Fed,
               "calendar_mix": CalendarMix, "mvrv_zscore": MvrvZscore}
