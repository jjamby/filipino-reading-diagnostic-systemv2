import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats
import warnings

warnings.filterwarnings("ignore")

# ── Color palette ──────────────────────────────────────────────────────────────
COLORS = {
    "primary": "#6D6875",
    "secondary": "#B5838D",
    "accent": "#FFCDB2",
    "danger": "#C8314A",
    "light": "#F4F7F6",
    "frustration": "#C8314A",
    "instructional": "#FFCDB2",
    "independent": "#B5838D",
    "at_grade": "#6D6875",
}

sns.set_theme(style="whitegrid", palette="muted")

print("=" * 60)
print("  PART 1: DATA CLEANING AND EXPLORATION")
print("=" * 60)

# load dataset
df_raw = pd.read_csv("data/phil_iri_300_anonymized.csv")
print(f"\n[1.1] Dataset loaded: {df_raw.shape[0]} rows × {df_raw.shape[1]} columns")
print(df_raw.dtypes)

# look for missing values
print("\n[1.2] Missing values per column:")
missing = df_raw.isnull().sum()
print(
    missing[missing > 0]
    if missing.sum() > 0
    else "  → No missing values detected in numeric/categorical columns."
)

# The documentation notes
transferred = df_raw[df_raw["teacher_post_label"] == "Transferred"]
print(
    f"  → 'Transferred' post-label records: {len(transferred)} ({len(transferred) / len(df_raw) * 100:.1f}%)"
)

# detect outliers
print("\n[1.3] Outlier detection using IQR method:")
numeric_cols = ["gst_score", "word_reading_pct", "comprehension_pct"]
outlier_report = {}

for col in numeric_cols:
    Q1 = df_raw[col].quantile(0.25)
    Q3 = df_raw[col].quantile(0.75)
    IQR = Q3 - Q1
    lower, upper = Q1 - 1.5 * IQR, Q3 + 1.5 * IQR
    out = df_raw[(df_raw[col] < lower) | (df_raw[col] > upper)]
    outlier_report[col] = {
        "Q1": Q1,
        "Q3": Q3,
        "IQR": IQR,
        "lower_fence": lower,
        "upper_fence": upper,
        "n_outliers": len(out),
    }
    print(
        f"  {col}: Q1={Q1:.2f}, Q3={Q3:.2f}, IQR={IQR:.2f} | "
        f"Fences [{lower:.2f}, {upper:.2f}] | Outliers: {len(out)}"
    )

# z-score cross-check
print("\n  Z-score check (|z| > 3):")
for col in numeric_cols:
    z = np.abs(stats.zscore(df_raw[col].dropna()))
    extreme = (z > 3).sum()
    print(f"  {col}: {extreme} extreme values")

# encode categories
print("\n[1.4] Encoding categorical variables:")

label_order_pre = ["Beginning", "Emergent", "Instructional", "Independent"]
label_order_post = [
    "Beginning",
    "Emergent",
    "Instructional",
    "Independent",
    "Transferred",
]
level_order = ["Frustration", "Instructional", "Independent"]

df = df_raw.copy()

# Ordinal encoding
df["teacher_pre_label_enc"] = pd.Categorical(
    df["teacher_pre_label"], categories=label_order_pre, ordered=True
).codes
df["teacher_post_label_enc"] = pd.Categorical(
    df["teacher_post_label"], categories=label_order_post, ordered=True
).codes
df["source_label_enc"] = pd.Categorical(
    df["source_label_mapped"], categories=level_order, ordered=True
).codes

# One-hot encoding for section
section_dummies = pd.get_dummies(df["section"], prefix="sec")
df = pd.concat([df, section_dummies], axis=1)
print(
    "  → Ordinal encoding applied to: teacher_pre_label, teacher_post_label, source_label_mapped"
)
print(
    f"  → One-hot encoding applied to: section ({len(section_dummies.columns)} dummies created)"
)

# desc stats
print("\n[1.5] Descriptive Statistics:")
desc = df[numeric_cols].describe().round(2)
print(desc)


print("\n" + "=" * 60)
print("  PART 2: DATA TRANSFORMATION FOR SIMULATION INPUT")
print("=" * 60)

# group and aggregate by section
print("\n[2.1] Aggregation by section:")
agg = (
    df.groupby("section")
    .agg(
        n_students=("student_id", "count"),
        avg_gst=("gst_score", "mean"),
        avg_word_reading=("word_reading_pct", "mean"),
        avg_comprehension=("comprehension_pct", "mean"),
        pct_frustration=(
            "source_label_mapped",
            lambda x: (x == "Frustration").mean() * 100,
        ),
        pct_instructional=(
            "source_label_mapped",
            lambda x: (x == "Instructional").mean() * 100,
        ),
        pct_independent=(
            "source_label_mapped",
            lambda x: (x == "Independent").mean() * 100,
        ),
    )
    .round(2)
)
print(agg)

# normalization and standardization
print("\n[2.2] Min-max normalization and z-score standardization:")
for col in numeric_cols:
    df[f"{col}_norm"] = (df[col] - df[col].min()) / (df[col].max() - df[col].min())
    df[f"{col}_zscore"] = stats.zscore(df[col])
