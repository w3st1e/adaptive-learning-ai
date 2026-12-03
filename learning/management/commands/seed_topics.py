"""Добавляет тему «Квадратные уравнения».

Команда не изменяет уже сохранённые вопросы и ответы, в том числе тему «Линейные уравнения».
Геометрия заполняется отдельной командой seed_geometry.
"""

import re
from fractions import Fraction
from math import isqrt

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from learning.models import AnswerOption, Question, Skill, Subject, Topic

TOPIC_NAME = "Квадратные уравнения"
TOPIC_SLUG = "kvadratnye-uravneniya"
TOPIC_DESCRIPTION = "Неполные квадратные уравнения, дискриминант и теорема Виета."
SUBJECT_NAME = "Математика"
SUBJECT_SLUG = "matematika"
LINEAR_TOPIC_NAME = "Линейные уравнения"

_NORMALIZE = str.maketrans({"²": "^2", "−": "-", "–": "-"})
_TERM = re.compile(r"([+-])(\d*)(x\^2|x)?")
_ROOT_ANSWER = re.compile(r"x = (-?\d+)")
_ROOT_SHAPE = re.compile(r"x = -?\d+(?: и x = -?\d+)*")


def _question(text, explanation, correct, wrongs, check):
    return {
        "text": text,
        "explanation": explanation,
        "correct": correct,
        "wrongs": wrongs,
        "check": check,
    }


