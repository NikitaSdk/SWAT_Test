import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import ListedColormap
from matplotlib.patches import FancyBboxPatch, PathPatch
from matplotlib.path import Path as Contour

from config import (BLUE, DATA, DROUGHT_LIMIT, GREEN, GREY, HALF, INK, NEW_YEAR, NORMAL_YEAR, ORANGE, PAPER,
                    PART_YEAR, RAIONS, RED, RESULTS, STRONG_LIMIT, STRONG_YEAR, WET_LIMIT, YEARS)

plt.rcParams["font.family"] = ["Arial", "DejaVu Sans"]

YEARS_WITH_NOTE = [1996, NEW_YEAR]
YEAR_COLORS = {STRONG_YEAR: RED, PART_YEAR: ORANGE, NORMAL_YEAR: GREEN}
RAION_LABELS = {
    "Миколаївський": (31.603, 46.989),
    "Вознесенський": (31.285, 47.583),
    "Баштанський": (32.624, 47.546),
    "Первомайський": (30.697, 48.003),
}
RAION_SHADES = ["#f3dbb2", "#ecbb6a", "#d98436", RED]
WATER = "#4d93ad"
LAT_SCALE = 1 / np.cos(np.radians(47.4))


def canvas(width, height):
    figure = plt.figure(figsize=(width / 100, height / 100), facecolor=PAPER)
    ax = figure.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, width), ylim=(height, 0))
    ax.axis("off")
    return figure, ax


def write(ax, x, y, text, size, color=INK, weight="normal", ha="left", va="center", **more):
    ax.text(x, y, text, fontsize=size * 0.72, color=color, fontweight=weight, ha=ha, va=va, **more)


def tile(ax, x, y, width, height, color, radius=14):
    shape = f"round,pad=0,rounding_size={radius}"
    ax.add_patch(FancyBboxPatch((x, y), width, height, boxstyle=shape, facecolor=color, edgecolor="none"))


def legend(ax, x, y, step, size, text_size, items):
    for number, (color, text) in enumerate(items):
        tile(ax, x, y + number * step, size, size, color, radius=7)
        write(ax, x + size + 16, y + size / 2 + number * step, text, text_size)


def save(figure, name):
    figure.savefig(RESULTS / name, dpi=200, facecolor=PAPER)
    plt.close(figure)
    print(f"   results/{name}")


def year_label(year):
    return f"{year}*" if year in YEARS_WITH_NOTE else str(year)


def rain_to_show(row):
    missed_by_map = row["Висновок"] == STRONG_YEAR and row["Сильна посуха, % площі"] < HALF
    return row["Дощ на метеостанціях, мм"] if missed_by_map else row["Дощ, мм"]


def contour(geometry):
    polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    points, codes = [], []
    for polygon in polygons:
        for ring in polygon:
            points += ring
            codes += [Contour.MOVETO] + [Contour.LINETO] * (len(ring) - 2) + [Contour.CLOSEPOLY]
    return Contour(points, codes)


def read_borders():
    features = json.loads((DATA / "borders.geojson").read_text(encoding="utf-8"))["features"]
    raions, lines = {}, []
    for feature in features:
        kind = feature["properties"]["kind"]
        if kind == "область":
            oblast = contour(feature["geometry"])
        elif kind == "район":
            raions[feature["properties"]["name"]] = contour(feature["geometry"])
        elif kind == "межа між районами":
            lines += [np.array(line) for line in feature["geometry"]["coordinates"]]
    return oblast, raions, lines


OBLAST, RAION_CONTOURS, RAION_LINES = read_borders()


def map_frame(ax, line_width, outline_width):
    clip = PathPatch(OBLAST, transform=ax.transData, facecolor="none", edgecolor="none")
    ax.add_patch(clip)
    for points in RAION_LINES:
        ax.plot(points[:, 0], points[:, 1], color="white", lw=line_width, zorder=3, clip_path=clip, solid_joinstyle="round")
    ax.add_patch(PathPatch(OBLAST, facecolor="none", edgecolor=INK, lw=outline_width, zorder=4, joinstyle="round"))
    west, south = OBLAST.vertices.min(axis=0)
    east, north = OBLAST.vertices.max(axis=0)
    ax.set(xlim=(west - 0.02, east + 0.02), ylim=(south - 0.02, north + 0.02), aspect=LAT_SCALE)
    ax.axis("off")
    return clip


def cells_to_grid(cells, year):
    edge = 3
    row = ((cells["Широта"].max() - cells["Широта"]) * 30).round().astype(int) + edge
    column = ((cells["Довгота"] - cells["Довгота"].min()) * 30).round().astype(int) + edge
    grid = np.full((row.max() + edge + 1, column.max() + edge + 1), np.nan)
    grid[row, column] = cells[year]
    for _ in range(edge):
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            grid = np.where(np.isnan(grid), np.roll(grid, step, axis), grid)
    margin = edge / 30 + 1 / 60
    extent = [cells["Довгота"].min() - margin, cells["Довгота"].max() + margin,
              cells["Широта"].min() - margin, cells["Широта"].max() + margin]
    return grid, extent


