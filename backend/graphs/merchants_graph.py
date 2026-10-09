import numpy as np
import matplotlib.pyplot as plt


def plot_merchants(ax, df):
    merchant_totals = df.groupby("Description")["Amount"].sum().sort_values(ascending=True).tail(10)
    y_pos = np.arange(len(merchant_totals))
    bars = ax.barh(
        y_pos,
        merchant_totals.values,
        color=plt.cm.viridis(np.linspace(0, 1, len(merchant_totals))),
    )
    ax.set_yticks(y_pos)
    ax.set_yticklabels([desc[:30] + "..." if len(desc) > 30 else desc for desc in merchant_totals.index])
    ax.set_title("Top 10 Merchants", fontweight="bold")
    for bar in bars:
        width = bar.get_width()
        ax.text(
            width + 1,
            bar.get_y() + bar.get_height() / 2,
            f"${width:.2f}",
            ha="left",
            va="center",
            fontsize=8,
        )