BANK = [
    {
        "name": "Неполные квадратные уравнения",
        "order": 1,
        "description": "Уравнения без линейного слагаемого или без свободного члена.",
        "questions": [
            _question(
                "Найди все действительные корни уравнения x² − 16 = 0.",
                "1. Переносим свободный член: x² = 16. "
                "2. Числа, квадрат которых равен 16, — это 4 и −4, поэтому корни x = −4 и x = 4. "
                "3. Вариант «x = 4» называет только положительный корень. "
                "4. Вариант «x = −4» называет только отрицательный корень. "
                "5. Вариант «x = −16 и x = 16» подставляет сам свободный член: 16² − 16 не равно нулю.",
                "x = −4 и x = 4",
                ["x = 4", "x = −4", "x = −16 и x = 16"],
                ("roots", "x² − 16 = 0"),
            ),
            _question(
                "Найди все действительные корни уравнения x² = 49.",
                "1. Ищем числа, квадрат которых равен 49: 7² = 49 и (−7)² = 49. "
                "2. Значит, корни x = −7 и x = 7. "
                "3. Вариант «x = 7» оставляет только положительный корень. "
                "4. Вариант «x = −7» оставляет только отрицательный корень. "
                "5. Вариант «x = 0 и x = 7» неверен, потому что 0² = 0, а не 49.",
                "x = −7 и x = 7",
                ["x = 7", "x = −7", "x = 0 и x = 7"],
                ("roots", "x² = 49"),
            ),
            _question(
                "Найди все действительные корни уравнения x² + 9 = 0.",
                "1. Переносим девятку: x² = −9. "
                "2. Квадрат действительного числа не бывает отрицательным, поэтому действительных корней нет. "
                "3. Вариант «x = −3 и x = 3» не подходит: 3² + 9 = 18, а не 0. "
                "4. Вариант «x = 3» даёт ту же ненулевую подстановку. "
                "5. Вариант «x = 0» даёт 0 + 9 = 9, а не 0.",
                "Нет действительных корней",
                ["x = −3 и x = 3", "x = 3", "x = 0"],
                ("roots", "x² + 9 = 0"),
            ),
            _question(
                "Найди все действительные корни уравнения x² − 5x = 0.",
                "1. Выносим общий множитель: x(x − 5) = 0. "
                "2. Произведение равно нулю, когда x = 0 или x − 5 = 0, то есть x = 0 и x = 5. "
                "3. Вариант «x = 5» теряет корень 0. "
                "4. Вариант «x = 0» теряет корень 5. "
                "5. Вариант «x = −5 и x = 5» неверен: (−5)² − 5·(−5) = 50, а не 0.",
                "x = 0 и x = 5",
                ["x = 5", "x = 0", "x = −5 и x = 5"],
                ("roots", "x² − 5x = 0"),
            ),
            _question(
                "Найди все действительные корни уравнения 2x² − 8 = 0.",
                "1. Переносим свободный член: 2x² = 8. "
                "2. Делим на 2: x² = 4, поэтому x = −2 или x = 2. "
                "3. Проверка: 2·4 − 8 = 0 для обоих значений. "
                "4. Вариант «x = 2» указывает только один корень. "
                "5. Вариант «x = −4 и x = 4» не подходит: 2·16 − 8 = 24, а не 0. "
                "6. Вариант «x = 0 и x = 2» не подходит: при x = 0 левая часть равна −8.",
                "x = −2 и x = 2",
                ["x = 2", "x = −4 и x = 4", "x = 0 и x = 2"],
                ("roots", "2x² − 8 = 0"),
            ),
            _question(
                "Какое уравнение не имеет действительных корней?",
                "1. У уравнения x² + 4 = 0 получается x² = −4, а квадрат действительного числа не отрицателен. "
                "2. Вариант «x² − 4 = 0» имеет корни −2 и 2, потому что их квадрат равен 4. "
                "3. Вариант «x² = 0» имеет корень 0. "
                "4. Вариант «x² − 4x = 0» раскладывается как x(x − 4) = 0 и имеет корни 0 и 4.",
                "x² + 4 = 0",
                ["x² − 4 = 0", "x² = 0", "x² − 4x = 0"],
                ("no_real_roots",),
            ),
        ],
    },
    {
        "name": "Дискриминант",
        "order": 2,
        "description": "Дискриминант показывает, сколько действительных корней у квадратного уравнения.",
        "questions": [
            _question(
                "Найди дискриминант уравнения x² − 5x + 6 = 0.",
                "1. Здесь a = 1, b = −5, c = 6. "
                "2. D = b² − 4ac = (−5)² − 4·1·6 = 25 − 24 = 1. "
                "3. Вариант «D = 25» оставляет только b² и не вычитает 4ac. "
                "4. Вариант «D = 49» — это 7², а не (−5)² − 24. "
                "5. Вариант «D = −1» меняет местами 25 и 24.",
                "D = 1",
                ["D = 25", "D = 49", "D = −1"],
                ("discriminant", "x² − 5x + 6 = 0"),
            ),
            _question(
                "Сколько различных действительных корней у квадратного уравнения, если его дискриминант больше нуля?",
                "1. При D > 0 формула корней даёт два разных действительных значения. "
                "2. Вариант «Один корень» соответствует D = 0. "
                "3. Вариант «Нет действительных корней» соответствует D < 0. "
                "4. Вариант «Бесконечно много корней» квадратному уравнению с ненулевым коэффициентом при x² не подходит.",
                "Два различных корня",
                ["Один корень", "Нет действительных корней", "Бесконечно много корней"],
                ("d_positive",),
            ),
            _question(
                "Найди все действительные корни уравнения x² − 5x + 6 = 0.",
                "1. D = (−5)² − 4·1·6 = 1. "
                "2. x = (5 ± 1) / 2, поэтому x = 2 и x = 3. "
                "3. Проверка: 4 − 10 + 6 = 0 и 9 − 15 + 6 = 0. "
                "4. Вариант «x = −2 и x = −3» меняет знаки: сумма этих чисел равна −5, а не 5. "
                "5. Вариант «x = 1 и x = 6» имеет произведение 6, но сумма равна 7, а не 5. "
                "6. Вариант «x = 6» — это свободный член; 36 − 30 + 6 = 12, а не 0.",
                "x = 2 и x = 3",
                ["x = −2 и x = −3", "x = 1 и x = 6", "x = 6"],
                ("roots", "x² − 5x + 6 = 0"),
            ),
            _question(
                "Найди все действительные корни уравнения x² + 2x + 5 = 0.",
                "1. D = 2² − 4·1·5 = 4 − 20 = −16. "
                "2. Дискриминант отрицателен, поэтому действительных корней нет. "
                "3. Вариант «x = −1 и x = −5» не подходит: при x = −1 получается 1 − 2 + 5 = 4. "
                "4. Вариант «x = 1 и x = 5» не подходит: при x = 1 получается 1 + 2 + 5 = 8. "
                "5. Вариант «x = −2» не подходит: 4 − 4 + 5 = 5, а не 0.",
                "Нет действительных корней",
                ["x = −1 и x = −5", "x = 1 и x = 5", "x = −2"],
                ("roots", "x² + 2x + 5 = 0"),
            ),
            _question(
                "Найди все различные действительные корни уравнения x² − 6x + 9 = 0.",
                "1. D = (−6)² − 4·1·9 = 36 − 36 = 0. "
                "2. При нулевом дискриминанте различный корень один: x = 6 / 2 = 3. "
                "3. Проверка: 9 − 18 + 9 = 0. "
                "4. Вариант «x = −3» даёт 9 + 18 + 9 = 36, а не 0. "
                "5. Вариант «x = 6» даёт 36 − 36 + 9 = 9, а не 0. "
                "6. Вариант «x = 9» даёт 81 − 54 + 9 = 36, а не 0.",
                "x = 3",
                ["x = −3", "x = 6", "x = 9"],
                ("roots", "x² − 6x + 9 = 0"),
            ),
            _question(
                "Найди дискриминант уравнения 2x² − 4x − 6 = 0.",
                "1. Здесь a = 2, b = −4, c = −6. "
                "2. D = (−4)² − 4·2·(−6) = 16 + 48 = 64. "
                "3. Вариант «D = 16» — это только b². "
                "4. Вариант «D = −32» вычитает 48 вместо сложения и теряет знак свободного члена. "
                "5. Вариант «D = 8» не равен b² − 4ac.",
                "D = 64",
                ["D = 16", "D = −32", "D = 8"],
                ("discriminant", "2x² − 4x − 6 = 0"),
            ),
        ],
    },
    {
        "name": "Теорема Виета",
        "order": 3,
        "description": "Сумма и произведение корней приведённого квадратного уравнения.",
        "questions": [
            _question(
                "Не решая уравнение x² − 7x + 10 = 0, найди сумму корней.",
                "1. Для уравнения x² + px + q = 0 сумма корней равна −p. "
                "2. Здесь коэффициент при x равен −7, поэтому сумма корней равна 7. "
                "3. Вариант «−7» оставляет коэффициент без смены знака. "
                "4. Вариант «10» — это произведение корней, а не сумма. "
                "5. Вариант «−10» — произведение с лишним минусом.",
                "7",
                ["−7", "10", "−10"],
                ("vieta_sum", "x² − 7x + 10 = 0"),
            ),
            _question(
                "Не решая уравнение x² + 3x − 10 = 0, найди произведение корней.",
                "1. У приведённого квадратного уравнения произведение корней равно свободному члену. "
                "2. Свободный член равен −10, поэтому произведение корней равно −10. "
                "3. Вариант «10» теряет минус у свободного члена. "
                "4. Вариант «−3» — это сумма корней: коэффициент при x равен 3, сумма равна −3. "
                "5. Вариант «3» — эта сумма с противоположным знаком.",
                "−10",
                ["10", "−3", "3"],
                ("vieta_product", "x² + 3x − 10 = 0"),
            ),
            _question(
                "По теореме Виета найди все корни уравнения x² − 8x + 15 = 0.",
                "1. Сумма корней равна 8, произведение равно 15. "
                "2. Числа 3 и 5 подходят: 3 + 5 = 8 и 3 · 5 = 15. "
                "3. Проверка: 9 − 24 + 15 = 0 и 25 − 40 + 15 = 0. "
                "4. Вариант «x = −3 и x = −5» меняет знаки: сумма равна −8, а нужна 8. "
                "5. Вариант «x = 1 и x = 15» имеет произведение 15, но сумма равна 16, а не 8. "
                "6. Вариант «x = 3 и x = 8» оставляет один верный корень и подставляет коэффициент 8 вместо второго корня.",
                "x = 3 и x = 5",
                ["x = −3 и x = −5", "x = 1 и x = 15", "x = 3 и x = 8"],
                ("roots", "x² − 8x + 15 = 0"),
            ),
            _question(
                "Оба корня уравнения x² + px + q = 0 положительны. Какое утверждение верно?",
                "1. Произведение корней равно q. Оба корня положительны, поэтому q > 0. "
                "2. Сумма корней равна −p и тоже положительна, поэтому p < 0. "
                "3. Вариант «q < 0 и p < 0» неверен: при q < 0 произведение отрицательно, корни разных знаков. "
                "4. Вариант «q > 0 и p > 0» неверен: при p > 0 сумма −p отрицательна. "
                "5. Вариант «q = 0» означает, что один корень равен нулю, а нуль не положителен.",
                "q > 0 и p < 0",
                ["q < 0 и p < 0", "q > 0 и p > 0", "q = 0"],
                ("positive_roots",),
            ),
            _question(
                "Какое приведённое квадратное уравнение имеет корни 4 и −1?",
                "1. Сумма корней: 4 + (−1) = 3. Произведение: 4 · (−1) = −4. "
                "2. Приведённое уравнение имеет вид x² − (сумма)x + произведение, то есть x² − 3x − 4 = 0. "
                "3. Проверка: 16 − 12 − 4 = 0 и 1 + 3 − 4 = 0. "
                "4. Вариант «x² + 3x − 4 = 0» берёт сумму с другим знаком. "
                "5. Вариант «x² − 3x + 4 = 0» берёт произведение с другим знаком. "
                "6. Вариант «x² − 4x − 1 = 0» подставляет сами корни вместо суммы и произведения.",
                "x² − 3x − 4 = 0",
                ["x² + 3x − 4 = 0", "x² − 3x + 4 = 0", "x² − 4x − 1 = 0"],
                ("equation_for_roots", (4, -1)),
            ),
            _question(
                "Числа 1 и 6 — корни уравнения x² − 7x + 6 = 0. Какое обоснование верно?",
                "1. По теореме Виета сумма корней должна равняться 7, а произведение — 6. "
                "2. Проверяем числа: 1 + 6 = 7 и 1 · 6 = 6. Подстановка тоже даёт нуль: 1 − 7 + 6 = 0 и 36 − 42 + 6 = 0. "
                "3. Вариант «Сумма корней равна −7» путает знак суммы. "
                "4. Вариант «Произведение корней равно −6» путает знак произведения. "
                "5. Вариант «Оба числа положительны, поэтому они подходят» недостаточен: положительность не определяет корни.",
                "Сумма корней равна 7, а произведение равно 6",
                [
                    "Сумма корней равна −7",
                    "Произведение корней равно −6",
                    "Оба числа положительны, поэтому они подходят",
                ],
                ("vieta_justification", "x² − 7x + 6 = 0", (1, 6)),
            ),
        ],
    },
]