def draw_year_map(ax, cells, year):
    grid, extent = cells_to_grid(cells, year)
    classes = np.digitize(grid, [STRONG_LIMIT, DROUGHT_LIMIT, WET_LIMIT])
    colors = ListedColormap([RED, ORANGE, GREEN, BLUE])
    clip = map_frame(ax, line_width=0.7, outline_width=0.6)
    picture = ax.imshow(classes, extent=extent, cmap=colors, vmin=-0.5, vmax=3.5, interpolation="nearest",
                        aspect=LAT_SCALE, zorder=1)
    picture.set_clip_path(clip)


def chart_years(years):
    figure, ax = canvas(1664, 608)
    for number, (year, row) in enumerate(years.iterrows()):
        x, y = number % 10 * 168, number // 10 * 156
        tile(ax, x, y, 152, 140, YEAR_COLORS[row["Висновок"]])
        if row["Висновок"] == STRONG_YEAR:
            write(ax, x + 76, y + 52, year_label(year), 46, "white", "bold", "center")
            write(ax, x + 76, y + 101, f"{rain_to_show(row)} мм", 30, "white", ha="center")
        else:
            write(ax, x + 76, y + 70, year_label(year), 40, ha="center")
    legend(ax, 1032, 474, 46, 34, 32, [(color, verdict) for verdict, color in YEAR_COLORS.items()])
    save(figure, "1_roky.png")


def chart_maps(cells, years):
    width, height, step_x, step_y = 1664, 664, 166.4, 166
    figure, ax = canvas(width, height)
    for number, year in enumerate(YEARS):
        x, y = number % 10 * step_x, number // 10 * step_y
        strong = years.loc[year, "Висновок"] == STRONG_YEAR
        write(ax, x + 80, y + 14, year_label(year), 28, RED if strong else INK, "bold" if strong else "normal", "center")
        map_ax = figure.add_axes([x / width, 1 - (y + 164) / height, 160 / width, 136 / height])
        draw_year_map(map_ax, cells, year)
    legend(ax, 1040, 506, 40, 30, 30, [(RED, "сильна посуха"), (ORANGE, "посуха"), (GREEN, "звичайне літо"), (BLUE, "вологе літо")])
    save(figure, "2_karty.png")


def chart_raions(raions):
    figure = plt.figure(figsize=(8.8, 7.9), facecolor=PAPER)
    ax = figure.add_axes([0, 0, 1, 1])
    from_rare_to_frequent = raions["Років із посухою"].sort_values().index
    shades = dict(zip(from_rare_to_frequent, RAION_SHADES))
    clip = map_frame(ax, line_width=3, outline_width=1.8)
    ax.add_patch(PathPatch(OBLAST, facecolor=shades["Миколаївський"], edgecolor="none", zorder=0))
    for name in RAIONS:
        shade, times = shades[name], raions.loc[name, "Років із посухою"]
        color = "white" if shade == RED else INK
        x, y = RAION_LABELS[name]
        ax.add_patch(PathPatch(RAION_CONTOURS[name], facecolor=shade, edgecolor=shade, lw=1.5, zorder=1, clip_path=clip))
        write(ax, x + 0.01, y, str(times), 82, color, "bold", "right", "baseline", zorder=6)
        write(ax, x + 0.03, y, "разів", 34, color, "normal", "left", "baseline", zorder=6)
        write(ax, x, y - 0.083, name, 27, color, "bold", "center", zorder=6)
    save(figure, "3_raiony.png")


def chart_rain(years, usual_rain):
    rain = years.apply(rain_to_show, axis=1)
    strong = rain[years["Висновок"] == STRONG_YEAR]
    figure = plt.figure(figsize=(16.64, 6.6), facecolor=PAPER)
    ax = figure.add_axes([0.085, 0.14, 0.905, 0.74], facecolor=PAPER)
    ax.plot(rain.index, rain, color=WATER, lw=4, marker="o", markersize=8, label="дощ за травень–серпень")
    ax.axhline(usual_rain, color=GREY, lw=3, ls="--", label=f"звичайно: {usual_rain:.0f} мм")
    ax.plot(strong.index, strong, color=RED, ls="none", marker="o", markersize=20, label="сильна посуха")
    for year, value in strong.items():
        side = "right" if year + 1 in strong else "left" if year - 1 in strong else "center"
        write(ax, year, value - 33, str(year), 32, RED, "bold", side)
    ax.set(xlim=(1990, 2027), ylim=(0, 350), xticks=[1991, *range(1995, 2026, 5)], yticks=range(0, 351, 50))
    ax.set_xlabel("Рік", fontsize=22, color=INK)
    ax.set_ylabel("Дощ, мм", fontsize=22, color=INK, labelpad=14)
    ax.tick_params(labelsize=21, colors=INK, length=0, pad=8)
    ax.grid(axis="y", color=GREEN, lw=1.5)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncols=3, frameon=False, fontsize=22, labelcolor=INK)
    save(figure, "4_doshch.png")


def run():
    print("Крок 3. Картинки")
    book = pd.read_excel(RESULTS / "results.xlsx", sheet_name=None)
    years = book["Роки"].set_index("Рік")
    chart_years(years)
    chart_maps(book["ГТК по клітинках"], years)
    chart_raions(book["Райони"].set_index("Район"))
    chart_rain(years, book["Норма"].set_index("Показник").loc["Дощ за травень–серпень, мм"].item())
    print("   готово: картинки лежать у папці results")


if __name__ == "__main__":
    run()
