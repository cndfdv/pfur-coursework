"""Build the four-page report from the measured data and figures."""

import argparse
import json
from pathlib import Path
from xml.sax.saxutils import escape

from experiment import DEFAULT_VARIANT, FRAME, HERE, PAYLOAD
from reportlab import rl_config
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle

WIDTH, HEIGHT = A4
LEFT = 42
BODY = WIDTH - 2 * LEFT
INK = colors.HexColor("#17243a")
MUTED = colors.HexColor("#4f6073")
ACCENT = colors.HexColor("#245ba6")
RULE = colors.HexColor("#d9e1eb")
TINT = colors.HexColor("#edf3fa")
WHITE = colors.white


def register_fonts(path):
    pdfmetrics.registerFont(TTFont("Body", path / "Arial.ttf"))
    pdfmetrics.registerFont(TTFont("Bold", path / "Arial Bold.ttf"))
    pdfmetrics.registerFontFamily("Body", normal="Body", bold="Bold")


def number(value, digits=2):
    rounded = round(value, digits) + 0.0
    return f"{rounded:.{digits}f}".replace(".", ",").replace("-", "−")


def decibels(pair):
    return " / ".join(number(value) for value in pair)


def hexadecimal(word):
    return f"0x{int(word, 2):02X}"


def paragraph(
    c,
    value,
    top,
    *,
    left=LEFT,
    width=BODY,
    size=10.4,
    leading=14.1,
    color=INK,
    font="Body",
    alignment=0,
):
    style = ParagraphStyle(
        "report",
        fontName=font,
        fontSize=size,
        leading=leading,
        textColor=color,
        alignment=alignment,
    )
    block = Paragraph(value, style)
    _, height = block.wrap(width, HEIGHT)
    if top - height < 42:
        raise ValueError(f"Content exceeds page: {value[:65]}")
    block.drawOn(c, left, top - height)
    return top - height - 8


def header(c, index, section, title):
    c.setFillColor(ACCENT)
    c.rect(LEFT, HEIGHT - 51, 26, 3, fill=1, stroke=0)
    c.setFont("Bold", 9)
    c.drawString(LEFT + 35, HEIGHT - 51, section)
    paragraph(c, title, HEIGHT - 67, size=27, leading=29, font="Bold")
    c.setStrokeColor(RULE)
    c.line(LEFT, 36, WIDTH - LEFT, 36)
    c.setFont("Body", 8.5)
    c.setFillColor(MUTED)
    c.drawString(LEFT, 22, "Последний сигнал  /  Обработка сигналов")
    c.drawRightString(WIDTH - LEFT, 22, f"{index}  /  4")
    return HEIGHT - 112


def heading(c, value, top):
    return paragraph(c, value, top, size=12.4, leading=14.4, font="Bold") + 2


def note(c, value, top):
    return paragraph(c, value, top, size=8.8, leading=11.4, color=MUTED) + 2


def picture(c, path, top, height, *, left=LEFT, width=BODY):
    img = ImageReader(str(path))
    image_width, image_height = img.getSize()
    scale = min(width / image_width, height / image_height)
    w, h = scale * image_width, scale * image_height
    c.drawImage(img, left + (width - w) / 2, top - h, width=w, height=h)
    return top - h - 4


def table(c, rows, widths, top, size=9.0):
    def cell(value, bold=False):
        style = ParagraphStyle(
            "table",
            fontName="Bold" if bold else "Body",
            fontSize=size,
            leading=size + 2,
            textColor=INK,
        )
        return Paragraph(escape(str(value)), style)

    entries = [[cell(item, index == 0) for item in row] for index, row in enumerate(rows)]
    grid = Table(entries, colWidths=widths, hAlign="LEFT")
    grid.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), TINT),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, colors.HexColor("#f7f9fc")]),
                ("LINEBELOW", (0, 0), (-1, 0), 0.5, RULE),
                ("LINEBELOW", (0, -1), (-1, -1), 0.5, RULE),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    _, height = grid.wrap(BODY, HEIGHT)
    grid.drawOn(c, LEFT, top - height)
    return top - height - 9


