import calculate
import draw_charts
import load_data

if __name__ == "__main__":
    load_data.run()
    calculate.run()
    draw_charts.run()
    print("Усе готово. Таблиця і картинки лежать у папці results.")