def _normalize(expr):
    return expr.translate(_NORMALIZE).replace(" ", "")


def _parse_poly(expr):
    text = _normalize(expr)
    if not text:
        raise CommandError(f"Пустое выражение: {expr}")
    if text[0] not in "+-":
        text = "+" + text
    position = 0
    quadratic = linear = constant = 0
    while position < len(text):
        match = _TERM.match(text, position)
        if match is None or match.end() == position:
            raise CommandError(f"Не разобрано выражение: {expr}")
        number, variable = match.group(2), match.group(3)
        if number == "" and variable is None:
            raise CommandError(f"Не разобрано выражение: {expr}")
        coefficient = int(number) if number else 1
        if match.group(1) == "-":
            coefficient = -coefficient
        if variable == "x^2":
            quadratic += coefficient
        elif variable == "x":
            linear += coefficient
        else:
            constant += coefficient
        position = match.end()
    return quadratic, linear, constant


def _as_quadratic(equation):
    if equation.count("=") != 1:
        raise CommandError(f"Нужно одно равенство: {equation}")
    left, right = (part.strip() for part in equation.split("="))
    left_coefficients = _parse_poly(left)
    right_coefficients = _parse_poly(right)
    coefficients = tuple(
        left_part - right_part
        for left_part, right_part in zip(left_coefficients, right_coefficients)
    )
    if coefficients[0] == 0:
        raise CommandError(f"Уравнение не квадратное: {equation}")
    return coefficients


