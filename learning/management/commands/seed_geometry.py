"""Добавляет тему «Геометрия», не изменяя уже сохранённые вопросы и ответы."""

from math import gcd, isqrt
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from learning.geometry_figures import FIGURES, render
from learning.models import AnswerOption, Question, Skill, Subject, Topic

TOPIC_NAME = "Геометрия"
TOPIC_SLUG = "geometriya"
TOPIC_DESCRIPTION = "Углы, треугольники, теорема Пифагора и первые тригонометрические соотношения."
SUBJECT_NAME = "Математика"
SUBJECT_SLUG = "matematika"
LINEAR_TOPIC_NAME = "Линейные уравнения"


def _question(text, explanation, correct, wrongs, check, diagram):
    return {
        "text": text,
        "explanation": explanation,
        "correct": correct,
        "wrongs": wrongs,
        "check": check,
        "diagram": diagram,
    }


BANK = [
    {
        "name": "Углы и треугольники",
        "order": 1,
        "description": "Сумма углов, равнобедренный треугольник, вертикальные и смежные углы.",
        "questions": [
            _question(
                "Найди неизвестный угол треугольника, если два других угла равны 50° и 60°.",
                "1. Сумма углов треугольника равна 180°. "
                "2. Неизвестный угол: 180° − 50° − 60° = 70°. "
                "3. Вариант «110°» складывает данные углы вместо того, чтобы дополнить их до 180°. "
                "4. Вариант «90°» был бы верен только для прямоугольного треугольника, а здесь прямой угол не задан. "
                "5. Вариант «80°» получается, если из 180° вычесть 100° вместо 110°.",
                "70°",
                ["110°", "90°", "80°"],
                ("third", 50, 60),
                "geometry/angles-01.svg",
            ),
            _question(
                "В равнобедренном треугольнике угол между равными сторонами равен 40°. Чему равен угол при основании?",
                "1. Углы при основании равнобедренного треугольника равны. "
                "2. Вместе они составляют 180° − 40° = 140°, поэтому каждый равен 70°. "
                "3. Вариант «40°» повторяет угол между равными сторонами. "
                "4. Вариант «140°» — это сумма обоих углов при основании, а не один из них. "
                "5. Вариант «100°» получается, если из 180° вычесть 80° вместо 40°.",
                "70°",
                ["40°", "140°", "100°"],
                ("base_angles", 40),
                "geometry/angles-02.svg",
            ),
            _question(
                "Две прямые пересекаются. Один из образовавшихся углов равен 35°. Чему равен вертикальный ему угол?",
                "1. Вертикальные углы равны. "
                "2. Значит, искомый угол тоже равен 35°. "
                "3. Вариант «145°» — это смежный угол: 180° − 35°. "
                "4. Вариант «55°» дополняет 35° до 90°. "
                "5. Вариант «70°» — это удвоенный данный угол.",
                "35°",
                ["145°", "55°", "70°"],
                ("vertical", 35),
                "geometry/angles-03.svg",
            ),
            _question(
                "Луч выходит из точки на прямой и образует с ней угол 120°. Чему равен смежный с ним угол?",
                "1. Смежные углы, образующие развёрнутый угол, в сумме дают 180°. "
                "2. 180° − 120° = 60°. "
                "3. Вариант «120°» повторяет данный угол. "
                "4. Вариант «90°» получился бы, если бы данный угол был прямым. "
                "5. Вариант «30°» — это половина искомого угла, а не сам угол.",
                "60°",
                ["120°", "90°", "30°"],
                ("adjacent", 120),
                "geometry/angles-04.svg",
            ),
            _question(
                "Два угла треугольника равны 50° и 60°. Чему равен внешний угол при третьей вершине?",
                "1. Внешний угол треугольника равен сумме двух внутренних углов, не смежных с ним. "
                "2. 50° + 60° = 110°. "
                "3. Вариант «70°» — это внутренний угол при той же вершине: 180° − 110°. "
                "4. Вариант «130°» складывает 70° и 60°. "
                "5. Вариант «100°» складывает 50° и 50° вместо 50° и 60°.",
                "110°",
                ["70°", "130°", "100°"],
                ("exterior", 50, 60),
                "geometry/angles-05.svg",
            ),
            _question(
                "Все стороны треугольника равны. Чему равен каждый его угол?",
                "1. У треугольника с равными сторонами равны и все углы. "
                "2. Каждый угол равен 180° / 3 = 60°. "
                "3. Вариант «90°» — прямой угол, в таком треугольнике его нет. "
                "4. Вариант «45°» — половина прямого угла. "
                "5. Вариант «180°» — сумма всех углов, а не один угол.",
                "60°",
                ["90°", "45°", "180°"],
                ("equilateral",),
                "geometry/angles-06.svg",
            ),
        ],
    },
    {
        "name": "Теорема Пифагора",
        "order": 2,
        "description": "Гипотенуза, катет и проверка прямоугольного треугольника.",
        "questions": [
            _question(
                "Катеты прямоугольного треугольника равны 3 и 4. Найди гипотенузу.",
                "1. По теореме Пифагора квадрат гипотенузы равен 3² + 4² = 9 + 16 = 25. "
                "2. Гипотенуза равна 5, потому что 5² = 25. "
                "3. Вариант «7» складывает катеты. "
                "4. Вариант «6» — это 3 + 4 − 1, а не корень из 25. "
                "5. Вариант «25» — квадрат гипотенузы, а не её длина.",
                "5",
                ["7", "6", "25"],
                ("hypotenuse", 3, 4),
                "geometry/pythagoras-01.svg",
            ),
            _question(
                "Катеты прямоугольного треугольника равны 6 и 8. Найди гипотенузу.",
                "1. Квадрат гипотенузы равен 6² + 8² = 36 + 64 = 100. "
                "2. Гипотенуза равна 10, потому что 10² = 100. "
                "3. Вариант «14» складывает катеты. "
                "4. Вариант «12» — это 6 + 8 − 2. "
                "5. Вариант «100» — квадрат гипотенузы, а не её длина.",
                "10",
                ["14", "12", "100"],
                ("hypotenuse", 6, 8),
                "geometry/pythagoras-02.svg",
            ),
            _question(
                "Гипотенуза прямоугольного треугольника равна 13, один катет равен 5. Найди второй катет.",
                "1. Квадрат второго катета равен 13² − 5² = 169 − 25 = 144. "
                "2. Второй катет равен 12, потому что 12² = 144. "
                "3. Вариант «8» — катет другого прямоугольного треугольника, со сторонами 6, 8 и 10. "
                "4. Вариант «18» складывает 13 и 5. "
                "5. Вариант «9» не является корнем из 144.",
                "12",
                ["8", "18", "9"],
                ("leg", 13, 5),
                "geometry/pythagoras-03.svg",
            ),
            _question(
                "Гипотенуза прямоугольного треугольника равна 10, один катет равен 6. Найди второй катет.",
                "1. Квадрат второго катета равен 10² − 6² = 100 − 36 = 64. "
                "2. Второй катет равен 8, потому что 8² = 64. "
                "3. Вариант «4» — это разность 10 и 6. "
                "4. Вариант «16» — это 4², а не искомый катет. "
                "5. Вариант «2» — это 10 − 8.",
                "8",
                ["4", "16", "2"],
                ("leg", 10, 6),
                "geometry/pythagoras-04.svg",
            ),
            _question(
                "Можно ли построить прямоугольный треугольник со сторонами 6, 8 и 10?",
                "1. Наибольшая сторона равна 10. Сравниваем 6² + 8² и 10². "
                "2. 36 + 64 = 100 и 10² = 100, поэтому треугольник прямоугольный. "
                "3. Вариант «Нет: 6 + 8 не равно 10» сравнивает сумму сторон, а не квадраты. К тому же 6 + 8 больше 10, треугольник существует. "
                "4. Вариант «Нет: 36 + 64 = 90» неверно считает сумму: 36 + 64 = 100. "
                "5. Вариант «Нет: треугольник остроугольный» подошёл бы, если бы сумма квадратов двух меньших сторон была больше квадрата большей.",
                "Да: 6² + 8² = 10²",
                ["Нет: 6 + 8 не равно 10", "Нет: 36 + 64 = 90", "Нет: треугольник остроугольный"],
                ("right_triple", 6, 8, 10),
                "geometry/pythagoras-05.svg",
            ),
            _question(
                "Катеты прямоугольного треугольника равны 5 и 12. Найди гипотенузу.",
                "1. Квадрат гипотенузы равен 5² + 12² = 25 + 144 = 169. "
                "2. Гипотенуза равна 13, потому что 13² = 169. "
                "3. Вариант «17» складывает катеты. "
                "4. Вариант «7» — это разность 12 и 5. "
                "5. Вариант «11» не удовлетворяет равенству 5² + 12² = 169.",
                "13",
                ["17", "7", "11"],
                ("hypotenuse", 5, 12),
                "geometry/pythagoras-06.svg",
            ),
        ],
    },
    {
        "name": "Геометрия с элементами тригонометрии",
        "order": 3,
        "description": "Катеты при углах 30° и 45°, синус, косинус и тангенс.",
        "questions": [
            _question(
                "В прямоугольном треугольнике острый угол равен 30°, гипотенуза равна 10. Найди противолежащий этому углу катет.",
                "1. Катет напротив угла 30° равен половине гипотенузы. "
                "2. 10 / 2 = 5. "
                "3. Вариант «10» повторяет гипотенузу. "
                "4. Вариант «8» близок к длине прилежащего катета, но сам прилежащий катет здесь не целое число. "
                "5. Вариант «6» не равен половине гипотенузы.",
                "5",
                ["10", "8", "6"],
                ("opposite_30", 10),
                "geometry/trig-01.svg",
            ),
            _question(
                "В прямоугольном треугольнике острый угол равен 45°, прилежащий к нему катет равен 6. Найди противолежащий катет.",
                "1. Если острый угол равен 45°, второй острый угол тоже равен 45°. "
                "2. Катеты такого треугольника равны, поэтому противолежащий катет равен 6. "
                "3. Вариант «3» — половина данного катета. "
                "4. Вариант «12» — удвоенный катет. "
                "5. Вариант «9» складывает 6 и 3.",
                "6",
                ["3", "12", "9"],
                ("opposite_45", 6),
                "geometry/trig-02.svg",
            ),
            _question(
                "На чертеже угол A — острый угол прямоугольного треугольника. Противолежащий ему катет равен 3, гипотенуза равна 5. Чему равен sin A?",
                "1. Синус острого угла равен отношению противолежащего катета к гипотенузе. "
                "2. Этот катет равен 3, гипотенуза равна 5, поэтому синус равен 3/5. "
                "3. Вариант «4/5» — это косинус: прилежащий катет 4 делят на гипотенузу. "
                "4. Вариант «3/4» делит противолежащий катет на прилежащий, так получают тангенс. "
                "5. Вариант «5/3» переворачивает отношение катета и гипотенузы.",
                "3/5",
                ["4/5", "3/4", "5/3"],
                ("sin_ratio", 3, 5),
                "geometry/trig-03.svg",
            ),
            _question(
                "На чертеже угол A — острый угол прямоугольного треугольника. Прилежащий к нему катет равен 8, гипотенуза равна 10. Чему равен cos A?",
                "1. Косинус острого угла равен отношению прилежащего катета к гипотенузе. "
                "2. 8/10 сокращается до 4/5. "
                "3. Вариант «3/5» — это синус: второй катет равен 6, а 6/10 = 3/5. "
                "4. Вариант «4/3» делит прилежащий катет на противолежащий. "
                "5. Вариант «5/4» переворачивает косинус.",
                "4/5",
                ["3/5", "4/3", "5/4"],
                ("cos_ratio", 8, 10),
                "geometry/trig-04.svg",
            ),
            _question(
                "Чему равен sin 30°?",
                "1. В прямоугольном треугольнике катет напротив угла 30° равен половине гипотенузы. "
                "2. Поэтому синус этого угла равен 1/2. "
                "3. Вариант «√3/2» равен синусу 60° и косинусу 30°. "
                "4. Вариант «1» равен синусу 90°. "
                "5. Вариант «0» равен синусу 0°.",
                "1/2",
                ["√3/2", "1", "0"],
                ("sin_30",),
                "geometry/trig-05.svg",
            ),
            _question(
                "Чему равен tg 45°?",
                "1. Тангенс угла равен отношению противолежащего катета к прилежащему. "
                "2. При угле 45° катеты равны, поэтому тангенс равен 1. "
                "3. Вариант «1/2» равен синусу 30°. "
                "4. Вариант «√3/2» равен синусу 60°. "
                "5. Вариант «0» равен тангенсу 0°.",
                "1",
                ["1/2", "√3/2", "0"],
                ("tan_45",),
                "geometry/trig-06.svg",
            ),
        ],
    },
]