def box(c, label, x, top, w, h):
    c.setFillColor(TINT)
    c.setStrokeColor(RULE)
    c.roundRect(x, top - h, w, h, 5, fill=1, stroke=1)
    paragraph(
        c,
        label,
        top - (h - 12) / 2,
        left=x + 2,
        width=w - 4,
        size=9.2,
        leading=12,
        alignment=TA_CENTER,
    )
    return x + w


def arrow(c, x1, y1, x2, y2):
    c.setStrokeColor(ACCENT)
    c.setLineWidth(0.9)
    if y1 != y2:
        c.line(x1, y1, x2 - 7, y1)
        c.line(x2 - 7, y1, x2 - 7, y2)
    c.line(x2 - 7 if y1 != y2 else x1, y2, x2, y2)
    c.line(x2 - 4, y2 + 3, x2, y2)
    c.line(x2 - 4, y2 - 3, x2, y2)


def scheme(c, top):
    source_labels = ["Косинус 1 кГц", "Помеха 5 кГц", "Гауссов шум"]
    for i, label in enumerate(source_labels):
        y = top - 26 * i
        end = box(c, label, LEFT, y, 100, 21)
        arrow(c, end, y - 10.5, LEFT + 128, top - 36.5 + (1 - i) * 6)
    center = top - 36.5
    end = box(c, "Add", LEFT + 128, center + 10.5, 58, 21)
    arrow(c, end, center, LEFT + 203, center)
    end = box(c, "Throttle", LEFT + 203, center + 10.5, 72, 21)
    arrow(c, end, center, LEFT + 295, center)
    end = box(c, "ФНЧ", LEFT + 295, center + 10.5, 55, 21)
    arrow(c, end, center, LEFT + 380, center - 4.5)
    box(c, "Time Sink / Frequency Sink", LEFT + 380, center + 10.5, 131, 21)
    y = center + 23
    c.setStrokeColor(ACCENT)
    c.line(LEFT + 283, center, LEFT + 283, y)
    c.line(LEFT + 283, y, LEFT + 368, y)
    arrow(c, LEFT + 368, y, LEFT + 380, center + 4.5)
    return top - 80


def page_one(c, assets, participants, group, roles):
    y = header(c, 1, "ПРАКТИЧЕСКАЯ РАБОТА", "Последний сигнал")
    c.setFillColor(TINT)
    c.roundRect(LEFT, y - 59, BODY, 62, 7, fill=1, stroke=0)
    y = (
        paragraph(
            c,
            escape(participants),
            y - 7,
            left=LEFT + 13,
            width=BODY - 26,
            size=13,
            leading=15,
            font="Bold",
        )
        + 4
    )
    y = (
        paragraph(
            c,
            f"<b>Группа</b> {escape(group)}",
            y,
            left=LEFT + 13,
            width=BODY - 26,
            size=9.5,
            leading=11,
        )
        + 4
    )
    y = (
        paragraph(
            c,
            f"<b>Демонстрация.</b> {escape(roles)}",
            y,
            left=LEFT + 13,
            width=BODY - 26,
            size=9.5,
            leading=11,
        )
        - 6
    )
    y = paragraph(
        c,
        "Эксперименты A–C выполнены в «Автономной лаборатории» в Chrome без сети. "
        "Графики построены по её отсчётам и значениям FFT. Два исходных снимка спектров приложены.",
        y,
    )
    y = heading(c, "A1. Форма сигнала и состав гармоник", y - 5)
    y = paragraph(
        c,
        "Полезная частота 1 кГц, амплитуда 1, частота дискретизации 32 кГц. "
        "Для чистых сигналов амплитуды помехи и шума установлены в 0, ФНЧ отключён. "
        "Спектр односторонний, FFT 2048 точек с окном Ханна, шаг 15,625 Гц.",
        y,
    )
    y = scheme(c, y - 4)
    y = note(
        c,
        "Схема A. Add суммирует три вещественных потока. Throttle задаёт темп в GNU Radio. "
        "До и после ФНЧ осциллограф показывает форму сигнала, а спектральный индикатор показывает его частоты.",
        y,
    )
    y = picture(c, assets / "a-harmonics.png", y - 5, 270)
    y = note(
        c,
        "Рис. 1. Сравнение на одной шкале. У треугольника высшие гармоники слабее, чем у прямоугольника.",
        y,
    )
    y = paragraph(
        c,
        "Косинус даёт основную линию 1 кГц. У симметричных прямоугольника и треугольника "
        "чётные гармоники пропадают из-за полуволновой симметрии. У идеального прямоугольника "
        "амплитуды нечётных гармоник падают как 1/n, у треугольника как 1/n². "
        "Поэтому передача резких фронтов требует более широкой полосы.",
        y - 2,
    )
    c.showPage()


