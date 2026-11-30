"""The Russian facts block for ideas about new stocks, built by code from the screen result.

Counts are written as words (the report check rejects a digit with no source). Every other number
carries a source marker. No label, no advice words."""
from tools.report_check import DISCLAIMER

NOM = ["ноль", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять"]
GEN = ["нуля", "одного", "двух", "трёх", "четырёх", "пяти", "шести", "семи", "восьми", "девяти"]

NOT_MET = {
    "dividend": "нет дивиденда",
    "profit": "нет прибыли за двенадцать месяцев",
    "payout": "дивиденд не покрыт прибылью",
    "price_alert": "есть ценовая тревога",
    "news": "есть важные негативные новости",
    "sma200": "цена не выше средней за двести дней",
    "yield_cap": "доходность выше предела",
    "min_yield": "доходность ниже нужной",
}
NO_DATA = {
    "dividend": "дивиденд", "profit": "прибыль", "payout": "прибыль и дивиденд",
    "price_alert": "цена", "news": "новости", "sma200": "цена",
    "yield_cap": "дивиденд или цена", "min_yield": "дивиденд или цена",
}
BEYOND = {
    "max_payout_ratio": "предел выплаты прибыли",
    "max_yield_pct": "верхний предел доходности",
    "excluded_types": "исключённые типы бизнеса",
}
NOT_CHECKED = ("Не проверено: тип бизнеса для имён вне списка, пересечение с тем, что у вас уже есть, "
               "налоги, ваша личная ситуация.")


def _n(x: float, digits: int = 2, signed: bool = False) -> str:
    s = f"{x:+,.{digits}f}" if signed else f"{x:,.{digits}f}"
    return s.replace(",", " ").replace(".", ",")


def _word(count: int, table: list[str]) -> str:
    return table[count] if 0 <= count < len(table) else str(count)


class _Sources:
    def __init__(self):
        self.urls: list[str] = []

    def marks(self, urls) -> str:
        out = []
        for u in urls:
            if u not in self.urls:
                self.urls.append(u)
            out.append(f"[{self.urls.index(u) + 1}]")
        return (" " + " ".join(out)) if out else ""


def _rule_line(rule: dict, ev: dict, used: dict, src: _Sources) -> str | None:
    rid, v, m = rule["id"], rule["value"], src.marks(rule["sources"])
    if rid == "dividend":
        return f"- Дивиденд за двенадцать месяцев: {_n(v)} долл. на акцию{m}"
    if rid == "profit":
        return (f"- Прибыль за двенадцать месяцев: чистая прибыль {_n(v['net_income'] / 1e6, 0)} млн долл., "
                f"прибыль на акцию {_n(v['eps'])} долл.{m}")
    if rid == "payout":
        return (f"- Дивиденд покрыт прибылью: он составляет {_n(v * 100, 0)}% прибыли на акцию, "
                f"предел {_n(used['max_payout_ratio'] * 100, 0)}%{m}")
    if rid == "price_alert":
        return (f"- Нет ценовой тревоги: за день {_n(v['day_change_pct'], 2, True)}%, "
                f"от максимума за двадцать дней {_n(v['drop_from_20d_high_pct'], 2, True)}%{m}")
    if rid == "news":
        return "- Нет важных негативных новостей за последнюю неделю"
    if rid == "sma200":
        return f"- Цена выше средней за двести дней: закрытие {_n(v['close'])}, средняя {_n(v['sma200'])}{m}"
    if rid == "yield_cap":
        return (f"- Доходность {_n(v)}% в год (дивиденды за двенадцать месяцев к цене закрытия "
                f"{_n(ev['close'])} на {ev['close_date']}), предел {_n(used['max_yield_pct'])}%{m}")
    if rid == "min_yield":
        return f"- Доходность не ниже {_n(used['min_yield_pct'])}% (из вашего запроса){m}"
    return None


def _idea_block(i: int, ev: dict, used: dict, names: dict, src: _Sources) -> list[str]:
    name = names.get(ev["ticker"])
    head = f"{i}. {ev['ticker']}" + (f" ({name})" if name else "")
    lines = [head, f"Выполнено правил: {_word(ev['met'], NOM)} из {_word(ev['total'], GEN)}"]
    for rule in ev["rules"]:
        line = _rule_line(rule, ev, used, src)
        if line:
            lines.append(line)
    return lines + [""]


def build_ideas_message(result: dict, as_of: str, profile: dict) -> str:
    if result.get("phase") != "final":
        raise ValueError("an ideas message needs the final phase (the news check is not done yet)")
    used = result["rules_used"]
    names = {e["ticker"]: e["name"] for e in profile.get("pool", [])}
    base = dict(profile["rules"], excluded_types=list(profile["excluded_types"]))
    src = _Sources()

    lines = [f"Идеи по вашим правилам на {as_of}",
             "Правила: из вашего профиля" if used == base
             else "Правила: профиль с изменениями из запроса"]
    if result.get("beyond_profile"):
        what = ", ".join(BEYOND.get(k, k) for k in result["beyond_profile"])
        lines.append(f"Запрос шире вашего профиля: {what}. Эти правила ослаблены только в этом ответе.")
    lines.append("")

    picks = result["picks"]
    if picks:
        for i, ev in enumerate(picks, 1):
            lines += _idea_block(i, ev, used, names, src)
    else:
        lines += ["По вашим правилам сегодня ничего не прошло.",
                  "Правила не ослаблены, чтобы набрать идеи.", ""]

    if result.get("failed"):
        parts = [f"{f['ticker']} ({', '.join(NOT_MET.get(r, r) for r in f['failed'])})"
                 for f in result["failed"]]
        lines.append("Не прошли правила: " + "; ".join(parts))
    if result.get("skipped"):
        parts = [f"{s['ticker']} ({', '.join(dict.fromkeys(NO_DATA.get(r, r) for r in s['missing']))})"
                 for s in result["skipped"]]
        lines.append("Нет данных для проверки: " + "; ".join(parts))
    lines += [NOT_CHECKED, ""]
    lines += [f"[{i}]: {u}" for i, u in enumerate(src.urls, 1)]
    lines.append(DISCLAIMER)
    return "\n".join(lines)
