"""Школьные SVG-чертежи для темы «Геометрия».

Координаты строятся по условию задания. Число на чертеже появляется только
если оно дано в условии; искомое значение в подписи не попадает.
"""

import math
import re
from html import escape


def render(spec):
    kind = spec["kind"]
    if kind == "triangle":
        body, texts = _triangle(spec)
    elif kind == "vertical":
        body, texts = _vertical(spec)
    elif kind == "adjacent":
        body, texts = _adjacent(spec)
    elif kind == "segments":
        body, texts = _segments(spec)
    else:
        raise ValueError(f"Неизвестный чертёж: {kind}")
    title = spec["title"]
    for item in spec["required"]:
        if item not in texts:
            raise ValueError(f"На чертеже нет подписи {item}: {title}")
    for item in spec["forbidden"]:
        if item in texts or item in title:
            raise ValueError(f"Чертёж заранее показывает «{item}»: {title}")
    for item in spec.get("once", []):
        if texts.count(item) != 1:
            raise ValueError(f"Подпись «{item}» должна быть ровно одна: {title}")
    svg = _document(title, body)
    lowered = svg.lower().replace('xmlns="http://www.w3.org/2000/svg"', "")
    if spec.get("right_at"):
        if body.count("right-angle") != 1:
            raise ValueError(f"Прямой угол не отмечен: {title}")
    elif "right-angle" in body:
        raise ValueError(f"Прямой угол отмечен зря: {title}")
    for token in ("<script", "<image", "<foreignobject", "href=", "http://", "https://"):
        if token in lowered:
            raise ValueError(f"В чертеже запрещённая ссылка: {title}")
    return svg


def _document(title, body):
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 360 240">\n'
        f"  <title>{escape(title)}</title>\n"
        "  <style>\n"
        "    .ink { fill: none; stroke: #241c38; stroke-width: 2.25; stroke-linecap: round; stroke-linejoin: round; }\n"
        "    .mark { fill: none; stroke: #241c38; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; }\n"
        "    text { fill: #241c38; font-family: \"Segoe UI\", sans-serif; font-size: 16px; font-weight: 700; }\n"
        "    .note { font-size: 13px; font-weight: 600; }\n"
        "  </style>\n"
        f"{body}</svg>\n"
    )


def _triangle(spec):
    angle_a = spec["angles"]["A"]
    angle_b = spec["angles"]["B"]
    angle_c = spec["angles"]["C"]
    if abs(angle_a + angle_b + angle_c - 180) > 0.01:
        raise ValueError("Сумма углов треугольника не равна 180°.")
    base = spec.get("base", 180)
    apex_a, apex_b, apex_c = _triangle_points(angle_a, angle_b, base)
    _assert_angle(apex_a, apex_b, apex_c, angle_a, "A")
    _assert_angle(apex_b, apex_a, apex_c, angle_b, "B")
    _assert_angle(apex_c, apex_a, apex_b, angle_c, "C")
    extra = []
    extension = None
    if spec.get("exterior"):
        extension = _beyond(apex_c, apex_b, distance=base * 0.42)
        extra.append(extension)
        exterior = _angle_degrees(apex_c, apex_a, extension)
        expected = angle_a + angle_b
        if abs(exterior - expected) > 0.2:
            raise ValueError(f"Внешний угол на чертеже {exterior:.2f}, ожидалось {expected:.2f}.")
    points = {
        "A": apex_a,
        "B": apex_b,
        "C": apex_c,
    }
    canvas = _Canvas([apex_a, apex_b, apex_c, *extra])
    parts = [
        _line(canvas, apex_a, apex_b),
        _line(canvas, apex_b, apex_c),
        _line(canvas, apex_c, apex_a),
    ]
    if extension is not None:
        parts.append(_line(canvas, apex_c, extension))
        parts.append(_arc(canvas, apex_c, apex_a, extension, radius=20))
    if spec.get("right_at"):
        vertex_name = spec["right_at"]
        others = [points[name] for name in points if name != vertex_name]
        parts.append(_right_square(canvas, points[vertex_name], others[0], others[1]))
        if abs(spec["angles"][vertex_name] - 90) > 0.01:
            raise ValueError("Прямой угол отмечен не в той вершине.")
    for name in spec.get("ticks", []):
        start, end = points[name[0]], points[name[1]]
        parts.append(_tick(canvas, start, end))
    texts = []
    labeled = spec.get("angle_labels", {})
    marked = list(labeled) + [name for name in spec.get("angle_marks", []) if name not in labeled]
    for name in marked:
        neighbors = [points[other] for other in points if other != name]
        parts.append(_arc(canvas, points[name], neighbors[0], neighbors[1], radius=18))
    for name, label in labeled.items():
        expected = float(label[:-1])
        if abs(expected - spec["angles"][name]) > 0.01:
            raise ValueError(f"Подпись угла {name} не совпадает с условием.")
        neighbors = [points[other] for other in points if other != name]
        half = math.sin(math.radians(spec["angles"][name] / 2))
        distance = 36 if spec["angles"][name] >= 50 else min(88, 30 / half)
        place = _bisector(points[name], neighbors[0], neighbors[1], distance, canvas)
        parts.append(_text(place, label))
        texts.append(label)
    for name in ("A", "B", "C"):
        centroid = _centroid(apex_a, apex_b, apex_c)
        place = _away(canvas.pt(*points[name]), canvas.pt(*centroid), 20)
        parts.append(_text(place, name))
        texts.append(name)
    for side, label in spec.get("side_labels", {}).items():
        start, end = points[side[0]], points[side[1]]
        if abs(float(label) - spec["lengths"][side]) > 0.001:
            raise ValueError(f"Подпись стороны {side} не равна её длине.")
        midpoint = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
        centroid = _centroid(apex_a, apex_b, apex_c)
        place = _away(canvas.pt(*midpoint), canvas.pt(*centroid), 16)
        parts.append(_text(place, label))
        texts.append(label)
    if spec.get("lengths"):
        _assert_side_ratios(canvas, points, spec["lengths"])
    return "\n".join(parts) + "\n", texts


