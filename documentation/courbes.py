"""On reprend les CSV du backtest pour tracer les figures du rapport."""

import csv
from math import log
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

DOC = Path(__file__).resolve().parent
WIDTH = 468
INK, GREY = "#002D62", "#525F70"
STYLES = [(INK, [], 1.35), ("#A55728", [4, 2], 1.1), ("#398078", [1.4, 1.5], 1.1)]


def series(name):
    file = DOC.parent / "exports" / name / "track_record.csv"
    with file.open(encoding="utf-8", newline="") as stream:
        return {r["date"]: float(r["base_100"]) for r in csv.DictReader(stream)}


def figure(pdf, lines, ticks, dates, height, logarithmic=False):
    pdf.setPageSize((WIDTH, height))
    data = [(label, series(key)) for key, label in lines]
    days = list(data[0][1])
    # Sur sept ans, on passe en échelle logarithmique pour voir aussi les premières années.
    scale = log if logarithmic else float

    def x(i):
        return 39 + i / (len(days) - 1) * (WIDTH - 55)

    def y(v):
        span = scale(ticks[-1]) - scale(ticks[0])
        return 20 + (scale(v) - scale(ticks[0])) / span * (height - 44)

    pdf.setFont("Vera", 8.3)
    pdf.setFillColor(HexColor(GREY))
    for tick in ticks:
        pdf.setStrokeColor(HexColor("#AFBCCB" if tick == 100 else "#D4DBE4"))
        pdf.setLineWidth(.6 if tick == 100 else .35)
        pdf.line(x(0), y(tick), x(len(days)-1), y(tick))
        pdf.drawRightString(33, y(tick)-3, f"{tick:,}".replace(",", " "))
    for date, label in dates.items():
        pdf.drawCentredString(x(days.index(date)), 5, label)
    for k in reversed(range(len(data))):
        label, values = data[k]
        color, dash, width = STYLES[k]
        assert list(values) == days and min(values.values()) >= ticks[0] and max(values.values()) <= ticks[-1]
        pdf.setStrokeColor(HexColor(color))
        pdf.setLineWidth(width)
        pdf.setLineJoin(1)
        pdf.setDash(dash)
        path = pdf.beginPath()
        for i, value in enumerate(values.values()):
            if i == 0:
                path.moveTo(x(i), y(value))
            else:
                path.lineTo(x(i), y(value))
        pdf.drawPath(path)
        key_x = 39 + k * (WIDTH - 28) / len(data)
        pdf.line(key_x, height - 8, key_x + 19, height - 8)
        pdf.setFillColor(HexColor(INK))
        pdf.drawString(key_x + 24, height - 11, label)
        pdf.setDash()
    pdf.showPage()


def allocations(pdf):
    """On regroupe les six autres actifs pour comparer la place du BTC et de l'ETH."""
    pdf.setPageSize((WIDTH, 105))
    colors = [INK, "#276961", "#DCE7F1"]
    pdf.setFont("Vera", 8.6)
    for x, color, label in zip([115, 209, 306], colors, ["BTC", "ETH", "Six autres actifs"]):
        pdf.setFillColor(HexColor(color))
        pdf.rect(x, 90, 8, 8, fill=1, stroke=0)
        pdf.setFillColor(HexColor(INK))
        pdf.drawString(x + 13, 91, label)
    rows = [("marche_libre", "Sans plafond"), ("marche", "Plafond de 30 %"),
            ("marche_egal", "Poids égaux")]
    for j, (key, label) in enumerate(rows):
        path = DOC.parent / "exports" / key / "target_weights.csv"
        with path.open(encoding="utf-8", newline="") as stream:
            first = next(csv.DictReader(stream))
        btc, eth = float(first["BTC"]), float(first["ETH"])
        x, y = 93, 62 - 27 * j
        pdf.setFillColor(HexColor(INK))
        pdf.drawString(2, y + 7, label)
        for part, color in zip([btc, eth, 1 - btc - eth], colors):
            size = part * (WIDTH - 93)
            pdf.setFillColor(HexColor(color))
            pdf.rect(x, y, size, 20, fill=1, stroke=0)
            pdf.setFillColor(HexColor(INK if color == colors[-1] else "#FFFFFF"))
            pdf.drawCentredString(x + size / 2, y + 7, f"{100 * part:.1f} %".replace(".", ","))
            x += size
    pdf.showPage()


if __name__ == "__main__":
    pdfmetrics.registerFont(TTFont("Vera", "Vera.ttf"))
    pdf = Canvas(str(DOC / "images" / "courbes.pdf"), pageCompression=1,
                 invariant=1, initialFontName="Vera")
    pdf.setTitle("Projet Python POO | Trajectoires en base 100")
    pdf.setCreator("documentation/courbes.py")
    pdf.setSubject("Performance et répartition des portefeuilles")
    pdf.setAuthor("Daphné Lotterie, Tom Bussard et Clement Calviac")
    figure(pdf, [("vol_filtre", "Faible volatilité filtrée"), ("vol_long", "Faible volatilité"), ("btc", "Bitcoin")],
           [50, 100, 250, 500, 1000, 2500, 5000, 10000],
           {f"{i}-01-01": str(i) for i in range(2020, 2027)}, 179, logarithmic=True)
    figure(pdf, [("marche", "Indice de marché"), ("faible_vol", "Faible volatilité"), ("momentum", "Momentum")],
           [40, 60, 80, 100, 120],
           {f"2026-{i:02}-01": name for i, name in zip([1, 3, 5, 7, 9, 11],
             ["janv.", "mars", "mai", "juil.", "sept.", "nov."])}, 130)
    figure(pdf, [("mom_long", "Momentum, poids égaux"), ("vol_egal", "Faible vol., poids égaux"),
                 ("vol_long", "Faible vol., poids inverses")],
           [50, 100, 250, 500, 1000, 2500, 5000, 10000],
           {f"{i}-01-01": str(i) for i in range(2020, 2027)}, 159, logarithmic=True)
    allocations(pdf)
    figure(pdf, [("vol_mvrv", "Tendance du MVRV"), ("vol_filtre", "Tendance du BTC"), ("vol_long", "Toujours investi")],
           [50, 100, 250, 500, 1000, 2500, 5000, 10000],
           {f"{i}-01-01": str(i) for i in range(2020, 2027)}, 159, logarithmic=True)
    pdf.save()
