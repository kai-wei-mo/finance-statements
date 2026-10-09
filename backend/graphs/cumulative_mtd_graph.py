import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd


def plot_cumulative_mtd(ax, df: pd.DataFrame) -> None:
    """Cumulative daily sum of Amount across the full calendar month (0 on no-spend days)."""
    ax.set_title("Month-to-Date Cumulative Spending", fontweight="bold")
    ax.set_ylabel("Cumulative ($)")
    ax.grid(True, alpha=0.3)

    if df.empty:
        ax.text(0.5, 0.5, "No data", ha="center", va="center", transform=ax.transAxes)
        return

    period = df["Date"].dt.to_period("M").iloc[0]
    start = period.start_time.normalize()
    end = period.end_time.normalize()
    idx = pd.date_range(start, end, freq="D")

    daily = (
        df.groupby(df["Date"].dt.normalize(), sort=True)["Amount"]
        .sum()
        .reindex(idx, fill_value=0.0)
    )
    cumulative = daily.cumsum()

    ax.plot(
        cumulative.index,
        cumulative.values,
        color="darkgreen",
        linewidth=2,
        marker="o",
        markersize=3,
    )
    ax.fill_between(
        cumulative.index,
        cumulative.values,
        alpha=0.12,
        color="darkgreen",
    )

    final = float(cumulative.iloc[-1])
    t0 = cumulative.index[0]
    t1 = cumulative.index[-1]
    span_days = mdates.date2num(t1) - mdates.date2num(t0)
    if span_days <= 0:
        span_days = 1.0
    per_day = final / span_days

    ax.plot(
        [t0, t1],
        [0.0, final],
        color="crimson",
        linestyle="--",
        linewidth=1.5,
        label=f"Even pace: ${per_day:,.2f}/day",
        zorder=4,
    )
    ax.legend(loc="upper left", fontsize=8, framealpha=0.9)

    ax.xaxis.set_major_locator(mdates.WeekdayLocator(interval=1))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax.tick_params(axis="x", rotation=35)
    ax.axhline(y=final, color="gray", linestyle="--", linewidth=0.8, alpha=0.6)
    ax.text(
        0.98,
        0.02,
        f"MTD total: ${final:,.2f}",
        transform=ax.transAxes,
        ha="right",
        va="bottom",
        fontsize=9,
        bbox=dict(boxstyle="round,pad=0.25", facecolor="whitesmoke", alpha=0.85),
    )
