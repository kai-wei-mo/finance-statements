import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


class OverallVisualizer:
    def __init__(self, output_dir: str):
        self.output_dir = output_dir

    def create(self, df: pd.DataFrame):
        if df.empty:
            print("No expense data available for comparison")
            return

        payroll_df = df[df["Category"].str.contains("Payroll", case=False, na=False)].copy()
        expenses_df = df[~df["Category"].str.contains("Payroll", case=False, na=False)]
        expenses_df = expenses_df[expenses_df["Amount"] > 0]

        months = sorted(expenses_df["Month"].unique())
        if len(months) < 1:
            print("No monthly data available")
            return

        fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(18, 12))
        fig.suptitle(
            "Financial Comparison Across All Months (Payroll Excluded in Spending)",
            fontsize=16,
            fontweight="bold",
        )

        monthly_totals = expenses_df.groupby("Month")["Amount"].sum()
        month_names = [str(m) for m in monthly_totals.index]
        bars = ax1.bar(
            range(len(monthly_totals)),
            monthly_totals.values,
            color=plt.cm.viridis(np.linspace(0, 1, len(monthly_totals))),
        )
        ax1.set_title("Total Spending by Month", fontweight="bold")
        ax1.set_ylabel("Amount ($)")
        ax1.set_xticks(range(len(monthly_totals)))
        ax1.set_xticklabels(month_names, rotation=45)

        for bar in bars:
            height = bar.get_height()
            ax1.text(
                bar.get_x() + bar.get_width() / 2.0,
                height + (max(monthly_totals.values) - min(monthly_totals.values)) * 0.01,
                f"${height:,.0f}",
                ha="center",
                va="bottom",
                fontsize=9,
            )

        category_monthly = expenses_df.groupby(["Month", "Category"])["Amount"].sum().unstack(fill_value=0)
        category_monthly.plot(kind="bar", stacked=True, ax=ax2, colormap="tab20")
        ax2.set_title("Spending by Category Across Months", fontweight="bold")
        ax2.set_ylabel("Amount ($)")
        ax2.set_xlabel("Month")
        ax2.legend(bbox_to_anchor=(1.05, 1), loc="upper left")
        ax2.tick_params(axis="x", rotation=45)

        df = df.copy()
        df["YearWeek"] = df["Date"].dt.to_period("W").apply(lambda r: r.start_time)

        weekly_income = (
            df[df["Category"].str.contains("Payroll", case=False, na=False)].groupby("YearWeek")["Amount"].sum()
        )

        weekly_expenses = (
            df[~df["Category"].str.contains("Payroll", case=False, na=False)].groupby("YearWeek")["Amount"].sum()
        )

        weekly_df = pd.concat([weekly_income, weekly_expenses], axis=1, keys=["Income", "Expenses"]).fillna(0)

        weekly_df["Income"] = weekly_df["Income"].abs()

        weekly_df["PnL"] = weekly_df["Income"] - weekly_df["Expenses"]

        weekly_df["CumulativePnL"] = weekly_df["PnL"].cumsum()

        weekly_df = weekly_df[weekly_df.index >= pd.Timestamp("2024-08-21")]

        ax3.plot(weekly_df.index, weekly_df["CumulativePnL"], marker="o", color="mediumblue", linewidth=2)
        ax3.set_title("Cumulative Profit and Loss (PnL)", fontweight="bold")
        ax3.set_ylabel("Cumulative PnL ($)")
        ax3.set_xlabel("Week Starting")
        ax3.grid(True, alpha=0.3)

        for x, y in zip(weekly_df.index, weekly_df["CumulativePnL"]):
            ax3.text(x, y, f"${y:,.0f}", ha="center", va="bottom", fontsize=8, color="navy")

        overall_categories = expenses_df.groupby("Category")["Amount"].sum().sort_values(ascending=True).tail(10)
        y_pos = np.arange(len(overall_categories))
        bars = ax4.barh(
            y_pos,
            overall_categories.values,
            color=plt.cm.Set3(np.linspace(0, 1, len(overall_categories))),
        )
        ax4.set_yticks(y_pos)
        ax4.set_yticklabels(overall_categories.index)
        ax4.set_title("Top 10 Spending Categories (All Time)", fontweight="bold")
        ax4.set_xlabel("Total Amount ($)")
        for bar in bars:
            width = bar.get_width()
            ax4.text(
                width + max(overall_categories.values) * 0.01,
                bar.get_y() + bar.get_height() / 2,
                f"${width:,.0f}",
                ha="left",
                va="center",
                fontsize=9,
            )

        total_spent = expenses_df["Amount"].sum()
        avg_monthly = monthly_totals.mean()
        total_income = abs(payroll_df["Amount"].sum()) if not payroll_df.empty else 0
        pnl = total_income - total_spent

        summary_text = f"""
        Overall Summary:
        • Total Spending: ${total_spent:,.2f}
        • Total Earnings (Payroll): ${total_income:,.2f}
        • PnL: {'-' if pnl < 0 else ''}${abs(pnl):,.2f}
        • Average Monthly Spending: ${avg_monthly:,.2f}
        • Months Analyzed: {len(months)}
        • Highest Spending Month: {monthly_totals.idxmax()} (${monthly_totals.max():,.2f})
        """
        fig.text(
            0.98,
            0.02,
            summary_text,
            fontsize=10,
            ha="right",
            va="bottom",
            bbox=dict(boxstyle="round,pad=0.3", facecolor="lightblue", alpha=0.8),
        )

        plt.tight_layout()
        path = f"{self.output_dir}/monthly_comparison.png"
        plt.savefig(path, dpi=300, bbox_inches="tight")
        plt.close()
        print(f"Comparison visualization saved: {path}")
