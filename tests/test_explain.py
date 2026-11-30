import pytest

from tools.explain import (FALLBACK_OPTIONS, OPTIONS_MAX, RISK_MAX, check_text,
                           explain_lines, explanation_map)

T = {"NVDA", "KO"}
GOOD_RISK = "Компания потеряла руководителя, инвесторы могут продолжить продавать бумагу."
GOOD_OPTIONS = ("Держать, если вы верите в компанию. Наблюдать, пока не станет ясно. "
                "Сократить долю, если риск велик для вас.")


def item(i="price", risk=GOOD_RISK, options=GOOD_OPTIONS):
    return {"id": i, "risk_ru": risk, "options_ru": options}


def test_good_text_passes():
    assert check_text(GOOD_RISK, T, RISK_MAX) == []
    assert check_text(GOOD_OPTIONS, T, OPTIONS_MAX) == []


def test_fallback_text_passes_its_own_check():
    assert check_text(FALLBACK_OPTIONS, T, OPTIONS_MAX) == []


@pytest.mark.parametrize("text", [None, "", "   ", 5, ["x"]])
def test_empty_or_not_text(text):
    assert check_text(text, T, RISK_MAX) == ["empty text"]


def test_digits_rejected():
    assert any("digit" in p for p in check_text("Упала на 5 процентов", T, RISK_MAX))


def test_source_markers_and_links_rejected():
    assert any("source markers" in p for p in check_text("Упала сильно [я]", T, RISK_MAX))
    link = check_text("Упала сильно, см. https://x.y", T, RISK_MAX)
    assert any("source markers" in p or "English" in p for p in link)


def test_ticker_is_allowed_but_other_latin_is_not():
    assert check_text("NVDA может упасть дальше", T, RISK_MAX) == []
    assert any("English" in p for p in check_text("CEO ушёл, NVDA может упасть", T, RISK_MAX))
    assert any("English" in p for p in check_text("NVDAX может упасть", T, RISK_MAX))
    assert any("English" in p for p in check_text("nvda может упасть", T, RISK_MAX))


def test_dotted_ticker_is_allowed():
    assert check_text("BRK.B может упасть", {"BRK.B"}, RISK_MAX) == []


def test_forbidden_phrases_rejected():
    assert any("forbidden" in p for p in check_text("Купите сейчас, пока дёшево", T, RISK_MAX))
    assert any("forbidden" in p for p in check_text("Советуем buy now", T, RISK_MAX))


def test_too_long_rejected_and_exact_limit_passes():
    assert any("too long" in p for p in check_text("а" * (RISK_MAX + 1), T, RISK_MAX))
    assert check_text("а" * RISK_MAX, T, RISK_MAX) == []


def test_needs_some_russian():
    assert any("Russian" in p for p in check_text("...", T, RISK_MAX))
    assert any("Russian" in p for p in check_text("NVDA", T, RISK_MAX))


def test_map_keeps_valid_items():
    m = explanation_map({"NVDA": {"ticker": "NVDA", "items": [item()]}}, T)
    assert m == {("NVDA", "price"): (GOOD_RISK, GOOD_OPTIONS)}


def test_map_drops_bad_items_and_says_why(capsys):
    raw = {"NVDA": {"items": [item("https://n/1", risk="Падение на 5 процентов"), item("price")]}}
    m = explanation_map(raw, T)
    assert list(m) == [("NVDA", "price")]
    assert "https://n/1" in capsys.readouterr().err


def test_map_drops_an_item_when_only_the_options_are_bad():
    raw = {"NVDA": {"items": [item(options="Sell now, держать")]}}
    assert explanation_map(raw, T) == {}


def test_map_strips_label_words():
    raw = {"KO": {"items": [item(risk="Риск: " + GOOD_RISK, options="Варианты: " + GOOD_OPTIONS)]}}
    assert explanation_map(raw, T)[("KO", "price")] == (GOOD_RISK, GOOD_OPTIONS)


