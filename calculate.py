import numpy as np
import pandas as pd

from config import (DATA, DROUGHT_LIMIT, HALF, MONTHS, NEW_YEAR, NORM_YEARS, RAIONS, REFERENCE_YEARS, RESULTS,
                    SEASON_DAYS, STRONG_LIMIT, STRONG_YEAR, YEARS)
from formulas import (area_share, average_error, change_pct, correction_factor, correlation, distance_km,
                      four_points_average, heat_sum, htc, into_range, nearby_average, once_in_years, ped_index,
                      rain_sum, scale_rain, shift_temperature, usual_harvest, year_verdict)


def read_cells(name):
    return pd.read_excel(DATA / f"{name}.xlsx", sheet_name="Клітинки").copy()


def read_region(name):
    return pd.read_excel(DATA / f"{name}.xlsx", sheet_name="Область", index_col="Рік")


def era5_at_cells(era5, column, year, month, cells):
    nodes = era5[(era5["Рік"] == year) & (era5["Місяць"] == month)]
    node_values = nodes.set_index(["Широта", "Довгота"])[column]
    south = np.floor(cells["Широта"] * 4) / 4
    west = np.floor(cells["Довгота"] * 4) / 4
    to_north = (cells["Широта"] - south) * 4
    to_east = (cells["Довгота"] - west) * 4

    def point(up, right):
        return node_values.loc[list(zip(south + up, west + right))].to_numpy()

    return four_points_average(point(0, 0), point(0, 0.25), point(0.25, 0), point(0.25, 0.25), to_north, to_east)


def era5_tables(cells):
    era5 = pd.read_excel(DATA / "era5.xlsx", sheet_name="ERA5")
    rain, temperature = {}, {}
    for year in [*REFERENCE_YEARS, NEW_YEAR]:
        for month in MONTHS:
            column = f"{year}-{month:02d}"
            rain[column] = era5_at_cells(era5, "Опади, мм", year, month, cells)
            temperature[column] = era5_at_cells(era5, "Температура, °C", year, month, cells)
    return pd.DataFrame(rain), pd.DataFrame(temperature)


def estimate_year(table, era5_table, year, usual_years, formula):
    result = pd.DataFrame(index=table.index)
    for month in MONTHS:
        new_column = f"{year}-{month:02d}"
        usual_columns = [f"{usual_year}-{month:02d}" for usual_year in usual_years]
        map_usual = table[usual_columns].mean(axis=1)
        era5_new = era5_table[new_column]
        era5_usual = era5_table[usual_columns].mean(axis=1)
        result[new_column] = formula(map_usual, era5_new, era5_usual)
    return result


def correct_new_year(rain):
    official = pd.read_excel(DATA / "official_2026.xlsx", sheet_name="Виміри", index_col="Пункт")
    distances = pd.DataFrame({
        place: distance_km(rain["Широта"], rain["Довгота"], point["Широта"], point["Довгота"])
        for place, point in official.iterrows()
    })
    nearest_cells = distances.idxmin()
    report = pd.DataFrame(index=official.index)
    for part, months in {"Травень": [5], "Літо": [6, 7, 8]}.items():
        columns = [f"{NEW_YEAR}-{month:02d}" for month in months]
        calculated = rain.loc[nearest_cells, columns].sum(axis=1).set_axis(official.index)
        low, high = official[f"{part} від, мм"], official[f"{part} до, мм"]
        corrected = into_range(calculated, low, high)
        factors = correction_factor(corrected, calculated)
        rain[columns] = rain[columns].mul(nearby_average(factors, distances), axis=0)
        report[f"{part}: розрахували, мм"] = calculated.round(0).astype(int)
        report[f"{part}: виміряли від, мм"] = low
        report[f"{part}: виміряли до, мм"] = high
        report[f"{part}: поправка, разів"] = factors.round(2)
        report[f"{part}: після поправки, мм"] = corrected.round(0).astype(int)
    return report


def method_check_table(rain, temp_max, temp_min, era5_rain, era5_temperature):
    rows = []
    for year in REFERENCE_YEARS:
        other_years = [other for other in REFERENCE_YEARS if other != year]
        new_rain = estimate_year(rain, era5_rain, year, other_years, scale_rain)
        new_max = estimate_year(temp_max, era5_temperature, year, other_years, shift_temperature)
        new_min = estimate_year(temp_min, era5_temperature, year, other_years, shift_temperature)
        real = htc(rain_sum(rain, year), heat_sum(temp_max, temp_min, year))
        repeated = htc(rain_sum(new_rain, year), heat_sum(new_max, new_min, year))
        rows.append({
            "Рік": year,
            "ГТК на карті": round(real.mean(), 2),
            "ГТК відтворений": round(repeated.mean(), 2),
            "Середня похибка ГТК": round(average_error(repeated, real), 3),
            "Посуха на карті, % площі": round(area_share(real, DROUGHT_LIMIT)),
            "Посуха відтворена, % площі": round(area_share(repeated, DROUGHT_LIMIT)),
        })
    return pd.DataFrame(rows).set_index("Рік")


