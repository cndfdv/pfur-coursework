"""Run the supplied offline lab and collect reproducible DSP measurements."""

import argparse
import ast
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import yaml
from playwright.sync_api import expect, sync_playwright
from spectrum_figures import alias_figure, filter_figure, harmonic_figure, receiver_spectrum

PROJECT = Path(__file__).resolve().parents[1]
KIT = PROJECT.parent / "Итоговая_работа_обработка_сигналов"
PREFIX = "00001110"
PAYLOAD = "11010011"
FRAME = PREFIX + PAYLOAD
SEED = 60307
DEFAULT_VARIANT = 8
BLUE, RED, GREEN = "#245ba6", "#bd4d35", "#007b72"


def decode(signal, bit_size=160):
    """Align the bit grid and identify the frame by its known prefix."""
    indices = np.arange(len(signal))[None, :] + np.arange(bit_size)[:, None]
    grids = signal[indices % len(signal)].reshape(bit_size, 16, bit_size)
    # Within-bit variance is smallest when windows fit the level plateaus.
    phase = int(grids.var(axis=2).mean(axis=1).argmin())
    quarter = bit_size // 4
    levels = grids[phase, :, quarter:-quarter].mean(axis=1)
    midpoint = float((np.median(np.sort(levels)[:6]) + np.median(np.sort(levels)[-6:])) / 2)
    candidates = []
    for bit_index in range(16):
        ordered = np.roll(levels, -bit_index)
        hard = "".join(str(int(v > midpoint)) for v in ordered)
        if hard.startswith(PREFIX) and hard[8] == hard[-1] == "1" and "000" not in hard[8:]:
            candidates.append((bit_index, ordered))
    if len(candidates) != 1:
        raise ValueError(f"Expected exactly one valid frame, found {len(candidates)}")
    bit_index, ordered = candidates[0]
    low = float(ordered[[0, 1, 2, 3, 7]].mean())
    high = float(ordered[4:7].mean())
    threshold = (low + high) / 2
    word = "".join(str(int(v > threshold)) for v in ordered)
    if not word.startswith(PREFIX) or word[8] != "1" or word[-1] != "1" or "000" in word[8:]:
        raise ValueError("Invalid frame after estimating the threshold from the prefix")
    return {
        "start": phase + bit_index * bit_size,
        "low": low,
        "high": high,
        "threshold": threshold,
        "levels": ordered.tolist(),
        "bits": word[8:],
    }


def run_lab(page, **values):
    for control, value in values.items():
        field = page.locator(f"#{control}")
        if isinstance(value, bool):
            field.set_checked(value)
        elif control == "shape":
            field.select_option(value)
        else:
            field.fill(str(value))
    page.locator("#run").click()
    expect(page.locator("#msg")).to_have_text("Эксперимент выполнен.")
    return page.evaluate(
        """() => ({
            ...last, before: fftPower(last.raw), after: fftPower(last.out),
            delay: (taps(last.fs, +$('cutoff').value, +$('width').value).length - 1) / 2
        })"""
    )


def capture(page, figure, selector):
    page.locator(selector).screenshot(path=figure)


def spectrum_levels(result, *frequencies):
    bins = [round(f * 2048 / result["fs"]) for f in frequencies]
    return [[result["before"][i], result["after"][i]] for i in bins]


def experiment_a(page, assets):
    clean = {}
    for shape in ["cos", "square", "triangle"]:
        clean[shape] = run_lab(page, shape=shape, amp=0, noise=0, filter=False)
        if shape != "cos":
            capture(page, assets / f"a-{shape}.png", "section:has(> canvas#spec)")
    harmonic_figure(clean, assets / "a-harmonics.png")
    rows = []
    for cutoff in [500, 2000, 6500]:
        result = run_lab(page, shape="cos", amp=0.7, noise=0.15, filter=True, cutoff=cutoff)
        rows.append([cutoff, *spectrum_levels(result, 1000, 5000)])
        if cutoff == 2000:
            filter_figure(result, assets / "a-filter.png")
    alias = run_lab(page, cutoff=2000, f1=31000)
    restored = run_lab(page, f1=5000)
    alias_figure(restored, alias, assets / "a-alias.png")
    assert rows[1][1][0] - rows[1][1][1] <= 3
    assert rows[1][2][0] - rows[1][2][1] >= 20
    assert round(alias["before"][64], 1) == 4.6
    assert spectrum_levels(restored, 1000, 5000) == rows[1][1:]
    return {"rows": rows, "alias": spectrum_levels(alias, 1000)[0]}


def save_plot(fig, path):
    fig.savefig(path, dpi=220, bbox_inches="tight", pad_inches=0.07)
    plt.close(fig)


def visible_bit_interval(run):
    high = np.asarray(run["out"]) >= 0.5
    transitions = (np.flatnonzero(high[1:] != high[:-1]) + 1) / 8
    target_edges = np.array([80, 140]) + run["delay"] / 8
    rise, fall = [
        float(transitions[np.abs(transitions - target).argmin()]) for target in target_edges
    ]
    assert abs((fall - rise) / 3 - 20) < 0.5
    return rise, fall