def _mentions(explanation, answer):
    start = 0
    while True:
        index = explanation.find(answer, start)
        if index < 0:
            return False
        after = index + len(answer)
        before = explanation[index - 1] if index else ""
        if after < len(explanation) and explanation[after] in "0123456789/":
            start = index + 1
            continue
        if before in "0123456789/":
            start = index + 1
            continue
        return True


def _square(value):
    if value < 0:
        raise CommandError("Отрицательная длина в проверке Пифагора.")
    root = isqrt(value)
    if root * root != value:
        raise CommandError(f"{value} не является квадратом целого числа.")
    return root


def _expect(item, expected):
    if item["correct"] != expected:
        raise CommandError(f"Верный ответ не совпал с решением: {item['text']}")
    if expected in item["wrongs"]:
        raise CommandError(f"Верный ответ повторяется среди неверных: {item['text']}")


def _labels(spec):
    return set(spec.get("side_labels", {}).values()) | set(spec.get("angle_labels", {}).values())


def _check_item(item):
    kind, *args = item["check"]
    spec = FIGURES[item["diagram"]]
    if kind == "third":
        first, second = args
        _expect(item, f"{180 - first - second}°")
        if spec["angles"] != {"A": first, "B": second, "C": 180 - first - second}:
            raise CommandError(f"Чертёж не совпадает с углами условия: {item['text']}")
        if item["correct"] in _labels(spec):
            raise CommandError(f"Искомый угол подписан на чертеже: {item['text']}")
    elif kind == "base_angles":
        vertex, = args
        _expect(item, f"{(180 - vertex) // 2}°")
        if spec["angles"]["C"] != vertex or spec["angle_labels"] != {"C": f"{vertex}°"}:
            raise CommandError(f"На чертеже неверно отмечен угол между равными сторонами: {item['text']}")
        if set(spec["ticks"]) != {"AC", "BC"}:
            raise CommandError(f"Равные стороны не отмечены: {item['text']}")
    elif kind == "vertical":
        given, = args
        _expect(item, f"{given}°")
        if spec["angle"] != given or spec.get("once") != [f"{given}°"]:
            raise CommandError(f"Вертикальный угол отмечен больше одного раза: {item['text']}")
    elif kind == "adjacent":
        given, = args
        _expect(item, f"{180 - given}°")
        if spec["angle"] != given or item["correct"] in _labels(spec):
            raise CommandError(f"Смежный угол уже подписан: {item['text']}")
    elif kind == "exterior":
        first, second = args
        _expect(item, f"{first + second}°")
        if not spec.get("exterior") or spec["angles"]["A"] != first or spec["angles"]["B"] != second:
            raise CommandError(f"Внешний угол на чертеже не соответствует условию: {item['text']}")
        if item["correct"] in _labels(spec):
            raise CommandError(f"Внешний угол подписан заранее: {item['text']}")
    elif kind == "equilateral":
        _expect(item, "60°")
        if spec["angles"] != {"A": 60, "B": 60, "C": 60} or spec.get("angle_labels"):
            raise CommandError(f"Равносторонний треугольник подписан неверно: {item['text']}")
        if set(spec["ticks"]) != {"AB", "BC", "CA"}:
            raise CommandError(f"Равные стороны равностороннего треугольника не отмечены: {item['text']}")
    elif kind == "hypotenuse":
        first, second = args
        answer = _square(first * first + second * second)
        _expect(item, str(answer))
        lengths = spec["lengths"]
        legs = sorted((lengths["AC"], lengths["BC"]))
        if legs != sorted((first, second)) or abs(lengths["AB"] - answer) > 0.001:
            raise CommandError(f"Стороны чертежа не образуют эту тройку: {item['text']}")
        if str(answer) in _labels(spec) or spec.get("right_at") != "C":
            raise CommandError(f"Гипотенуза подписана заранее или нет прямого угла: {item['text']}")
    elif kind == "leg":
        hypotenuse, leg = args
        answer = _square(hypotenuse * hypotenuse - leg * leg)
        _expect(item, str(answer))
        lengths = spec["lengths"]
        known = [lengths["AC"], lengths["BC"]]
        if hypotenuse not in (round(lengths["AB"]),) or leg not in known or answer not in known:
            raise CommandError(f"Катеты на чертеже не совпадают с условием: {item['text']}")
        if str(answer) in _labels(spec) or str(hypotenuse) not in _labels(spec) or str(leg) not in _labels(spec):
            raise CommandError(f"На чертеже подписана не та сторона: {item['text']}")
        if spec.get("right_at") != "C":
            raise CommandError(f"Прямой угол не отмечен: {item['text']}")
    elif kind == "right_triple":
        first, second, third = args
        if first * first + second * second != third * third:
            raise CommandError(f"Стороны не образуют прямоугольный треугольник: {item['text']}")
        _expect(item, "Да: 6² + 8² = 10²")
        if spec["kind"] != "segments" or spec["lengths"] != [first, second, third]:
            raise CommandError(f"Отрезки на чертеже не равны сторонам из условия: {item['text']}")
    elif kind == "opposite_30":
        hypotenuse, = args
        _expect(item, str(hypotenuse // 2))
        if spec["angles"]["A"] != 30 or spec["lengths"]["AB"] != hypotenuse:
            raise CommandError(f"Угол 30° или гипотенуза на чертеже другие: {item['text']}")
        if spec["lengths"]["BC"] * 2 != hypotenuse or item["correct"] in _labels(spec):
            raise CommandError(f"Противолежащий катет подписан заранее: {item['text']}")
    elif kind == "opposite_45":
        adjacent, = args
        _expect(item, str(adjacent))
        if spec["angles"]["A"] != 45 or spec["lengths"]["AC"] != adjacent or spec["lengths"]["BC"] != adjacent:
            raise CommandError(f"Катеты при угле 45° на чертеже не равны: {item['text']}")
        if spec.get("once") != [str(adjacent), "45°"] or spec["side_labels"] != {"AC": str(adjacent)}:
            raise CommandError(f"Противолежащий катет подписан отдельно: {item['text']}")
    elif kind == "sin_ratio":
        opposite, hypotenuse = args
        adjacent = _square(hypotenuse * hypotenuse - opposite * opposite)
        _expect(item, f"{opposite}/{hypotenuse}")
        lengths = spec["lengths"]
        if lengths["BC"] != opposite or lengths["AC"] != adjacent or abs(lengths["AB"] - hypotenuse) > 0.001:
            raise CommandError(f"Стороны для синуса не совпадают с чертежом: {item['text']}")
        if spec.get("angle_marks") != ["A"] or spec.get("right_at") != "C":
            raise CommandError(f"Угол A или прямой угол не отмечены: {item['text']}")
    elif kind == "cos_ratio":
        adjacent, hypotenuse = args
        opposite = _square(hypotenuse * hypotenuse - adjacent * adjacent)
        reduced = gcd(adjacent, hypotenuse)
        _expect(item, f"{adjacent // reduced}/{hypotenuse // reduced}")
        lengths = spec["lengths"]
        if lengths["AC"] != adjacent or lengths["BC"] != opposite or abs(lengths["AB"] - hypotenuse) > 0.001:
            raise CommandError(f"Стороны для косинуса не совпадают с чертежом: {item['text']}")
        if str(opposite) in _labels(spec) or spec.get("angle_marks") != ["A"]:
            raise CommandError(f"Для косинуса подписан противолежащий катет: {item['text']}")
    elif kind == "sin_30":
        _expect(item, "1/2")
        if spec["angles"] != {"A": 30.0, "B": 60.0, "C": 90.0} or spec.get("side_labels"):
            raise CommandError(f"Эталонный треугольник для sin 30° неверен: {item['text']}")
    elif kind == "tan_45":
        _expect(item, "1")
        if spec["angles"]["A"] != 45 or spec["angles"]["B"] != 45 or spec.get("side_labels"):
            raise CommandError(f"Треугольник для tg 45° неверен: {item['text']}")
        if spec["lengths"]["AC"] != spec["lengths"]["BC"]:
            raise CommandError(f"Катеты при tg 45° не равны: {item['text']}")
    else:
        raise CommandError(f"Неизвестная проверка: {kind}")


def _svg_file(relative):
    root = (Path(settings.BASE_DIR) / "static").resolve()
    path = (root / relative).resolve()
    if path.suffix != ".svg" or root not in path.parents or not path.is_file():
        raise CommandError(f"Локальный чертёж не найден: {relative}")
    expected = render(FIGURES[relative])
    actual = path.read_text(encoding="utf-8")
    if actual != expected:
        raise CommandError(f"Файл чертежа не совпадает с проверенным рисунком: {relative}")
    return path


def _validate_bank():
    if [skill["name"] for skill in BANK] != [
        "Углы и треугольники",
        "Теорема Пифагора",
        "Геометрия с элементами тригонометрии",
    ]:
        raise CommandError("Набор навыков темы не совпадает с планом.")
    if len(FIGURES) != 18:
        raise CommandError("В наборе должно быть 18 чертежей.")
    seen_texts = set()
    seen_diagrams = set()
    for skill in BANK:
        if len(skill["questions"]) != 6:
            raise CommandError(f"В навыке «{skill['name']}» должно быть 6 вопросов.")
        for item in skill["questions"]:
            answers = [item["correct"], *item["wrongs"]]
            if item["text"] in seen_texts:
                raise CommandError(f"Повторяется текст вопроса: {item['text']}")
            seen_texts.add(item["text"])
            if item["diagram"] in seen_diagrams or item["diagram"] not in FIGURES:
                raise CommandError(f"Чертёж вопроса не уникален: {item['text']}")
            seen_diagrams.add(item["diagram"])
            if len(answers) != 4 or len(set(answers)) != 4:
                raise CommandError(f"Нужны четыре разных ответа: {item['text']}")
            if any(len(answer) > 255 for answer in answers):
                raise CommandError(f"Слишком длинный вариант: {item['text']}")
            if not item["explanation"].strip():
                raise CommandError(f"Нет объяснения: {item['text']}")
            for wrong in item["wrongs"]:
                if not _mentions(item["explanation"], wrong):
                    raise CommandError(f"Объяснение не разбирает вариант «{wrong}»: {item['text']}")
            _check_item(item)
            _svg_file(item["diagram"])
    if len(seen_texts) != 18 or seen_diagrams != set(FIGURES):
        raise CommandError("Не у каждого вопроса есть собственный чертёж.")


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
        raise CommandError("Тем «Геометрия» несколько. Записи не изменены.")
    if len(topics) == 1:
        topic = topics[0]
        if topic.subject_id != subject.id or topic.slug != TOPIC_SLUG or topic.description != TOPIC_DESCRIPTION:
            raise CommandError("Тема «Геометрия» уже есть, но её данные отличаются. Запись не изменена.")
        return topic
    if Topic.objects.filter(subject=subject, slug=TOPIC_SLUG).exists():
        raise CommandError("Адрес темы geometriya уже занят. Запись не изменена.")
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
    if question.difficulty != 1 or question.explanation != item["explanation"] or question.diagram != item["diagram"]:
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
        diagram=item["diagram"],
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
    if topic.skills.count() != 3 or topic.subject.name != SUBJECT_NAME:
        raise CommandError("Тема геометрии не привязана к предмету «Математика» или в ней не три навыка.")
    diagrams = []
    for skill_data in BANK:
        skill = Skill.objects.filter(topic=topic, name=skill_data["name"]).first()
        if skill is None or skill.questions.count() != 6:
            raise CommandError(f"Навык не заполнен: {skill_data['name']}")
        for question in skill.questions.all():
            options = list(question.options.all())
            if question.difficulty != 1 or len(options) != 4 or sum(option.is_correct for option in options) != 1:
                raise CommandError(f"Варианты вопроса некорректны: {question.text}")
            if not question.diagram_static:
                raise CommandError(f"У вопроса нет безопасного пути к чертежу: {question.text}")
            diagrams.append(question.diagram)
    if len(set(diagrams)) != 18:
        raise CommandError("Чертежи вопросов повторяются.")


class Command(BaseCommand):
    help = "Добавляет тему «Геометрия», не изменяя уже сохранённые вопросы и ответы."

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
                "Тема «Геометрия»: "
                f"новых вопросов {created}, всего в теме 18. Существующие вопросы не изменялись."
            )
        )