def _vertical(spec):
    angle = spec["angle"]
    half = 120
    radians = math.radians(angle)
    start = (-half, 0)
    end = (half, 0)
    other_start = (-half * math.cos(radians), -half * math.sin(radians))
    other_end = (half * math.cos(radians), half * math.sin(radians))
    origin = (0, 0)
    measured = _angle_degrees(origin, end, other_end)
    if abs(measured - angle) > 0.2:
        raise ValueError(f"Угол пересечения {measured:.2f}, ожидалось {angle}.")
    canvas = _Canvas([start, end, other_start, other_end, origin])
    label_point = (
        46 * math.cos(radians / 2),
        46 * math.sin(radians / 2),
    )
    origin_screen = canvas.pt(*origin)
    parts = [
        _line(canvas, start, end),
        _line(canvas, other_start, other_end),
        _arc(canvas, origin, end, other_end, radius=22),
        _text(canvas.pt(*label_point), f"{angle}°"),
        _text((origin_screen[0] - 4, origin_screen[1] + 20), "O"),
        _text(_away(canvas.pt(*end), canvas.pt(*origin), 16), "A"),
        _text(_away(canvas.pt(*start), canvas.pt(*origin), 16), "C"),
        _text(_away(canvas.pt(*other_end), canvas.pt(*origin), 16), "B"),
        _text(_away(canvas.pt(*other_start), canvas.pt(*origin), 16), "D"),
    ]
    return "\n".join(parts) + "\n", [f"{angle}°", "O", "A", "C", "B", "D"]


def _adjacent(spec):
    given = spec["angle"]
    other = 180 - given
    length = 130
    origin = (0, 0)
    left = (-length, 0)
    right = (length, 0)
    ray_angle = math.radians(180 - given)
    ray = (length * math.cos(ray_angle), length * math.sin(ray_angle))
    marked = _angle_degrees(origin, left, ray)
    unmarked = _angle_degrees(origin, ray, right)
    if abs(marked - given) > 0.2 or abs(unmarked - other) > 0.2:
        raise ValueError(f"Смежные углы на чертеже {marked:.2f} и {unmarked:.2f}.")
    canvas = _Canvas([left, right, ray, origin])
    label = (
        48 * math.cos(math.radians(180 - given / 2)),
        48 * math.sin(math.radians(180 - given / 2)),
    )
    origin_screen = canvas.pt(*origin)
    parts = [
        _line(canvas, left, right),
        _line(canvas, origin, ray),
        _arc(canvas, origin, left, ray, radius=24),
        _text(canvas.pt(*label), f"{given}°"),
        _text(_away(canvas.pt(*left), canvas.pt(*origin), 16), "A"),
        _text((origin_screen[0], origin_screen[1] + 22), "O"),
        _text(_away(canvas.pt(*right), canvas.pt(*origin), 16), "B"),
        _text(_away(canvas.pt(*ray), canvas.pt(*origin), 16), "C"),
    ]
    return "\n".join(parts) + "\n", [f"{given}°", "A", "O", "B", "C"]