def _real_roots(coefficients):
    quadratic, linear, constant = coefficients
    discriminant = linear * linear - 4 * quadratic * constant
    if discriminant < 0:
        return set()
    root = isqrt(discriminant)
    if root * root != discriminant:
        return None
    denominator = 2 * quadratic
    return {
        Fraction(-linear - root, denominator),
        Fraction(-linear + root, denominator),
    }


def _signed_number(text):
    normalized = text.translate(_NORMALIZE).strip()
    if not re.fullmatch(r"-?\d+", normalized):
        raise CommandError(f"Ожидалось целое число: {text}")
    return int(normalized)


def _parse_root_answer(text):
    normalized = text.translate(_NORMALIZE).strip()
    if normalized == "Нет действительных корней":
        return set()
    if _ROOT_SHAPE.fullmatch(normalized) is None:
        raise CommandError(f"Не разобран набор корней: {text}")
    return {Fraction(int(value)) for value in _ROOT_ANSWER.findall(normalized)}


def _visible(item, equation):
    parts = [item["text"], item["correct"], *item["wrongs"]]
    if equation not in " ".join(parts):
        raise CommandError(f"Уравнение не показано в вопросе: {equation}")


def _require_mentions(item):
    for wrong in item["wrongs"]:
        if wrong not in item["explanation"]:
            raise CommandError(f"Пояснение не разбирает вариант «{wrong}»: {item['text']}")


