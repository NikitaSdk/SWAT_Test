from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RAW = DATA / "raw"
RESULTS = ROOT / "results"

YEARS = range(1991, 2027)
MONTHS = [5, 6, 7, 8]
DAYS = {5: 31, 6: 30, 7: 31, 8: 31}
SEASON_DAYS = 123

STRONG_LIMIT = 0.5
DROUGHT_LIMIT = 0.6
WET_LIMIT = 1.0

HALF = 50
PART = 20

STRONG_YEAR = "сильна посуха"
PART_YEAR = "посуха на частині області"
NORMAL_YEAR = "без посухи"

NEW_YEAR = 2026
REFERENCE_YEARS = range(2018, 2026)
NORM_YEARS = slice(1991, 2020)

RAIONS = ["Миколаївський", "Вознесенський", "Баштанський", "Первомайський"]

RED = "#a62a17"
ORANGE = "#eaa53c"
GREEN = "#d3dec6"
BLUE = "#8fbccd"
INK = "#18261f"
GREY = "#53605a"
PAPER = "#f4f6f2"