def _segments(spec):
    lengths = spec["lengths"]
    scale = 230 / max(lengths)
    parts = []
    texts = []
    for index, length in enumerate(lengths):
        y = 48 + index * 58
        x1 = 46 + length * scale
        parts.append(f'  <line class="ink" x1="46" y1="{y}" x2="{x1:.1f}" y2="{y}" />')
        parts.append(_text((x1 + 18, y + 5), str(length), anchor="start"))
        texts.append(str(length))
    parts.append(_text((180, 222), "отрезки в одном масштабе", css="note"))
    texts.append("отрезки в одном масштабе")
    ratios = [(lengths[index] / lengths[0]) for index in range(len(lengths))]
    drawn = []
    for index, length in enumerate(lengths):
        drawn.append((46 + length * scale - 46) / (lengths[0] * scale))
    for expected, actual in zip(ratios, drawn):
        if abs(expected - actual) > 0.001:
            raise ValueError("Масштаб отрезков не совпадает с длинами.")
    return "\n".join(parts) + "\n", texts


class _Canvas:
    def __init__(self, points):
        screen = [(point[0], -point[1]) for point in points]
        xs = [point[0] for point in screen]
        ys = [point[1] for point in screen]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        span_x = max(max_x - min_x, 1)
        span_y = max(max_y - min_y, 1)
        pad = 54
        scale = min((360 - 2 * pad) / span_x, (240 - 2 * pad) / span_y)
        self.scale = scale
        width = span_x * scale
        height = span_y * scale
        self.off_x = (360 - width) / 2 - min_x * scale
        self.off_y = (240 - height) / 2 - min_y * scale

    def pt(self, x, y):
        return self.off_x + x * self.scale, self.off_y + (-y) * self.scale


def _triangle_points(angle_a, angle_b, base):
    radians_a = math.radians(angle_a)
    radians_b = math.radians(angle_b)
    denominator = math.cos(radians_a) + math.sin(radians_a) * math.cos(radians_b) / math.sin(radians_b)
    length = base / denominator
    return (0, 0), (base, 0), (length * math.cos(radians_a), length * math.sin(radians_a))


def _assert_angle(vertex, first, second, expected, name):
    measured = _angle_degrees(vertex, first, second)
    if abs(measured - expected) > 0.2:
        raise ValueError(f"Угол {name} равен {measured:.2f}, ожидалось {expected:.2f}.")


def _assert_side_ratios(canvas, points, lengths):
    drawn = {}
    for side, length in lengths.items():
        start = canvas.pt(*points[side[0]])
        end = canvas.pt(*points[side[1]])
        drawn[side] = (math.hypot(end[0] - start[0], end[1] - start[1]), length)
    reference_side, (reference_pixels, reference_length) = next(iter(drawn.items()))
    for side, (pixels, length) in drawn.items():
        expected = reference_pixels * length / reference_length
        if abs(pixels - expected) > 0.6:
            raise ValueError(f"Сторона {side} не в масштабе стороны {reference_side}.")


def _angle_degrees(vertex, first, second):
    first_angle = math.atan2(first[1] - vertex[1], first[0] - vertex[0])
    second_angle = math.atan2(second[1] - vertex[1], second[0] - vertex[0])
    delta = abs(second_angle - first_angle) % (2 * math.pi)
    if delta > math.pi:
        delta = 2 * math.pi - delta
    return math.degrees(delta)


def _beyond(start, origin, distance):
    dx = start[0] - origin[0]
    dy = start[1] - origin[1]
    length = math.hypot(dx, dy)
    return start[0] + dx / length * distance, start[1] + dy / length * distance