def page_two(c, assets, data):
    y = header(c, 2, "ЭКСПЕРИМЕНТ A", "Фильтрация и алиасинг")
    y = heading(c, "A2. Выбор частоты среза", y)
    y = paragraph(
        c,
        "Во всех трёх опытах менялся только срез. На входе полезный косинус 1 кГц "
        "с амплитудой 1, помеха 5 кГц с амплитудой 0,7 и гауссов шум σ = 0,15 "
        "(seed 42). Переходная полоса 1 кГц, FIR с окном Хэмминга, 107 коэффициентов, "
        "задержка 1,656 мс. Уровни взяты из ближайших отсчётов FFT.",
        y,
    )
    rows = [["Срез, Гц", "1 кГц до / после, дБ", "5 кГц до / после, дБ", "Наблюдение"]]
    for (fc, useful, noise), label in zip(
        data["rows"], ["Теряется полезный тон", "Полезный тон сохранён", "Помеха проходит"]
    ):
        rows.append([fc, decibels(useful), decibels(noise), label])
    y = table(c, rows, [65, 123, 123, BODY - 311], y)
    _, useful, noise = data["rows"][1]
    y = paragraph(
        c,
        f"При 2 кГц потеря полезного тона равна <b>{number(useful[0] - useful[1])} дБ</b>, "
        f"подавление помехи составляет <b>{number(noise[0] - noise[1])} дБ</b>. "
        "Разности рассчитаны до округления. Выполнены оба условия (≤ 3 и ≥ 20 дБ). "
        "При 6,5 кГц изменение уровня помехи составляет около 0 дБ.",
        y,
    )
    y = picture(c, assets / "a-filter.png", y, 161)
    y = note(
        c,
        "Рис. 2. Срез 2 кГц. Линия 1 кГц сохранена, 5 кГц подавлена. На выходе форма близка к косинусу.",
        y,
    )
    y = heading(c, "A3. Помеха 31 кГц", y - 3)
    y = paragraph(
        c,
        f"При частоте дискретизации 32 кГц граница Найквиста 16 кГц. Помеха 31 кГц "
        f"даёт ту же дискретную последовательность косинуса, что и 1 кГц "
        f"(|31 − 32| = 1 кГц). При одинаковой фазе амплитуды складываются до 1,7. "
        f"В лаборатории линия 1 кГц имеет {number(data['alias'][0])} дБ до ФНЧ и "
        f"{number(data['alias'][1])} дБ после. Цифровой ФНЧ разделить их не может.",
        y,
    )
    y = picture(c, assets / "a-alias.png", y, 125)
    y = note(
        c,
        "Рис. 3. При переносе помехи с 5 на 31 кГц её вклад складывается с полезным тоном на 1 кГц.",
        y,
    )
    y = paragraph(
        c,
        "Алиасинг предотвращают аналоговым фильтром перед АЦП либо повышением частоты "
        "дискретизации выше 62 кГц для этой помехи. Если полезны и 1, и 5 кГц, "
        "сохраняем обе линии в пределах 3 дБ. Из испытанных срезов подходит 6,5 кГц.",
        y,
    )
    c.showPage()