def station_table():
    stations = pd.read_excel(DATA / "stations.xlsx", sheet_name="Метеостанції")
    stations["ГТК виміряно"] = htc(stations["Дощ виміряно, мм"], stations["Температура виміряно, °C"] * SEASON_DAYS)
    stations["ГТК на карті"] = htc(stations["Дощ на карті, мм"], stations["Температура на карті, °C"] * SEASON_DAYS)
    return stations


def station_years_table(stations):
    by_year = stations.groupby("Рік")
    return pd.DataFrame({
        "Скільки метеостанцій": by_year.size(),
        "Із них із сильною посухою": by_year["ГТК виміряно"].apply(lambda values: (values < STRONG_LIMIT).sum()),
        "Сильна посуха, % метеостанцій": by_year["ГТК виміряно"].apply(area_share, STRONG_LIMIT).round(0).astype(int),
        "Дощ виміряно, мм": by_year["Дощ виміряно, мм"].mean().round(0).astype(int),
        "Дощ на карті, мм": by_year["Дощ на карті, мм"].mean().round(0),
        "ГТК виміряно": by_year["ГТК виміряно"].mean().round(2),
        "ГТК на карті": by_year["ГТК на карті"].mean().round(2),
    })


def accuracy_table(stations):
    pairs = stations.dropna()
    rain_measured, rain_map = pairs["Дощ виміряно, мм"], pairs["Дощ на карті, мм"]
    htc_measured, htc_map = pairs["ГТК виміряно"], pairs["ГТК на карті"]
    same_answer = (htc_measured < DROUGHT_LIMIT) == (htc_map < DROUGHT_LIMIT)
    yearly = pairs.groupby("Рік")[["ГТК виміряно", "ГТК на карті"]].mean()
    rows = [
        ("Скільки порівнянь (метеостанція і рік)", len(pairs)),
        ("Дощ на метеостанціях, у середньому, мм", rain_measured.mean().round(0)),
        ("Дощ на карті в тих самих точках, у середньому, мм", rain_map.mean().round(0)),
        ("На скільки карта завищує дощ, %", change_pct(rain_map.mean(), rain_measured.mean()).round(1)),
        ("Середня похибка ГТК для однієї точки й року", round(average_error(htc_map, htc_measured), 2)),
        ("Кореляція ГТК для однієї точки й року", round(correlation(htc_map, htc_measured), 2)),
        ("Кореляція ГТК у середньому за рік", round(correlation(yearly["ГТК на карті"], yearly["ГТК виміряно"]), 2)),
        ("Однакова відповідь, була посуха чи ні, %", round(100 * same_answer.mean())),
    ]
    return pd.DataFrame(rows, columns=["Показник", "Значення"]).set_index("Показник")


def years_table(season_rain, season_heat, cells_htc, station_years):
    drought_area = area_share(cells_htc, DROUGHT_LIMIT)
    strong_area = area_share(cells_htc, STRONG_LIMIT)
    strong_stations = station_years["Сильна посуха, % метеостанцій"]
    return pd.DataFrame({
        "Дощ, мм": season_rain.mean().round(0).astype(int),
        "Температура, °C": (season_heat.mean() / SEASON_DAYS).round(1),
        "ГТК": cells_htc.mean().round(2),
        "Посуха, % площі": drought_area.round(0).astype(int),
        "Сильна посуха, % площі": strong_area.round(0).astype(int),
        "Сильна посуха, % метеостанцій": strong_stations,
        "Дощ на метеостанціях, мм": station_years["Дощ виміряно, мм"],
        "Висновок": [year_verdict(drought_area[year], strong_area[year], strong_stations[year]) for year in YEARS],
    })


def norm_table(season_rain, season_heat, cells_htc):
    temperature = season_heat.mean() / SEASON_DAYS
    rows = [
        ("Дощ за травень–серпень, мм", season_rain.mean().loc[NORM_YEARS].mean().round(1)),
        ("Середня температура, °C", temperature.loc[NORM_YEARS].mean().round(1)),
        ("ГТК", cells_htc.mean().loc[NORM_YEARS].mean().round(2)),
    ]
    return pd.DataFrame(rows, columns=["Показник", "Середнє за 1991–2020 роки"]).set_index("Показник")


def raions_table(cells_htc, cell_raions):
    rows = []
    for name in RAIONS:
        drought_area = area_share(cells_htc[cell_raions == name], DROUGHT_LIMIT)
        dry_years = drought_area.index[drought_area >= HALF].tolist()
        rows.append({
            "Район": name,
            "Років із посухою": len(dry_years),
            "Усього років": len(YEARS),
            "У середньому раз на … років": round(once_in_years(len(YEARS), len(dry_years)), 1),
            "Які роки": ", ".join(map(str, dry_years)),
        })
    return pd.DataFrame(rows).set_index("Район")


