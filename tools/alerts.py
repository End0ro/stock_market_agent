URGENT_DAY = -10.0
URGENT_DROP = -15.0
WARNING_DAY = -5.0


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def alert_level(day_change_pct, drop_from_20d_high_pct) -> str | None:
    """Same rules as the price-analyst agent. None when there is no number at all."""
    day_ok, drop_ok = _num(day_change_pct), _num(drop_from_20d_high_pct)
    if not day_ok and not drop_ok:
        return None
    if (day_ok and day_change_pct <= URGENT_DAY) or (drop_ok and drop_from_20d_high_pct <= URGENT_DROP):
        return "urgent"
    if day_ok and day_change_pct <= WARNING_DAY:
        return "warning"
    return "none"


LEVEL_RANK = {"none": 0, "warning": 1, "urgent": 2}


def level_rank(level) -> int:
    """Order of alert levels. None and unknown values count as none."""
    return LEVEL_RANK.get(level, 0) if isinstance(level, str) else 0


def price_alert_is_new(day_change_pct, drop_from_20d_high_pct, prior_level, close_date=None,
                       prior_date=None, dates_known: bool = False) -> bool:
    """Evening rule. New when the level is worse than the prior one, or, with dates known,
    when the prior record is of another trading day and the day move alone is an alert."""
    level = alert_level(day_change_pct, drop_from_20d_high_pct)
    if level_rank(level) > level_rank(prior_level):
        return True
    if not dates_known:
        return False
    different = prior_date is None or prior_date != close_date
    return different and level_rank(alert_level(day_change_pct, None)) > 0