def _check_roots(item, equation):
    _visible(item, equation)
    expected = _real_roots(_as_quadratic(equation))
    actual = _parse_root_answer(item["correct"])
    if actual != expected:
        raise CommandError(f"Корни не совпали с уравнением: {item['text']}")
    if len(expected) > 1 and "все" not in item["text"].lower():
        raise CommandError(f"Для нескольких корней нужно спросить обо всех: {item['text']}")
    for wrong in item["wrongs"]:
        if _parse_root_answer(wrong) == expected:
            raise CommandError(f"Неверный вариант тоже является ответом: {item['text']}")


def _check_discriminant(item, equation):
    _visible(item, equation)
    quadratic, linear, constant = _as_quadratic(equation)
    expected = linear * linear - 4 * quadratic * constant
    match = re.fullmatch(r"D = (-?\d+)", item["correct"].translate(_NORMALIZE).strip())
    if match is None or int(match.group(1)) != expected:
        raise CommandError(f"Дискриминант указан неверно: {item['text']}")
    for wrong in item["wrongs"]:
        wrong_match = re.fullmatch(r"D = (-?\d+)", wrong.translate(_NORMALIZE).strip())
        if wrong_match is None or int(wrong_match.group(1)) == expected:
            raise CommandError(f"Вариант дискриминанта не отличается: {wrong}")


def _check_vieta(item, equation, product):
    _visible(item, equation)
    quadratic, linear, constant = _as_quadratic(equation)
    if quadratic != 1:
        raise CommandError(f"Теорема Виета в банке проверяется для приведённого уравнения: {equation}")
    expected = constant if product else -linear
    if _signed_number(item["correct"]) != expected:
        raise CommandError(f"Значение по теореме Виета не совпало: {item['text']}")
    for wrong in item["wrongs"]:
        if _signed_number(wrong) == expected:
            raise CommandError(f"Неверный вариант повторяет ответ: {item['text']}")


def _check_no_real_roots(item):
    options = [item["correct"], *item["wrongs"]]
    root_sets = [_real_roots(_as_quadratic(option)) for option in options]
    if root_sets[0] != set() or any(roots == set() for roots in root_sets[1:]):
        raise CommandError(f"Неверно отмечено уравнение без корней: {item['text']}")


def _check_equation_for_roots(item, roots):
    expected = {Fraction(root) for root in roots}
    correct_roots = _real_roots(_as_quadratic(item["correct"]))
    if correct_roots is None or correct_roots != expected:
        raise CommandError(f"Верное уравнение имеет другие корни: {item['text']}")
    for wrong in item["wrongs"]:
        if _real_roots(_as_quadratic(wrong)) == expected:
            raise CommandError(f"Неверное уравнение имеет те же корни: {wrong}")
    if "4" not in item["text"] or "−1" not in item["text"]:
        raise CommandError(f"В вопросе нужно назвать оба корня: {item['text']}")


def _check_justification(item, equation, roots):
    _visible(item, equation)
    coefficients = _as_quadratic(equation)
    if _real_roots(coefficients) != {Fraction(root) for root in roots}:
        raise CommandError(f"Указанные числа не являются корнями: {item['text']}")
    quadratic, linear, constant = coefficients
    if -linear != 7 or constant != 6:
        raise CommandError(f"Сумма или произведение разобраны неверно: {item['text']}")
    if item["correct"] != "Сумма корней равна 7, а произведение равно 6":
        raise CommandError(f"Верное обоснование изменилось: {item['text']}")


