import json
import time

import netCDF4
import numpy as np
import pandas as pd
import requests
from matplotlib.path import Path as Contour

from config import DATA, MONTHS, RAW, YEARS

TERRACLIMATE_URL = "https://tds-proxy.nkn.uidaho.edu/thredds/ncss/grid/agg_terraclimate_{name}_1950_CurrentYear_GLOBE.nc"
TERRACLIMATE_AREA = {
    "north": 48.36,
    "south": 46.34,
    "west": 30.07,
    "east": 33.33,
    "horizStride": 1,
    "time_start": "1990-09-01T00:00:00Z",
    "time_end": "2025-12-31T00:00:00Z",
    "accept": "netcdf",
}
TERRACLIMATE_TABLES = {
    "ppt": ("rain.xlsx", "Опади за місяць, мм (1 мм = 1 літр води на 1 м²)"),
    "tmax": ("temp_max.xlsx", "Найвища температура доби, у середньому за місяць, °C"),
    "tmin": ("temp_min.xlsx", "Найнижча температура доби, у середньому за місяць, °C"),
    "PDSI": ("pdsi.xlsx", "Індекс Палмера (PDSI), бали: від −4 і нижче — надзвичайна посуха"),
}

ERA5_URL = "https://archive-api.open-meteo.com/v1/archive"
ERA5_YEARS = range(2018, 2027)


def save_excel(path, about, sheets):
    with pd.ExcelWriter(path, engine="openpyxl") as book:
        pd.DataFrame(about).to_excel(book, sheet_name="Опис", index=False, header=False)
        for sheet, table in sheets.items():
            table.to_excel(book, sheet_name=sheet, index=False, freeze_panes=(1, 1))
        book.sheets["Опис"].column_dimensions["A"].width = 22
        book.sheets["Опис"].column_dimensions["B"].width = 110


def terraclimate_request(name):
    parameters = {"var": name, **TERRACLIMATE_AREA}
    return requests.Request("GET", TERRACLIMATE_URL.format(name=name), params=parameters).prepare()


def download_terraclimate(name):
    path = RAW / f"{name}.nc"
    if path.exists():
        return
    print(f"   завантажую {name} із TerraClimate...")
    answer = requests.get(terraclimate_request(name).url, timeout=300)
    answer.raise_for_status()
    path.write_bytes(answer.content)


def inside(points, geometry):
    polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
    result = np.zeros(len(points), dtype=bool)
    for polygon in polygons:
        for ring in polygon:
            result ^= Contour(ring).contains_points(points)
    return result


def find_cells(latitudes, longitudes):
    grid_lon, grid_lat = np.meshgrid(longitudes, latitudes)
    points = np.column_stack([grid_lon.ravel(), grid_lat.ravel()])
    cells = pd.DataFrame({"Широта": points[:, 1].round(4), "Довгота": points[:, 0].round(4), "Район": ""})
    borders = json.loads((DATA / "borders.geojson").read_text(encoding="utf-8"))
    for feature in borders["features"]:
        if feature["properties"]["kind"] == "район":
            cells.loc[inside(points, feature["geometry"]), "Район"] = feature["properties"]["name"]
    return cells[cells["Район"] != ""]


def read_terraclimate(name):
    with netCDF4.Dataset(RAW / f"{name}.nc") as file:
        cells = find_cells(file["lat"][:].data, file["lon"][:].data)
        dates = pd.Timestamp("1900-01-01") + pd.to_timedelta(file["time"][:].data, unit="D")
        values = file[name][:].filled(np.nan).reshape(len(dates), -1)
    return cells, dates, values[:, cells.index]


def cells_sheet(cells, dates, values):
    season = [number for number, date in enumerate(dates) if date.month in MONTHS and date.year in YEARS]
    columns = [f"{dates[number]:%Y-%m}" for number in season]
    table = pd.DataFrame(values[season].T.round(2), columns=columns, index=cells.index)
    return pd.concat([cells, table], axis=1)


def region_sheet(dates, values):
    table = pd.DataFrame({"Рік": dates.year, "Місяць": dates.month, "Значення": values.mean(axis=1).round(2)})
    return table.pivot(index="Рік", columns="Місяць", values="Значення").reset_index()