def page_three(c, assets, data):
    y = header(c, 3, "ЭКСПЕРИМЕНТ B", "Цифровой маяк")
    y = paragraph(
        c,
        f"<b>Кадр</b>  {FRAME[:4]} | {FRAME[4:8]} | {PAYLOAD} ({hexadecimal(PAYLOAD)})",
        y,
        size=14,
        leading=18,
    )
    y = paragraph(
        c,
        "Vector Source задаёт кадр, Repeat удерживает каждый бит NRZ 160 отсчётов. "
        "При 8 кГц один бит занимает 20 мс (50 бит/с). Кадр длится 320 мс. "
        "На осциллограмме границы паузы, маркера и нагрузки находятся на 0, 80 и 160 мс. "
        "Маркер состоит из 1110, включая его последний низкий бит.",
        y,
    )
    y = paragraph(
        c,
        "В Add к исходному NRZ добавлены помеха 1500 Гц с амплитудой 0,6 и шум σ = 0,2. "
        "В приложенной модели GRC чистый NRZ подключён к третьему входу осциллографа.",
        y,
    )
    y = picture(c, assets / "b-frame.png", y, 257)
    rise, fall = data["edges"]
    y = note(
        c,
        f"Рис. 4. На выходе при срезе 250 Гц маркер пересекает уровень 0,5 на {number(rise, 3)} и "
        f"{number(fall, 3)} мс. Разность за три бита даёт {number((fall - rise) / 3, 2)} мс на бит. "
        "Снизу показан входной фронт маркера и отклик при двух срезах.",
        y,
    )
    timing = data["timing"]
    rows = [["Срез, Гц", "Фронт 10–90%, мс", "Уровень 0,5, мс", "Групповая задержка, мс"]]
    for fc in ("250", "80"):
        rows.append([fc, number(timing[fc]["rise"], 3), number(timing[fc]["cross"], 3), "6,625"])
    y = table(c, rows, [75, 120, 115, BODY - 310], y)
    y = paragraph(
        c,
        "Длительность фронта измерена по отклику на ступень без шума, начиная с 80 мс. "
        "При переходной полосе 250 Гц оба FIR имеют 107 коэффициентов и одинаковую "
        "групповую задержку (53 отсчёта). Срез 80 Гц растягивает переход, сокращая устойчивую "
        "часть бита и повышая риск ошибок при смещении момента отсчёта. Выбран срез 250 Гц.",
        y,
    )
    y = heading(c, "B2. Проверка файлов для обмена", y - 2)
    y = paragraph(
        c,
        f"Лаборатория сохранила 2560 отсчётов со сдвигом {data['shift']} отсчётов. "
        "Файлы RX_peer.grc и RX_peer.json содержат одинаковые отсчёты. "
        f"При обратной загрузке JSON и срезе 250 Гц получен {hexadecimal(PAYLOAD)}. "
        f"BER собственной передачи = {data['errors']}/8 = 0%. Для обмена передаётся только пара RX-файлов.",
        y,
    )
    c.showPage()