@pytest.mark.parametrize("raw", [
    None, [], "x", {"NVDA": "x"}, {"NVDA": {"items": "x"}},
    {"NVDA": {"items": [None, 3, {"id": 5}, {"risk_ru": "x"}, {"id": ""}]}},
])
def test_map_ignores_malformed_input(raw):
    assert explanation_map(raw, T) == {}


def test_first_explanation_for_an_id_wins():
    raw = {"NVDA": {"items": [item(risk=GOOD_RISK), item(risk="Другой текст про риск")]}}
    assert explanation_map(raw, T)[("NVDA", "price")][0] == GOOD_RISK


def test_explain_lines_with_text_and_with_fallback():
    m = {("NVDA", "price"): (GOOD_RISK, GOOD_OPTIONS)}
    assert explain_lines(m, "NVDA", "price") == [f"    Риск: {GOOD_RISK}",
                                                  f"    Варианты: {GOOD_OPTIONS}"]
    safe = [f"    Варианты: {FALLBACK_OPTIONS}"]
    assert explain_lines(m, "NVDA", "https://n/x") == safe
    assert explain_lines(m, "NVDA", None) == safe
    assert explain_lines({}, "KO", "price") == safe


@pytest.mark.parametrize("text", [
    "Продайте немедленно, NVDA падает",
    "продайте прямо сейчас",
    "Купите бумагу, пока дёшево",
    "Докупите на падении",
    "Покупайте осторожно",
    "ПРОДАВАЙТЕ всё",
    "Распродайте позицию",
    "Закрывайте позицию, NVDA падает",
    "Это важно, действуйте срочно",
    "Нужно решить немедленно",
    "Действуйте незамедлительно",
])
def test_imperatives_and_pressure_words_rejected(text):
    problems = check_text(text, T, RISK_MAX)
    assert any(p.startswith("advice to act now: ") for p in problems), problems


def test_imperative_problem_names_the_word():
    assert "advice to act now: продайте" in check_text("Продайте немедленно, NVDA падает", T, RISK_MAX)
    assert "advice to act now: немедленно" in check_text("Продайте немедленно, NVDA падает", T, RISK_MAX)


@pytest.mark.parametrize("text", [
    GOOD_RISK,
    GOOD_OPTIONS,
    "Продать, если вы потеряли доверие к руководству.",
    "Сократить долю, если риск велик для вас.",
])
def test_infinitives_still_pass(text):
    assert check_text(text, T, OPTIONS_MAX) == []


@pytest.mark.parametrize("text", [
    "Упала на пять процентов",
    "Потеряла десять процентов",
    "Упала на два дня подряд",
    "Три плохих новости подряд",
    "Не меньше трёх причин",
    "Сто причин для тревоги",
    "Полтора года слабых продаж",
    "Тысячи сотрудников уходят",
    "Потеряла миллионы",
    "Долг в миллиарды растёт",
    "Упала на один процент",
    "Упала на один процентный пункт",
    "УПАЛА НА ПЯТЬ ПРОЦЕНТОВ",
    "Упала на пятьдесят процентов",
    "Двадцать причин для тревоги",
    "Восемь из десяти",
    "Упала на ½",
    "Рост в квадрате ²",
    "Доля ¼ портфеля",
    "Номер ①",
    "Дробь ⅔",
])
def test_number_words_and_digit_like_symbols_rejected(text):
    problems = check_text(text, T, RISK_MAX)
    assert any(p.startswith("number words are not allowed: ") for p in problems), problems


def test_number_word_problem_names_the_match():
    assert "number words are not allowed: пять" in check_text("Упала на пять пунктов", T, RISK_MAX)
    assert ("number words are not allowed: один процент"
            in check_text("Упала на один процент", T, RISK_MAX))


@pytest.mark.parametrize("text", [
    "Один день роста не отменяет слабых продаж.",
    "Одна плохая новость ещё не причина паники.",
    "Компания стоит дорого, риск заметный.",
    "Семья основателя продала долю.",
    "Руководство ушло, бумага может упасть сильно.",
])
def test_plain_one_and_similar_words_still_pass(text):
    assert check_text(text, T, RISK_MAX) == []