def time_plot_b(runs, edges, figure):
    time = np.arange(2560) / 8
    clean = np.repeat([int(bit) for bit in FRAME], 160)
    fig, (full, detail) = plt.subplots(2, 1, figsize=(7.1, 3.65), layout="constrained")
    full.plot(time, runs[250]["raw"], color=BLUE, alpha=0.28, lw=0.6, label="До фильтра")
    full.step(time, clean, where="post", color=GREEN, lw=1.15, label="Исходный NRZ")
    full.plot(time, runs[250]["out"], color=RED, lw=1.55, label="Срез 250 Гц")
    for start, label, end in [(0, "Пауза", 80), (80, "Маркер", 160), (160, "Полезные биты", 320)]:
        full.axvspan(start, end, color=BLUE, alpha=0.045 if start != 80 else 0.1)
        full.text((start + end) / 2, 1.76, label, ha="center", color="#17243a")
    full.annotate(
        "", (edges[0], 1.36), (edges[1], 1.36), arrowprops={"arrowstyle": "<->", "color": RED}
    )
    full.text(np.mean(edges), 1.41, "3 бита ≈ 60 мс", color=RED, ha="center", fontsize=8)
    full.scatter(edges, [0.5, 0.5], color=RED, s=12, zorder=5)
    full.set(xlim=(0, 320), ylim=(-0.95, 2.15), ylabel="Амплитуда", xticks=np.arange(0, 321, 40))
    full.legend(loc="lower right", ncol=3, fontsize=8, framealpha=0.95)
    detail.plot(time, runs[250]["out"], color=RED, lw=1.6, label="250 Гц")
    detail.plot(time, runs[80]["out"], color=BLUE, lw=1.3, ls="--", label="80 Гц")
    detail.axvline(80, color=GREEN, ls="--", lw=1, label="Входной фронт")
    for y in (0.1, 0.9):
        detail.axhline(y, color="#8894a0", ls=":", lw=0.75)
    detail.set(xlim=(76, 97), ylim=(-0.18, 1.28), ylabel="Амплитуда", xlabel="Время, мс")
    detail.legend(loc="lower right", ncol=3, fontsize=8)
    for axis in (full, detail):
        axis.spines[["right", "top"]].set_visible(False)
        axis.grid(alpha=0.18)
    save_plot(fig, figure)


def rise_time(page, cutoff):
    # The noiseless rising step isolates the filter response from the random noise.
    response = page.evaluate(
        "(fc) => fir(synth('tx').raw.map((_, i) => Number(i >= 640 && i < 1120)), "
        "taps(8000, fc, 250)).slice(640, 760)",
        cutoff,
    )
    time10, time50, time90 = [
        80 + next(i for i, value in enumerate(response) if value >= level) / 8
        for level in (0.1, 0.5, 0.9)
    ]
    return {"rise": time90 - time10, "cross": time50}


def validate_export(folder):
    data = json.loads((folder / "RX_peer.json").read_text())
    assert set(data) == {"format", "sample_rate", "samples_per_bit", "samples"}
    assert data["format"] == "last-signal-rx-v1"
    assert (data["sample_rate"], data["samples_per_bit"], len(data["samples"])) == (8000, 160, 2560)
    flow = yaml.safe_load((folder / "RX_peer.grc").read_text())
    source = next(block for block in flow["blocks"] if block["name"] == "received_samples")
    assert ast.literal_eval(source["parameters"]["vector"]) == data["samples"]


def experiment_b(page, assets, exchange):
    page.locator("#mode").select_option("tx")
    runs = {fc: run_lab(page, bits=PAYLOAD, cutoff=fc) for fc in (250, 80)}
    edges = visible_bit_interval(runs[250])
    time_plot_b(runs, edges, assets / "b-frame.png")
    timing = {fc: rise_time(page, fc) for fc in runs}
    assert timing[80]["rise"] > timing[250]["rise"]
    assert runs[80]["delay"] == runs[250]["delay"] == 53
    run_lab(page, cutoff=250)
    page.locator("#make").click()
    expect(page.locator("#msg")).to_contain_text("Снимок готов")
    for ext in ("json", "grc"):
        with page.expect_download() as downloaded:
            page.locator(f"#dl-{ext}").click()
        downloaded.value.save_as(exchange / f"RX_peer.{ext}")
    validate_export(exchange)
    page.locator("#mode").select_option("rx")
    page.locator("#rxfile").set_input_files(exchange / "RX_peer.json")
    expect(page.locator("#rx-name")).to_have_text("RX_peer.json")
    loopback = decode(np.array(run_lab(page, cutoff=250)["out"]))
    errors = sum(received != sent for received, sent in zip(loopback["bits"], PAYLOAD))
    assert errors == 0
    return {"timing": timing, "edges": edges, "shift": SEED % 2560, "errors": errors}


