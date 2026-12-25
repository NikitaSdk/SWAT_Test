import numpy as np

from config import DAYS, HALF, MONTHS, NORMAL_YEAR, NORM_YEARS, PART, PART_YEAR, STRONG_YEAR


def rain_sum(rain, year):
    total = 0
    for month in MONTHS:
        total = total + rain[f"{year}-{month:02d}"]
    return total


def heat_sum(temp_max, temp_min, year):
    total = 0
    for month in MONTHS:
        column = f"{year}-{month:02d}"
        month_temperature = (temp_max[column] + temp_min[column]) / 2
        total = total + month_temperature * DAYS[month]
    return total


def htc(rain, heat):
    return 10 * rain / heat


def area_share(values, limit):
    return 100 * (values < limit).mean()


def year_verdict(drought_area, strong_area, strong_stations):
    if strong_area >= HALF or strong_stations >= HALF:
        return STRONG_YEAR
    if drought_area >= PART:
        return PART_YEAR
    return NORMAL_YEAR


def once_in_years(all_years, dry_years):
    return all_years / dry_years


def usual_harvest(harvest):
    return harvest.rolling(5).mean().shift(1)


def change_pct(value, usual):
    return 100 * (value - usual) / usual


def four_points_average(south_west, south_east, north_west, north_east, to_north, to_east):
    south = (1 - to_east) * south_west + to_east * south_east
    north = (1 - to_east) * north_west + to_east * north_east
    return (1 - to_north) * south + to_north * north


def scale_rain(map_usual, era5_new, era5_usual):
    return map_usual * era5_new / era5_usual


def shift_temperature(map_usual, era5_new, era5_usual):
    return map_usual + (era5_new - era5_usual)


def into_range(value, low, high):
    return value.clip(low, high)


def correction_factor(corrected, calculated):
    return corrected / calculated


def distance_km(lat_1, lon_1, lat_2, lon_2):
    north = (lat_1 - lat_2) * 111.2
    east = (lon_1 - lon_2) * 111.2 * np.cos(np.radians(47.4))
    return np.sqrt(north ** 2 + east ** 2)


def nearby_average(values, distances):
    weights = 1 / distances ** 2
    return (weights * values).sum(axis=1) / weights.sum(axis=1)


def average_error(calculated, measured):
    return (calculated - measured).abs().mean()


def correlation(calculated, measured):
    return calculated.corr(measured)


def ped_index(temperature, rain):
    usual_temperature = temperature.loc[NORM_YEARS]
    usual_rain = rain.loc[NORM_YEARS]
    warmer = (temperature - usual_temperature.mean()) / usual_temperature.std()
    wetter = (rain - usual_rain.mean()) / usual_rain.std()
    return warmer - wetter