def harvest_table():
    crops = pd.read_excel(DATA / "harvest.xlsx", sheet_name="Урожайність", index_col="Рік")
    month_rain = read_region("rain")
    autumn = [month_rain.loc[year - 1, [9, 10, 11, 12]].sum() for year in crops.index]
    spring = [month_rain.loc[year, [1, 2, 3, 4]].sum() for year in crops.index]
    table = pd.DataFrame(index=crops.index)
    table["Дощ вересень–квітень, мм"] = [round(before + after) for before, after in zip(autumn, spring)]
    for column, short in {"Зернові та зернобобові, ц/га": "Зернові", "Соняшник, ц/га": "Соняшник"}.items():
        usual = usual_harvest(crops[column])
        table[f"{short}: зібрали, ц/га"] = crops[column]
        table[f"{short}: звичайно, ц/га"] = usual.round(1)
        table[f"{short}: різниця, %"] = change_pct(crops[column], usual).round(0)
    return table


def other_table(season_rain, season_heat, cells_htc, station_years):
    return pd.DataFrame({
        "ГТК на карті": cells_htc.mean().round(2),
        "ГТК на метеостанціях": station_years["ГТК виміряно"],
        "Індекс Педя": ped_index(season_heat.mean(), season_rain.mean()).round(1),
        "Індекс Палмера (PDSI), серпень": read_region("pdsi")[8].reindex(list(YEARS)).round(1),
        "Рослинність із супутника (VHI)": read_region("vhi")["VHI"],
    })


def save_results(tables):
    RESULTS.mkdir(exist_ok=True)
    with pd.ExcelWriter(RESULTS / "results.xlsx", engine="openpyxl") as book:
        for sheet, (table, index_name) in tables.items():
            table.to_excel(book, sheet_name=sheet, index=index_name is not None, index_label=index_name, freeze_panes=(1, 1))
            for cell in book.sheets[sheet][1]:
                book.sheets[sheet].column_dimensions[cell.column_letter].width = max(9, min(26, len(str(cell.value)) + 3))
        for sheet in ("Точність", "Норма"):
            book.sheets[sheet].column_dimensions["A"].width = 55
        book.sheets["Райони"].column_dimensions["E"].width = 95


def run():
    print("Крок 2. Розрахунок")
    print("   читаю таблиці Excel...")
    rain, temp_max, temp_min = read_cells("rain"), read_cells("temp_max"), read_cells("temp_min")

    print("   рахую 2026 рік і звіряю його з вимірами гідрометцентру...")
    era5_rain, era5_temperature = era5_tables(rain)
    method_check = method_check_table(rain, temp_max, temp_min, era5_rain, era5_temperature)
    rain = rain.join(estimate_year(rain, era5_rain, NEW_YEAR, REFERENCE_YEARS, scale_rain))
    temp_max = temp_max.join(estimate_year(temp_max, era5_temperature, NEW_YEAR, REFERENCE_YEARS, shift_temperature))
    temp_min = temp_min.join(estimate_year(temp_min, era5_temperature, NEW_YEAR, REFERENCE_YEARS, shift_temperature))
    new_year_report = correct_new_year(rain)

    print("   рахую ГТК для кожної клітинки й року...")
    season_rain = pd.DataFrame({year: rain_sum(rain, year) for year in YEARS})
    season_heat = pd.DataFrame({year: heat_sum(temp_max, temp_min, year) for year in YEARS})
    cells_htc = htc(season_rain, season_heat)

    print("   порівнюю карту з метеостанціями...")
    stations = station_table()
    station_years = station_years_table(stations)

    years = years_table(season_rain, season_heat, cells_htc, station_years)
    places = rain[["Широта", "Довгота", "Район"]]
    save_results({
        "Роки": (years, "Рік"),
        "Норма": (norm_table(season_rain, season_heat, cells_htc), "Показник"),
        "Райони": (raions_table(cells_htc, rain["Район"]), "Район"),
        "Урожай": (harvest_table(), "Рік"),
        "2026 рік": (new_year_report, "Пункт"),
        "Перевірка способу 2026": (method_check, "Рік"),
        "Метеостанції": (station_years, "Рік"),
        "Точність": (accuracy_table(stations), "Показник"),
        "Інші показники": (other_table(season_rain, season_heat, cells_htc, station_years), "Рік"),
        "ГТК по клітинках": (pd.concat([places, cells_htc.round(4)], axis=1), None),
    })
    strong_years = years.index[years["Висновок"] == STRONG_YEAR]
    print("   роки сильної посухи:", ", ".join(map(str, strong_years)))
    print("   готово: results/results.xlsx")


if __name__ == "__main__":
    run()