def terraclimate_to_excel(name):
    file_name, meaning = TERRACLIMATE_TABLES[name]
    print(f"   записую {file_name}...")
    cells, dates, values = read_terraclimate(name)
    about = [
        ["Що за числа", meaning],
        ["Звідки", "TerraClimate v1.1, Каліфорнійський університет у Мерседі. Ліцензія CC BY 4.0"],
        ["Опис набору", "https://doi.org/10.5281/zenodo.23961197"],
        ["Посилання на файл", terraclimate_request(name).url],
        ["Аркуш «Клітинки»", f"{len(cells)} клітинок карти, кожна приблизно 3,7 × 2,5 км. Стовпець 2024-07 — липень 2024 року"],
        ["Аркуш «Область»", "Середнє по області за кожен місяць. Стовпці 1–12 — місяці"],
    ]
    sheets = {"Область": region_sheet(dates, values)}
    if name != "PDSI":
        sheets = {"Клітинки": cells_sheet(cells, dates, values), **sheets}
    save_excel(DATA / file_name, about, sheets)


def era5_nodes():
    cells = pd.read_excel(DATA / "rain.xlsx", sheet_name="Клітинки", usecols=["Широта", "Довгота"])
    south = np.floor(cells["Широта"] * 4) / 4
    west = np.floor(cells["Довгота"] * 4) / 4
    return sorted({(lat + up, lon + right) for lat, lon in zip(south, west) for up in (0, 0.25) for right in (0, 0.25)})


def download_era5(nodes, year):
    parameters = {
        "latitude": ",".join(str(lat) for lat, lon in nodes),
        "longitude": ",".join(str(lon) for lat, lon in nodes),
        "elevation": ",".join("nan" for _ in nodes),
        "start_date": f"{year}-05-01",
        "end_date": f"{year}-08-31",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
        "models": "era5",
        "timezone": "UTC",
        "cell_selection": "nearest",
    }
    for _ in range(20):
        answer = requests.get(ERA5_URL, params=parameters, timeout=120).json()
        if isinstance(answer, list):
            return answer
        time.sleep(30)
    raise RuntimeError(f"Open-Meteo не відповідає: {answer}")


def era5_months(node, year, answer):
    days = pd.DataFrame(answer["daily"])
    days["Місяць"] = pd.to_datetime(days["time"]).dt.month
    days["Температура"] = (days["temperature_2m_max"] + days["temperature_2m_min"]) / 2
    rows = []
    for month, month_days in days.groupby("Місяць"):
        rain = round(month_days["precipitation_sum"].sum(), 2)
        temperature = round(month_days["Температура"].mean(), 3)
        rows.append([year, month, *node, rain, temperature])
    return rows


def era5_to_excel():
    print("   завантажую ERA5 з Open-Meteo (до 15 хвилин: сайт обмежує кількість запитів за хвилину)...")
    nodes = era5_nodes()
    rows = []
    for year in ERA5_YEARS:
        for start in range(0, len(nodes), 30):
            part = nodes[start:start + 30]
            for node, answer in zip(part, download_era5(part, year)):
                rows += era5_months(node, year, answer)
    table = pd.DataFrame(rows, columns=["Рік", "Місяць", "Широта", "Довгота", "Опади, мм", "Температура, °C"])
    about = [
        ["Що за числа", "Опади за місяць, мм, і середня температура місяця, °C"],
        ["Звідки", "ERA5 (ECMWF, Copernicus) через Open-Meteo. Ліцензія CC BY 4.0"],
        ["Сайт", "https://open-meteo.com/en/docs/historical-weather-api"],
        ["Навіщо", "TerraClimate закінчується 2025 роком. За цією таблицею пораховано 2026 рік"],
    ]
    save_excel(DATA / "era5.xlsx", about, {"ERA5": table})


def run():
    print("Крок 1. Дані")
    RAW.mkdir(parents=True, exist_ok=True)
    for name, (file_name, _) in TERRACLIMATE_TABLES.items():
        if not (DATA / file_name).exists():
            download_terraclimate(name)
            terraclimate_to_excel(name)
    if not (DATA / "era5.xlsx").exists():
        era5_to_excel()
    print("   готово: таблиці Excel лежать у папці data")


if __name__ == "__main__":
    run()
