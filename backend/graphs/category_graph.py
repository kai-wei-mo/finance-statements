import matplotlib.pyplot as plt
import numpy as np


def plot_category(ax, month_data):
    """Pie chart showing expenses by category (payroll excluded)."""
    category_totals = month_data.groupby("Category")["Amount"].sum()

    # Exclude payroll and any income categories
    expenses = category_totals[
        (~category_totals.index.str.contains("Payroll", case=False, na=False))
        & (category_totals > 0)
    ].sort_values(ascending=False)

    if expenses.empty:
        ax.text(0.5, 0.5, "No expense data", ha="center", va="center", fontsize=12)
        return

    colors = plt.cm.tab20(np.linspace(0, 1, len(expenses)))

    wedges, texts, autotexts = ax.pie(
        expenses.values,
        labels=expenses.index,
        autopct="%1.1f%%",
        startangle=90,
        colors=colors,
        wedgeprops=dict(width=0.7, edgecolor="w"),
    )

    ax.set_title("Spending by Category", fontweight="bold")
    ax.axis("equal")
