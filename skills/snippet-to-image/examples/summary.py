from statistics import mean


def report(readings):
    """汇总当天的温度读数。"""
    average = mean(readings)
    print(f"温度均值  {average:.1f} °C")
    low, high = min(readings), max(readings)
    print(f"温度范围  {low:.1f} – {high:.1f} °C")


if __name__ == "__main__":
    report([20.0, 23.0, 22.0, 25.0])