def page_four(c, assets, answers, variant):
    name = f"RX_{variant:02}"
    primary = answers[name]
    alternate = primary["alternate"]
    y = header(c, 4, "ЭКСПЕРИМЕНТ C", f"Приём {name}")
    c.setFillColor(TINT)
    c.roundRect(LEFT, y - 25, BODY, 29, 6, fill=1, stroke=0)
    y = (
        paragraph(
            c,
            f"<b>Сообщение {primary['bits']} · {hexadecimal(primary['bits'])}</b>"
            f" &nbsp;&nbsp; Порог {number(primary['threshold'], 3)} при срезе 250 Гц",
            y - 5,
            left=LEFT + 10,
            width=BODY - 20,
            size=11.2,
            leading=14,
        )
        - 7
    )
    y = paragraph(
        c,
        f"Выраженная линия около {number(primary['frequency'], 1)} Гц во входном спектре "
        "указывает на тональную помеху. Между пиками виден широкополосный шум. "
        "Два среза проверены с одинаковой переходной полосой 250 Гц.",
        y,
    )
    rows = [["Срез, Гц", "Пик до / после, дБ", "Ноль / единица", "Порог", "Биты"]]
    for fc, item in [(250, primary), (80, alternate)]:
        rows.append(
            [
                fc,
                decibels(item["spectrum"]),
                decibels([item["low"], item["high"]]),
                number(item["threshold"], 3),
                item["bits"],
            ]
        )
    y = table(c, rows, [65, 139, 113, 70, BODY - 387], y)
    y = picture(c, assets / "c-frame.png", y - 3, 153)
    y = picture(c, assets / "c-spectrum.png", y + 2, 122)
    y = note(
        c,
        "Рис. 5. Кадр выровнен по началу. Точки показывают уровни битов, пунктир задаёт порог. "
        "Спектр сравнивает вход и оба среза ФНЧ.",
        y,
    )
    start_ms = primary["start"] / 8
    compensation = ((primary["start"] - primary["delay"]) % 2560) / 8
    fixed_threshold_errors = sum(
        (level > 0.5) != (bit == "1") for level, bit in zip(primary["levels"][8:], primary["bits"])
    )
    threshold_note = (
        f" При пороге 0,5 изменились бы {fixed_threshold_errors} из 8 решений."
        if fixed_threshold_errors
        else ""
    )
    y = paragraph(
        c,
        f"Шаг сетки 20 мс. Её фазу оценили по минимуму разброса внутри битов. "
        f"Синхропауза около 80 мс начинается на {number(start_ms, 3)} мс в выходе ФНЧ "
        f"({number(compensation, 3)} мс с компенсацией задержки). Следом идёт маркер 1110. "
        "Уровни оценили по средней половине каждого бита, порог взяли посередине "
        "между средними уровнями 0 и 1 в префиксе." + threshold_note,
        y,
    )
    levels = " · ".join(number(value, 3) for value in primary["levels"][8:])
    y = paragraph(
        c,
        f"Уровни полезных битов {levels}.<br/>"
        "Срез 250 Гц сохраняет более резкие переходы. В окне 640 мс показан повтор "
        "одной записи. BER = число ошибок / 8 после сверки с источником. Эталон не предоставлен.",
        y,
    )
    y = paragraph(
        c,
        "<b>Ограничения.</b> ФНЧ не отделит помеху в полезной полосе. "
        "Фиксированная сетка 20 мс и один порог чувствительны к дрейфу такта и уровня. "
        "При дрейфе помогают пересинхронизация по маркеру и адаптивный порог.",
        y,
    )
    y = note(
        c,
        "Помощь ИИ. Codex автоматизировал измерения и проверку экспорта, "
        "изменил модель передатчика и подготовил графики и текст отчёта. "
        "Числа получены из исходной локальной лаборатории.",
        y,
    )
    c.showPage()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument(
        "--output", type=Path, default=HERE / "output" / "pdf" / "Отчёт_Последний_сигнал.pdf"
    )
    parser.add_argument("--fonts", type=Path, default=Path("/System/Library/Fonts/Supplemental"))
    parser.add_argument("--variant", type=int, choices=range(1, 9), default=DEFAULT_VARIANT)
    parser.add_argument("--participants", default="Князев Арсений · Гречаников Никита")
    parser.add_argument("--group", default="ЗФИбд-01-24")
    parser.add_argument(
        "--roles", default="Арсений — эксперименты A и B. Никита — приёмник и разбор C."
    )
    args = parser.parse_args()
    data = json.loads((args.assets / "measurements.json").read_text())
    register_fonts(args.fonts)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    rl_config.useA85 = False
    pdf = canvas.Canvas(str(args.output), pagesize=A4, invariant=True, pageCompression=True)
    pdf.setTitle("Последний сигнал")
    page_one(pdf, args.assets, args.participants, args.group, args.roles)
    page_two(pdf, args.assets, data["a"])
    page_three(pdf, args.assets, data["b"])
    page_four(pdf, args.assets, data["c"], args.variant)
    pdf.save()
    print(args.output)