def _check_item(item):
    kind = item["check"][0]
    if kind == "roots":
        _check_roots(item, item["check"][1])
    elif kind == "discriminant":
        _check_discriminant(item, item["check"][1])
    elif kind == "vieta_sum":
        _check_vieta(item, item["check"][1], product=False)
    elif kind == "vieta_product":
        _check_vieta(item, item["check"][1], product=True)
    elif kind == "no_real_roots":
        _check_no_real_roots(item)
    elif kind == "equation_for_roots":
        _check_equation_for_roots(item, item["check"][1])
    elif kind == "vieta_justification":
        _check_justification(item, item["check"][1], item["check"][2])
    elif kind == "d_positive":
        if item["correct"] != "Два различных корня":
            raise CommandError(f"Неверный вывод для D > 0: {item['text']}")
    elif kind == "positive_roots":
        if item["correct"] != "q > 0 и p < 0":
            raise CommandError(f"Неверный вывод о знаках коэффициентов: {item['text']}")
    else:
        raise CommandError(f"Неизвестная проверка: {kind}")


def _validate_bank():
    if [skill["name"] for skill in BANK] != [
        "Неполные квадратные уравнения",
        "Дискриминант",
        "Теорема Виета",
    ]:
        raise CommandError("Набор навыков темы не совпадает с планом.")
    seen_texts = set()
    for skill in BANK:
        if skill["order"] not in (1, 2, 3):
            raise CommandError(f"Неверный порядок навыка: {skill['name']}")
        if len(skill["name"]) > 150 or not skill["description"].strip():
            raise CommandError(f"Некорректное описание навыка: {skill['name']}")
        if len(skill["questions"]) != 6:
            raise CommandError(f"В навыке «{skill['name']}» должно быть 6 вопросов.")
        for item in skill["questions"]:
            answers = [item["correct"], *item["wrongs"]]
            if item["text"] in seen_texts:
                raise CommandError(f"Повторяется текст вопроса: {item['text']}")
            seen_texts.add(item["text"])
            if len(answers) != 4 or len(set(answers)) != 4:
                raise CommandError(f"Нужны четыре разных ответа: {item['text']}")
            if not item["explanation"].strip():
                raise CommandError(f"Нет объяснения: {item['text']}")
            if any(len(answer) > 255 for answer in answers):
                raise CommandError(f"Слишком длинный вариант: {item['text']}")
            _require_mentions(item)
            _check_item(item)
    if len(seen_texts) != 18:
        raise CommandError(f"В банке {len(seen_texts)} вопросов, ожидалось 18.")


def _desired_options(item, index):
    options = [(wrong, False) for wrong in item["wrongs"]]
    options.insert(index % 4, (item["correct"], True))
    return options


def _subject():
    linear_topics = list(Topic.objects.filter(name=LINEAR_TOPIC_NAME).select_related("subject"))
    if len(linear_topics) > 1:
        raise CommandError("Тем «Линейные уравнения» несколько. Новая тема не создана.")
    if len(linear_topics) == 1:
        return linear_topics[0].subject
    subjects = list(Subject.objects.filter(name=SUBJECT_NAME))
    if len(subjects) > 1:
        raise CommandError("Предметов «Математика» несколько. Новый предмет не создан.")
    if len(subjects) == 1:
        return subjects[0]
    if Subject.objects.filter(slug=SUBJECT_SLUG).exists():
        raise CommandError("Адрес предмета matematika уже занят. Предмет не изменён.")
    return Subject.objects.create(name=SUBJECT_NAME, slug=SUBJECT_SLUG)


def _topic(subject):
    topics = list(Topic.objects.filter(name=TOPIC_NAME))
    if len(topics) > 1:
        raise CommandError("Тем «Квадратные уравнения» несколько. Записи не изменены.")
    if len(topics) == 1:
        topic = topics[0]
        if topic.subject_id != subject.id or topic.slug != TOPIC_SLUG or topic.description != TOPIC_DESCRIPTION:
            raise CommandError("Тема «Квадратные уравнения» уже есть, но её данные отличаются. Запись не изменена.")
        return topic
    if Topic.objects.filter(subject=subject, slug=TOPIC_SLUG).exists():
        raise CommandError("Адрес темы kvadratnye-uravneniya уже занят. Запись не изменена.")
    return Topic.objects.create(
        subject=subject,
        name=TOPIC_NAME,
        slug=TOPIC_SLUG,
        description=TOPIC_DESCRIPTION,
    )


