"""Draw report figures directly from the offline lab measurements."""

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FixedLocator

INK = "#17243a"
BLUE = "#245ba6"
ORANGE = "#bd4d35"
TEAL = "#007b72"
GRID = "#dce4ec"
FFT_SIZE = 2048


def _figure(height, *args, **kwargs):
    return plt.subplots(
        *args, figsize=(7.1, height), layout="constrained", facecolor="white", **kwargs
    )


def _axis(ax, *, xlim, ylim, xlabel=None, ylabel=None, xticks=None, yticks=None):
    ax.set(xlim=xlim, ylim=ylim, xlabel=xlabel or "", ylabel=ylabel or "")
    ax.xaxis.label.set(size=9, color=INK)
    ax.yaxis.label.set(size=9, color=INK)
    if xticks is not None:
        ax.xaxis.set_major_locator(FixedLocator(xticks))
    if yticks is not None:
        ax.yaxis.set_major_locator(FixedLocator(yticks))
    ax.tick_params(axis="both", colors=INK, labelsize=8, length=2.5, width=0.6)
    ax.set_axisbelow(True)
    ax.grid(color=GRID, linewidth=0.55)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["bottom", "left"]].set(color="#8795a7", linewidth=0.6)


def _plot_spectrum(ax, run, series, color, *, unit=1000, label=None, alpha=1, lw=0.9):
    frequency = np.arange(len(run[series])) * run["fs"] / FFT_SIZE / unit
    ax.plot(frequency, run[series], color=color, label=label, alpha=alpha, lw=lw)


def _peak(ax, run, frequency, label, offset, *, unit=1000, color=INK):
    index = round(frequency * FFT_SIZE / run["fs"])
    xy = frequency / unit, run["before"][index]
    ax.scatter(*xy, s=12, color=color, linewidths=0, zorder=4)
    ax.annotate(
        label,
        xy,
        xytext=offset,
        textcoords="offset points",
        fontsize=8,
        color=color,
        ha="left" if offset[0] >= 0 else "right",
        va="top",
        arrowprops={"arrowstyle": "-", "color": color, "lw": 0.65},
    )


def _legend(ax, columns):
    ax.legend(
        loc="lower left",
        bbox_to_anchor=(0, 1),
        ncols=columns,
        borderaxespad=0,
        frameon=False,
        fontsize=8,
        labelcolor=INK,
        handlelength=1.6,
        columnspacing=1.3,
    )


def _save(fig, path):
    try:
        fig.savefig(path, dpi=220, facecolor="white")
    finally:
        plt.close(fig)


def harmonic_figure(clean, path):
    """Compare the clean cosine, square wave and triangle spectra."""
    fig, axes = _figure(3.2, 3, 1, sharex=True, sharey=True)
    for ax, (shape, label, color) in zip(
        axes,
        [("cos", "Косинус", BLUE), ("square", "Меандр", ORANGE), ("triangle", "Треугольник", TEAL)],
    ):
        _axis(ax, xlim=(0, 12), ylim=(-65, 12), xticks=range(13), yticks=[-60, -30, 0])
        _plot_spectrum(ax, clean[shape], "before", color)
        ax.text(
            0.98,
            0.78,
            label,
            transform=ax.transAxes,
            ha="right",
            fontsize=9,
            fontweight="bold",
            color=color,
        )
    axes[-1].set_xlabel("Частота, кГц", fontsize=9, color=INK)
    fig.supylabel("Уровень, дБ", fontsize=9, color=INK)
    _save(fig, path)


def filter_figure(normal, path):
    """Show the time and frequency effects of the 2 kHz low-pass filter."""
    fig, (time_ax, spectrum_ax) = _figure(2.05, 1, 2)
    raw = np.asarray(normal["raw"])
    aligned = np.roll(normal["out"], -round(normal["delay"]))
    time = np.arange(len(raw)) * 1000 / normal["fs"]
    left, right = 0, 4
    displayed = (time >= left) & (time <= right)
    amplitude = max(np.abs(raw[displayed]).max(), np.abs(aligned[displayed]).max())
    _axis(
        time_ax,
        xlim=(left, right),
        ylim=(-1.08 * amplitude, 1.08 * amplitude),
        xlabel="Время, мс",
        ylabel="Амплитуда",
        xticks=range(5),
        yticks=[-1, 0, 1],
    )
    time_ax.plot(time[displayed], raw[displayed], color=ORANGE, lw=0.9, label="До фильтра")
    time_ax.plot(
        time[displayed], aligned[displayed], color=BLUE, lw=1.2, label="После, без задержки"
    )
    _legend(time_ax, 2)

    _axis(
        spectrum_ax,
        xlim=(0, 8),
        ylim=(-95, 10),
        xlabel="Частота, кГц",
        ylabel="Уровень, дБ",
        xticks=[0, 2, 4, 6, 8],
        yticks=[-80, -60, -40, -20, 0],
    )
    _plot_spectrum(spectrum_ax, normal, "after", BLUE, lw=1.05)
    _plot_spectrum(spectrum_ax, normal, "before", ORANGE, alpha=0.85, lw=0.8)
    spectrum_ax.axvline(2, color="#8795a7", linestyle="--", lw=0.8)
    spectrum_ax.text(2.14, -31, "Срез 2 кГц", color=INK, fontsize=8)
    _peak(spectrum_ax, normal, 1000, "1 кГц", (11, -11))
    _peak(spectrum_ax, normal, 5000, "5 кГц", (10, -5))
    _save(fig, path)


def alias_figure(normal, alias, path):
    """Expose the overlap of the sampled 31 kHz interference with the useful tone."""
    fig, axes = _figure(1.75, 1, 2, sharey=True)
    for ax, run, title, color in zip(
        axes, [normal, alias], ["Помеха 5 кГц", "Помеха 31 кГц"], [BLUE, ORANGE]
    ):
        _axis(
            ax,
            xlim=(0, 8),
            ylim=(-59, 12),
            xlabel="Частота, кГц",
            xticks=[0, 2, 4, 6, 8],
            yticks=[-50, -25, 0],
        )
        ax.set_title(title, fontsize=9, color=INK)
        _plot_spectrum(ax, run, "before", color)
    axes[0].set_ylabel("Уровень, дБ", fontsize=9, color=INK)
    _peak(axes[0], normal, 1000, "1 кГц", (12, -9))
    _peak(axes[0], normal, 5000, "5 кГц", (12, -6))
    _peak(axes[1], alias, 1000, "1 кГц · наложение", (14, -12))
    _save(fig, path)


def receiver_spectrum(normal, alternate, frequency, path):
    """Show the receiver interference peak and both measured filter outputs."""
    fig, ax = _figure(1.85)
    _axis(
        ax,
        xlim=(0, normal["fs"] / 2),
        ylim=(-103, 10),
        xlabel="Частота, Гц",
        ylabel="Уровень, дБ",
        yticks=[-100, -75, -50, -25, 0],
    )
    _plot_spectrum(ax, normal, "before", ORANGE, unit=1, label="До фильтра", alpha=0.88)
    _plot_spectrum(ax, normal, "after", BLUE, unit=1, label="Срез 250 Гц")
    _plot_spectrum(ax, alternate, "after", TEAL, unit=1, label="Срез 80 Гц")
    frequency_label = f"{frequency:.1f}".rstrip("0").rstrip(".").replace(".", ",")
    dx = -18 if frequency > normal["fs"] * 0.34 else 18
    _peak(ax, normal, frequency, f"Помеха · {frequency_label} Гц", (dx, -5), unit=1)
    _legend(ax, 3)
    _save(fig, path)
