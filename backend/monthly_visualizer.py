import matplotlib.pyplot as plt

from graphs.category_graph import plot_category
from graphs.cumulative_mtd_graph import plot_cumulative_mtd
from graphs.largest_charges_graph import plot_largest_charges
from graphs.merchants_graph import plot_merchants


class MonthlyVisualizer:
    def __init__(self, output_dir: str):
        self.output_dir = output_dir

    def create(self, month, df):
        month_data = df[df["Month"] == month]
        if month_data.empty:
            print(f"No data for {month}")
            return

        fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(16, 12))
        fig.suptitle(
            f"Financial Overview - {month_data['Month_Name'].iloc[0]}",
            fontsize=16,
            fontweight="bold",
        )

        # Remove payroll for non-category charts
        no_payroll = month_data[~month_data["Category"].str.contains("Payroll", case=False, na=False)]

        plot_category(ax1, month_data)
        plot_largest_charges(ax2, no_payroll)
        plot_merchants(ax3, no_payroll)
        plot_cumulative_mtd(ax4, no_payroll)

        total_spent = abs(no_payroll[no_payroll["Amount"] > 0]["Amount"].sum())
        total_earned = abs(
            month_data[month_data["Category"].str.contains("Payroll", case=False, na=False)]["Amount"].sum()
        )

        summary_text = (
            f"Total Spent: ${total_spent:,.2f}\n"
            f"Total Earned (Payroll): ${abs(total_earned):,.2f}\n"
            f"PnL: {'-' if (total_earned - total_spent) < 0 else ''}${abs(total_earned - total_spent):,.2f}"
        )

        fig.text(
            0.02,
            0.02,
            summary_text,
            fontsize=10,
            ha="left",
            va="bottom",
            bbox=dict(boxstyle="round,pad=0.3", facecolor="whitesmoke", alpha=0.8),
        )

        plt.tight_layout()
        path = f"{self.output_dir}/monthly_spending_{month}.png"
        plt.savefig(path, dpi=300, bbox_inches="tight")
        plt.close()
        print(f"Saved {path}")
