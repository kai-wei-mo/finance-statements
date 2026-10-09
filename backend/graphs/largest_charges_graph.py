import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

_MAX_DESC = 32


def _row_label(row: pd.Series) -> str:
    dt = row["Date"]
    if isinstance(dt, pd.Timestamp):
        dstr = dt.strftime("%m/%d")
    else:
        dstr = str(dt)[:10]
    desc = str(row["Description"])
    if len(desc) > _MAX_DESC:
        desc = desc[: _MAX_DESC - 1] + "…"
    return f"{dstr}  {desc}"


def plot_largest_charges(ax, df: pd.DataFrame, n: int = 10) -> None:
    """Horizontal bars: largest individual charges (Amount > 0) in the month."""
    ax.set_title("Largest Single Charges", fontweight="bold")
    ax.set_xlabel("Amount ($)")
    ax.grid(True, axis="x", alpha=0.3)

    if df.empty:
        ax.text(0.5, 0.5, "No data", ha="center", va="center", transform=ax.transAxes)
        return

    charges = df[df["Amount"] > 0].copy()
    if charges.empty:
        ax.text(0.5, 0.5, "No charges", ha="center", va="center", transform=ax.transAxes)
        return

    top = charges.nlargest(n, "Amount").sort_values("Amount", ascending=True)
    ax.set_title(f"Largest Single Charges (top {len(top)})", fontweight="bold")
    labels = [_row_label(top.loc[idx]) for idx in top.index]
    y_pos = np.arange(len(top))
    bars = ax.barh(
        y_pos,
        top["Amount"].values,
        color=plt.cm.plasma(np.linspace(0.25, 0.85, len(top))),
        height=0.72,
    )
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=8)

    xmax = float(top["Amount"].max())
    pad = xmax * 0.04 if xmax > 0 else 1.0
    ax.set_xlim(0, xmax + pad + max(80.0, xmax * 0.12))

    for bar in bars:
        w = bar.get_width()
        ax.text(
            w + pad * 0.15,
            bar.get_y() + bar.get_height() / 2,
            f"${w:,.2f}",
            ha="left",
            va="center",
            fontsize=8,
        )