def _centroid(a, b, c):
    return ((a[0] + b[0] + c[0]) / 3, (a[1] + b[1] + c[1]) / 3)


def _bisector(vertex, first, second, distance, canvas):
    def unit(point):
        dx = point[0] - vertex[0]
        dy = point[1] - vertex[1]
        length = math.hypot(dx, dy)
        return dx / length, dy / length

    first_unit = unit(first)
    second_unit = unit(second)
    bx = first_unit[0] + second_unit[0]
    by = first_unit[1] + second_unit[1]
    length = math.hypot(bx, by)
    screen_vertex = canvas.pt(*vertex)
    screen_end = canvas.pt(vertex[0] + bx / length, vertex[1] + by / length)
    return _away(screen_vertex, screen_end, -distance)


def _away(origin, other, distance):
    dx = origin[0] - other[0]
    dy = origin[1] - other[1]
    length = math.hypot(dx, dy) or 1
    return origin[0] + dx / length * distance, origin[1] + dy / length * distance


def _line(canvas, start, end):
    x1, y1 = canvas.pt(*start)
    x2, y2 = canvas.pt(*end)
    return f'  <line class="ink" x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" />'


def _arc(canvas, vertex, first, second, radius):
    first_angle = math.atan2(first[1] - vertex[1], first[0] - vertex[0])
    second_angle = math.atan2(second[1] - vertex[1], second[0] - vertex[0])
    delta = (second_angle - first_angle) % (2 * math.pi)
    if delta > math.pi:
        first_angle, second_angle = second_angle, first_angle
        delta = (second_angle - first_angle) % (2 * math.pi)
    screen = canvas.pt(*vertex)
    start = (
        screen[0] + radius * math.cos(first_angle),
        screen[1] - radius * math.sin(first_angle),
    )
    end = (
        screen[0] + radius * math.cos(first_angle + delta),
        screen[1] - radius * math.sin(first_angle + delta),
    )
    return (
        f'  <path class="mark angle-arc" d="M {start[0]:.1f} {start[1]:.1f} '
        f'A {radius} {radius} 0 0 0 {end[0]:.1f} {end[1]:.1f}" />'
    )


def _right_square(canvas, vertex, first, second):
    screen = canvas.pt(*vertex)
    first_screen = canvas.pt(*first)
    second_screen = canvas.pt(*second)

    def unit(point):
        dx = point[0] - screen[0]
        dy = point[1] - screen[1]
        length = math.hypot(dx, dy)
        return dx / length * 14, dy / length * 14

    along_first = unit(first_screen)
    along_second = unit(second_screen)
    dot = (first_screen[0] - screen[0]) * (second_screen[0] - screen[0]) + (
        first_screen[1] - screen[1]
    ) * (second_screen[1] - screen[1])
    norm = math.hypot(first_screen[0] - screen[0], first_screen[1] - screen[1]) * math.hypot(
        second_screen[0] - screen[0], second_screen[1] - screen[1]
    )
    if abs(dot) > 0.001 * norm:
        raise ValueError("Отмеченный прямой угол на чертеже не прямой.")
    corners = [
        (screen[0] + along_first[0], screen[1] + along_first[1]),
        (
            screen[0] + along_first[0] + along_second[0],
            screen[1] + along_first[1] + along_second[1],
        ),
        (screen[0] + along_second[0], screen[1] + along_second[1]),
    ]
    points = " ".join(f"{x:.1f},{y:.1f}" for x, y in corners)
    return f'  <polyline class="mark right-angle" points="{points}" />'


def _tick(canvas, start, end):
    start_screen = canvas.pt(*start)
    end_screen = canvas.pt(*end)
    midpoint = (
        (start_screen[0] + end_screen[0]) / 2,
        (start_screen[1] + end_screen[1]) / 2,
    )
    dx = end_screen[0] - start_screen[0]
    dy = end_screen[1] - start_screen[1]
    length = math.hypot(dx, dy)
    px, py = -dy / length * 7, dx / length * 7
    return (
        f'  <line class="mark" x1="{midpoint[0] - px:.1f}" y1="{midpoint[1] - py:.1f}" '
        f'x2="{midpoint[0] + px:.1f}" y2="{midpoint[1] + py:.1f}" />'
    )