def time_plot_c(run, decoded, figure):
    raw, filtered = np.asarray(run["raw"]), np.asarray(run["out"])
    start = decoded["start"]
    time = np.arange(len(raw)) / 8
    fig, axis = plt.subplots(figsize=(7.1, 2.1), layout="constrained")
    axis.axvspan(80, 160, color=BLUE, alpha=0.075)
    axis.axvspan(160, 320, color=GREEN, alpha=0.055)
    for midpoint, name in [(40, "Синхропауза"), (120, "Маркер"), (240, "Полезные биты")]:
        axis.text(midpoint, 2.35, name, ha="center", color="#17243a", fontsize=9, weight="bold")
    axis.plot(
        time,
        np.roll(raw, run["delay"] - start),
        color=BLUE,
        alpha=0.28,
        lw=0.6,
        label="До ФНЧ (сдвиг на задержку)",
    )
    axis.plot(time, np.roll(filtered, -start), color=RED, lw=1.45, label="После ФНЧ 250 Гц")
    axis.axhline(decoded["threshold"], ls="--", color=GREEN, lw=1.05)
    axis.scatter(
        np.arange(16) * 20 + 10,
        decoded["levels"],
        color=GREEN,
        zorder=4,
        s=12,
        label="Средние в серединах битов",
    )
    for i, bit in enumerate(PREFIX + decoded["bits"]):
        axis.text(
            i * 20 + 10,
            1.89,
            bit,
            ha="center",
            va="center",
            color="#17243a",
            bbox={"facecolor": "white", "edgecolor": "none", "pad": 1},
        )
        axis.axvline(i * 20, color="#d5dde6", lw=0.65, zorder=0)
    axis.set(
        xlim=(0, 320), ylim=(-1.12, 2.65), xlabel="Время от начала кадра, мс", ylabel="Амплитуда"
    )
    axis.legend(loc="lower right", ncol=3, fontsize=7.5)
    axis.spines[["right", "top"]].set_visible(False)
    save_plot(fig, figure)


def experiment_c(page, kit, assets, variant):
    answers = {}
    chosen = f"RX_{variant:02}"
    for source in sorted((kit / "Сигналы").glob("RX_*.json")):
        page.locator("#rxfile").set_input_files(source)
        expect(page.locator("#rx-name")).to_have_text(source.name)
        run = run_lab(page, cutoff=250)
        filtered = np.asarray(run["out"])
        assert np.isfinite(filtered).all()
        primary = decode(filtered)
        # A change in the capture start must preserve the recovered message.
        offset = 197
        moved = decode(np.roll(filtered, offset))
        assert moved["bits"] == primary["bits"]
        assert moved["start"] == (primary["start"] + offset) % len(filtered)
        if source.stem == chosen:
            alternate = run_lab(page, cutoff=80)
            second = decode(np.array(alternate["out"]))
            assert primary["bits"] == second["bits"]
            peak_bin = int(np.argmax(run["before"][128:]) + 128)
            frequency = peak_bin * run["fs"] / 2048
            for result, settings in [(run, primary), (alternate, second)]:
                settings["spectrum"] = spectrum_levels(result, frequency)[0]
            primary.update(frequency=frequency, alternate=second, delay=run["delay"])
            assert run["delay"] == alternate["delay"] == 53
            receiver_spectrum(run, alternate, frequency, assets / "c-spectrum.png")
            time_plot_c(run, primary, assets / "c-frame.png")
        answers[source.stem] = primary
    assert len(answers) == 8
    return answers


def solve(kit, assets, exchange, variant):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        context = browser.new_context(
            offline=True, viewport={"width": 1500, "height": 1050}, device_scale_factor=2
        )
        # Reproduce one ordinary random export by fixing the random seed for this run.
        context.add_init_script(f"crypto.getRandomValues = a => {{ a[0] = {SEED}; return a; }};")
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto((kit / "Автономная_лаборатория.html").as_uri())
        expect(page.locator("#msg")).to_have_text("Эксперимент выполнен.")
        result = {
            "a": experiment_a(page, assets),
            "b": experiment_b(page, assets, exchange),
            "c": experiment_c(page, kit, assets, variant),
        }
        assert not errors, errors
        browser.close()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit", type=Path, default=KIT)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--exchange", type=Path, default=PROJECT / "обмен")
    parser.add_argument("--variant", type=int, choices=range(1, 9), default=DEFAULT_VARIANT)
    args = parser.parse_args()
    args.assets.mkdir(parents=True, exist_ok=True)
    args.exchange.mkdir(parents=True, exist_ok=True)
    measurements = solve(args.kit.resolve(), args.assets, args.exchange, args.variant)
    (args.assets / "measurements.json").write_text(json.dumps(measurements, indent=2) + "\n")
    print("A:", measurements["a"])
    print("B:", measurements["b"])
    for name, result in measurements["c"].items():
        print(f"{name} {result['bits']} 0x{int(result['bits'], 2):02X}")