def _skill(topic, skill_data):
    skills = list(Skill.objects.filter(topic=topic, name=skill_data["name"]))
    if len(skills) > 1:
        raise CommandError(f"Навык «{skill_data['name']}» повторяется. Записи не изменены.")
    if len(skills) == 1:
        skill = skills[0]
        if skill.order != skill_data["order"] or skill.description != skill_data["description"]:
            raise CommandError(f"Навык «{skill.name}» уже есть, но данные отличаются. Запись не изменена.")
        return skill
    return Skill.objects.create(
        topic=topic,
        name=skill_data["name"],
        order=skill_data["order"],
        description=skill_data["description"],
    )


def _raise_mismatch(question):
    raise CommandError(f"Вопрос уже есть, но данные не совпадают. Запись не изменена: {question.text}")


def _existing_question(skill, item):
    matches = list(skill.questions.filter(text=item["text"]))
    if len(matches) > 1:
        raise CommandError(f"Текст вопроса повторяется в навыке. Записи не изменены: {item['text']}")
    return matches[0] if matches else None


def _assert_question_matches(question, item, index):
    if question.difficulty != 1 or question.explanation != item["explanation"]:
        _raise_mismatch(question)
    actual = list(question.options.order_by("order", "pk"))
    desired = _desired_options(item, index)
    if len(actual) != 4:
        _raise_mismatch(question)
    for order, option, (text, is_correct) in zip(range(1, 5), actual, desired):
        if option.text != text or option.is_correct != is_correct or option.order != order:
            _raise_mismatch(question)


def _create_question(skill, item, index):
    question = Question.objects.create(
        skill=skill,
        text=item["text"],
        difficulty=1,
        explanation=item["explanation"],
    )
    for order, (text, is_correct) in enumerate(_desired_options(item, index), start=1):
        AnswerOption.objects.create(
            question=question,
            text=text,
            is_correct=is_correct,
            order=order,
        )


def _sync_skill_questions(skill, items):
    known_texts = {item["text"] for item in items}
    extras = skill.questions.exclude(text__in=known_texts)
    if extras.exists():
        raise CommandError(
            f"У навыка «{skill.name}» есть вопросы вне банка. Они не изменены, команда остановлена."
        )
    created = 0
    for index, item in enumerate(items):
        question = _existing_question(skill, item)
        if question is None:
            _create_question(skill, item, index)
            created += 1
        else:
            _assert_question_matches(question, item, index)
    return created


def _verify(topic):
    if topic.skills.count() != 3:
        raise CommandError("В теме должно быть три навыка.")
    for skill_data in BANK:
        skill = Skill.objects.filter(topic=topic, name=skill_data["name"]).first()
        if skill is None:
            raise CommandError(f"Навык не создан: {skill_data['name']}")
        questions = list(skill.questions.all())
        if len(questions) != 6:
            raise CommandError(f"«{skill.name}»: в базе {len(questions)} вопросов, ожидалось 6.")
        for question in questions:
            if question.difficulty != 1:
                raise CommandError(f"Сложность не 1: {question.text}")
            options = list(question.options.all())
            correct_count = sum(option.is_correct for option in options)
            if len(options) != 4 or correct_count != 1 or len({option.text for option in options}) != 4:
                raise CommandError(f"Варианты вопроса некорректны: {question.text}")


class Command(BaseCommand):
    help = "Добавляет новые темы банка, не изменяя уже сохранённые вопросы и ответы."

    def handle(self, *args, **options):
        _validate_bank()
        with transaction.atomic():
            subject = _subject()
            topic = _topic(subject)
            created = 0
            for skill_data in BANK:
                skill = _skill(topic, skill_data)
                created += _sync_skill_questions(skill, skill_data["questions"])
            _verify(topic)
        self.stdout.write(
            self.style.SUCCESS(
                "Тема «Квадратные уравнения»: "
                f"новых вопросов {created}, всего в теме 18. Существующие вопросы не изменялись."
            )
        )
