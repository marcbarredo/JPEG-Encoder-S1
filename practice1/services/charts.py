"""
P2 exercise 3: the Codec Wars chart.

Three measures with different units (seconds, bytes, VMAF score), so three
small panels side by side instead of one chart with several y-axes.
Every codec keeps the same color in all panels, and every bar carries its
value, so the chart can also be read without telling colors apart.
"""

import matplotlib

matplotlib.use("Agg")   # no screen inside Docker: draw straight to a PNG
import matplotlib.pyplot as plt  # noqa: E402

# Fixed color per codec (validated categorical palette, colorblind safe)
CODEC_COLORS = {
    "VP8": "#257de0",
    "VP9": "#f47230",
    "H.265": "#00b894",
    "AV1": "#6a4ce2",
}
TEXT = "#191919"
MUTED = "#666666"
GRID = "#e5e5e5"


def codec_wars_chart(table, bitrate_kbps, output_path):
    """Draw encoding time, file size and VMAF per codec into a PNG."""
    codecs = [row["codec"] for row in table]
    colors = [CODEC_COLORS.get(c, MUTED) for c in codecs]
    # (title, values, label format, fixed y-axis top or None = automatic)
    panels = [
        ("Encoding time (s)", [row["encode_seconds"] for row in table], "{:.1f}", None),
        ("File size (MB)", [row["size_bytes"] / 1e6 for row in table], "{:.2f}", None),
        ("VMAF (0-100, higher = better)", [row["vmaf"] for row in table], "{:.1f}", 105),
    ]

    fig, axes = plt.subplots(1, 3, figsize=(12, 4), dpi=150)
    fig.suptitle(f"Codec Wars: every codec at {bitrate_kbps} kb/s",
                 color=TEXT, fontsize=13, fontweight="bold")

    for ax, (title, values, fmt, top) in zip(axes, panels):
        bars = ax.bar(codecs, values, color=colors, width=0.6,
                      edgecolor="white", linewidth=2)
        ax.set_title(title, color=TEXT, fontsize=10)
        ax.bar_label(bars, labels=[fmt.format(v) for v in values],
                     padding=3, color=TEXT, fontsize=9)
        ax.set_ylim(0, top or max(max(values) * 1.18, 1))
        ax.tick_params(colors=MUTED, labelsize=9)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(MUTED)

    fig.tight_layout()
    fig.savefig(output_path, facecolor="white")
    plt.close(fig)