def _text(point, value, anchor="middle", css=""):
    css_class = f' class="{css}"' if css else ""
    return (
        f'  <text x="{point[0]:.1f}" y="{point[1]:.1f}" text-anchor="{anchor}"{css_class}>'
        f"{escape(str(value))}</text>"
    )


def text_nodes(svg):
    return re.findall(r"<text\b[^>]*>(.*?)</text>", svg)


def _right_triangle(opposite, adjacent):
    hypotenuse = math.hypot(opposite, adjacent)
    return {
        "angles": {
            "A": math.degrees(math.atan2(opposite, adjacent)),
            "B": math.degrees(math.atan2(adjacent, opposite)),
            "C": 90.0,
        },
        "lengths": {"AC": adjacent, "BC": opposite, "AB": hypotenuse},
    }


def _spec(kind, title, required, forbidden, **extra):
    spec = {
        "kind": kind,
        "title": title,
        "required": required,
        "forbidden": forbidden,
    }
    spec.update(extra)
    return spec


_TRI_345 = _right_triangle(3, 4)
_TRI_6810 = _right_triangle(8, 6)
_TRI_6_8_10_LEG = _right_triangle(8, 6)
_TRI_512_HYP = _right_triangle(12, 5)
_TRI_30 = {
    "angles": {"A": 30.0, "B": 60.0, "C": 90.0},
    "lengths": {"BC": 5.0, "AC": 5.0 * math.sqrt(3), "AB": 10.0},
}
_TRI_45 = {
    "angles": {"A": 45.0, "B": 45.0, "C": 90.0},
    "lengths": {"AC": 6.0, "BC": 6.0, "AB": 6.0 * math.sqrt(2)},
}
_TRI_SIN = _right_triangle(3, 4)
_TRI_COS = _right_triangle(6, 8)
_TRI_SPECIAL_30 = {
    "angles": {"A": 30.0, "B": 60.0, "C": 90.0},
    "lengths": {"BC": 1.0, "AC": math.sqrt(3), "AB": 2.0},
}
_TRI_SPECIAL_45 = {
    "angles": {"A": 45.0, "B": 45.0, "C": 90.0},
    "lengths": {"AC": 1.0, "BC": 1.0, "AB": math.sqrt(2)},
}