print(
    "  → Normalized columns: gst_score_norm, word_reading_pct_norm, comprehension_pct_norm"
)
print(
    "  → Z-score columns:    gst_score_zscore, word_reading_pct_zscore, comprehension_pct_zscore"
)

# simulations
sim_cols = [
    "student_id",
    "section",
    "gst_score",
    "gst_score_norm",
    "gst_score_zscore",
    "word_reading_pct",
    "word_reading_pct_norm",
    "word_reading_pct_zscore",
    "comprehension_pct",
    "comprehension_pct_norm",
    "comprehension_pct_zscore",
    "teacher_pre_label_enc",
    "teacher_post_label_enc",
    "source_label_enc",
    "source_label_mapped",
]
df_sim = df[sim_cols].copy()
df_sim.to_csv("data/phil_iri_simulation_ready.csv", index=False)
print(
    f"\n[2.3] Simulation-ready CSV saved: {len(df_sim)} records × {len(df_sim.columns)} features"
)


print("\n[Plots] Generating visualizations...")

# plot 1 before
fig, axes = plt.subplots(1, 3, figsize=(15, 5))
fig.suptitle(
    "Figure 1: Raw Score Distributions (Before Transformation)",
    fontsize=14,
    fontweight="bold",
    color=COLORS["primary"],
    y=1.01,
)

for ax, col, color in zip(
    axes, numeric_cols, [COLORS["primary"], COLORS["secondary"], COLORS["accent"]]
):
    ax.hist(df_raw[col], bins=20, color=color, edgecolor="white", alpha=0.85)
    ax.axvline(
        df_raw[col].mean(),
        color=COLORS["danger"],
        linestyle="--",
        linewidth=1.5,
        label=f"Mean: {df_raw[col].mean():.1f}",
    )
    ax.axvline(
        df_raw[col].median(),
        color="black",
        linestyle=":",
        linewidth=1.5,
        label=f"Median: {df_raw[col].median():.1f}",
    )
    ax.set_title(col.replace("_", " ").title(), fontsize=11)
    ax.set_xlabel("Value")
    ax.set_ylabel("Frequency")
    ax.legend(fontsize=8)

plt.tight_layout()
plt.savefig("data/plot1_before_transformation.png", dpi=150, bbox_inches="tight")
plt.close()
print("  → plot1_before_transformation.png saved")

# plot 2 after
fig, axes = plt.subplots(1, 3, figsize=(15, 5))
fig.suptitle(
    "Figure 2: After Transformation – Normalized Scores & Proficiency Distribution",
    fontsize=14,
    fontweight="bold",
    color=COLORS["primary"],
    y=1.01,
)

# Left: normalized gst
axes[0].hist(
    df["gst_score_norm"],
    bins=20,
    color=COLORS["primary"],
    edgecolor="white",
    alpha=0.85,
)
axes[0].set_title("GST Score (Min-Max Normalized)", fontsize=11)
axes[0].set_xlabel("Normalized Value [0–1]")
axes[0].set_ylabel("Frequency")

# Middle: normalized word reading
axes[1].hist(
    df["word_reading_pct_norm"],
    bins=20,
    color=COLORS["secondary"],
    edgecolor="white",
    alpha=0.85,
)
axes[1].set_title("Word Reading % (Normalized)", fontsize=11)
axes[1].set_xlabel("Normalized Value [0–1]")

# Right: proficiency level distribution (source_label_mapped)
level_counts = (
    df["source_label_mapped"]
    .value_counts()
    .reindex(["Frustration", "Instructional", "Independent"])
)
bar_colors = [COLORS["frustration"], COLORS["instructional"], COLORS["independent"]]
bars = axes[2].bar(
    level_counts.index,
    level_counts.values,
    color=bar_colors,
    edgecolor="white",
    width=0.55,
)
for bar, val in zip(bars, level_counts.values):
    axes[2].text(
        bar.get_x() + bar.get_width() / 2,
        bar.get_height() + 2,
        f"{val}\n({val / len(df) * 100:.1f}%)",
        ha="center",
        va="bottom",
        fontsize=9,
    )
axes[2].set_title("Proficiency Level Distribution\n(source_label_mapped)", fontsize=11)
axes[2].set_ylabel("Count")
axes[2].set_ylim(0, level_counts.max() + 25)

plt.tight_layout()
plt.savefig("data/plot2_after_transformation.png", dpi=150, bbox_inches="tight")
plt.close()
print("  → plot2_after_transformation.png saved")

# heatmap
fig, ax = plt.subplots(figsize=(10, 5))
heatmap_data = agg[
    [
        "avg_gst",
        "avg_word_reading",
        "avg_comprehension",
        "pct_frustration",
        "pct_instructional",
        "pct_independent",
    ]
]
sns.heatmap(
    heatmap_data.T,
    annot=True,
    fmt=".1f",
    cmap="YlOrRd",
    linewidths=0.5,
    ax=ax,
    cbar_kws={"label": "Value"},
)
ax.set_title(
    "Figure 3 (Bonus): Section-Level Aggregated Metrics",
    fontsize=13,
    fontweight="bold",
    color=COLORS["primary"],
)
ax.set_xlabel("Section")
plt.tight_layout()
plt.savefig("data/plot3_section_heatmap.png", dpi=150, bbox_inches="tight")
plt.close()
print("  → plot3_section_heatmap.png saved")