FIGURES = {
    "geometry/angles-01.svg": _spec(
        "triangle",
        "Треугольник с углами 50 и 60 градусов",
        ["A", "B", "C", "50°", "60°"],
        ["70°", "110°", "90°", "80°"],
        angles={"A": 50, "B": 60, "C": 70},
        angle_labels={"A": "50°", "B": "60°"},
    ),
    "geometry/angles-02.svg": _spec(
        "triangle",
        "Равнобедренный треугольник с углом 40 градусов между равными сторонами",
        ["A", "B", "C", "40°"],
        ["70°", "140°", "100°"],
        once=["40°"],
        angles={"A": 70, "B": 70, "C": 40},
        angle_labels={"C": "40°"},
        ticks=["AC", "BC"],
    ),
    "geometry/angles-03.svg": _spec(
        "vertical",
        "Две пересекающиеся прямые, один угол равен 35 градусов",
        ["35°", "O", "A", "B", "C", "D"],
        ["145°", "55°", "70°"],
        once=["35°"],
        angle=35,
    ),
    "geometry/angles-04.svg": _spec(
        "adjacent",
        "Смежные углы на прямой, один угол равен 120 градусов",
        ["120°", "A", "O", "B", "C"],
        ["60°", "90°", "30°"],
        once=["120°"],
        angle=120,
    ),
    "geometry/angles-05.svg": _spec(
        "triangle",
        "Треугольник с углами 50 и 60 градусов и внешним углом при третьей вершине",
        ["A", "B", "C", "50°", "60°"],
        ["70°", "110°", "130°", "100°"],
        angles={"A": 50, "B": 60, "C": 70},
        angle_labels={"A": "50°", "B": "60°"},
        exterior=True,
    ),
    "geometry/angles-06.svg": _spec(
        "triangle",
        "Равносторонний треугольник",
        ["A", "B", "C"],
        ["60°", "90°", "45°", "180°"],
        angles={"A": 60, "B": 60, "C": 60},
        ticks=["AB", "BC", "CA"],
    ),
    "geometry/pythagoras-01.svg": _spec(
        "triangle",
        "Прямоугольный треугольник с катетами 3 и 4",
        ["A", "B", "C", "3", "4"],
        ["5", "7", "6", "25"],
        right_at="C",
        side_labels={"BC": "3", "AC": "4"},
        **_TRI_345,
    ),
    "geometry/pythagoras-02.svg": _spec(
        "triangle",
        "Прямоугольный треугольник с катетами 6 и 8",
        ["A", "B", "C", "6", "8"],
        ["10", "14", "12", "100"],
        right_at="C",
        side_labels={"AC": "6", "BC": "8"},
        **_TRI_6810,
    ),
    "geometry/pythagoras-03.svg": _spec(
        "triangle",
        "Прямоугольный треугольник с гипотенузой 13 и катетом 5",
        ["A", "B", "C", "13", "5"],
        ["12", "8", "18", "9"],
        right_at="C",
        side_labels={"AB": "13", "BC": "5"},
        **_right_triangle(5, 12),
    ),
    "geometry/pythagoras-04.svg": _spec(
        "triangle",
        "Прямоугольный треугольник с гипотенузой 10 и катетом 6",
        ["A", "B", "C", "10", "6"],
        ["8", "4", "16", "2"],
        right_at="C",
        side_labels={"AB": "10", "AC": "6"},
        **_TRI_6_8_10_LEG,
    ),
    "geometry/pythagoras-05.svg": _spec(
        "segments",
        "Отрезки длиной 6, 8 и 10",
        ["6", "8", "10", "отрезки в одном масштабе"],
        ["100", "90"],
        lengths=[6, 8, 10],
    ),
    "geometry/pythagoras-06.svg": _spec(
        "triangle",
        "Прямоугольный треугольник с катетами 5 и 12",
        ["A", "B", "C", "5", "12"],
        ["13", "17", "7", "11"],
        right_at="C",
        side_labels={"AC": "5", "BC": "12"},
        **_TRI_512_HYP,
    ),
    "geometry/trig-01.svg": _spec(
        "triangle",
        "Прямоугольный треугольник с углом 30 градусов и гипотенузой 10",
        ["A", "B", "C", "30°", "10"],
        ["5", "8", "6", "60°"],
        right_at="C",
        angle_labels={"A": "30°"},
        side_labels={"AB": "10"},
        **_TRI_30,
    ),
    "geometry/trig-02.svg": _spec(
        "triangle",
        "Прямоугольный треугольник с углом 45 градусов и катетом 6",
        ["A", "B", "C", "45°", "6"],
        ["3", "12", "9"],
        once=["6", "45°"],
        right_at="C",
        angle_labels={"A": "45°"},
        side_labels={"AC": "6"},
        **_TRI_45,
    ),
    "geometry/trig-03.svg": _spec(
        "triangle",
        "Прямоугольный треугольник со сторонами 3, 4 и 5",
        ["A", "B", "C", "3", "4", "5"],
        ["3/5", "4/5", "3/4", "5/3"],
        right_at="C",
        angle_marks=["A"],
        side_labels={"BC": "3", "AC": "4", "AB": "5"},
        **_TRI_SIN,
    ),
    "geometry/trig-04.svg": _spec(
        "triangle",
        "Прямоугольный треугольник с прилежащим катетом 8 и гипотенузой 10",
        ["A", "B", "C", "8", "10"],
        ["6", "4/5", "3/5", "4/3", "5/4"],
        right_at="C",
        angle_marks=["A"],
        side_labels={"AC": "8", "AB": "10"},
        **_TRI_COS,
    ),
    "geometry/trig-05.svg": _spec(
        "triangle",
        "Прямоугольный треугольник с углами 30 и 60 градусов",
        ["A", "B", "C", "30°", "60°"],
        ["1/2", "√3/2", "90°"],
        right_at="C",
        angle_labels={"A": "30°", "B": "60°"},
        **_TRI_SPECIAL_30,
    ),
    "geometry/trig-06.svg": _spec(
        "triangle",
        "Прямоугольный равнобедренный треугольник",
        ["A", "B", "C", "45°"],
        ["1", "1/2", "√3/2", "0"],
        once=["45°"],
        right_at="C",
        angle_labels={"A": "45°"},
        **_TRI_SPECIAL_45,
    ),
}
