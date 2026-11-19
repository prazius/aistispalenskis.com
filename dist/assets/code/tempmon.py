#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
import time
import signal
import shutil
import subprocess
import math
from dataclasses import dataclass
from datetime import datetime
from typing import List, Tuple


# ====== CONFIG (grounded, not guessed) ======
CPU_TCTL_INPUT = "/sys/class/hwmon/hwmon2/temp1_input"  # Tctl
GPU_CMD = ["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"]

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(SCRIPT_DIR, "temp_log.csv")  # always same file, overwrite each run


@dataclass
class Sample:
    ts: float
    cpu_c: float
    gpu_c: float


def read_cpu_tctl_c() -> float:
    # temp*_input is millidegrees C
    with open(CPU_TCTL_INPUT, "r", encoding="utf-8") as f:
        raw = f.read().strip()
    return int(raw) / 1000.0


def read_gpu_c() -> float:
    out = subprocess.check_output(GPU_CMD, text=True, stderr=subprocess.DEVNULL, timeout=2).strip()
    first = out.splitlines()[0].strip()
    return float(first)


def percentile(xs: List[float], p: float) -> float:
    """p in [0,100]. Simple linear interpolation percentile."""
    if not xs:
        return float("nan")
    ys = sorted(xs)
    if len(ys) == 1:
        return ys[0]
    k = (len(ys) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(ys) - 1)
    if f == c:
        return ys[f]
    d = k - f
    return ys[f] * (1.0 - d) + ys[c] * d


def time_in_condition(samples: List[Sample], cond) -> float:
    """Sum duration where cond(sample) is True. Returns seconds."""
    if len(samples) < 2:
        return 0.0
    total = 0.0
    for i in range(len(samples) - 1):
        s0 = samples[i]
        s1 = samples[i + 1]
        dt = max(0.0, s1.ts - s0.ts)
        if cond(s0):
            total += dt
    return total


def peak_event_stats(samples: List[Sample], value_getter, threshold: float) -> Tuple[int, float]:
    """
    Returns (event_count, longest_event_seconds) for runs where value >= threshold.
    Event definition: contiguous time segments (based on sample-to-next-sample dt).
    """
    if len(samples) < 2 or threshold != threshold:
        return 0, 0.0

    in_event = False
    cur = 0.0
    longest = 0.0
    count = 0

    for i in range(len(samples) - 1):
        s0 = samples[i]
        s1 = samples[i + 1]
        dt = max(0.0, s1.ts - s0.ts)
        v0 = value_getter(s0)

        hot = (v0 == v0) and (v0 >= threshold)
        if hot:
            if not in_event:
                in_event = True
                count += 1
                cur = 0.0
            cur += dt
            if cur > longest:
                longest = cur
        else:
            in_event = False
            cur = 0.0

    return count, longest


def median_first_second_half(values: List[float]) -> Tuple[float, float]:
    if not values:
        return float("nan"), float("nan")
    mid = len(values) // 2
    first = values[:mid] if mid > 0 else values
    second = values[mid:] if mid > 0 else values
    return percentile(first, 50), percentile(second, 50)


def sparkline_plot(values: List[float], width: int = 80, min_height: int = 10, tick_step: float = 10.0) -> str:
    if not values:
        return "(no data)"
    if width < 2:
        width = 2

    n = len(values)
    if n == 1:
        sampled = [values[0]] * width
    else:
        sampled = []
        for x in range(width):
            t = x * (n - 1) / (width - 1)
            i = int(t)
            j = min(i + 1, n - 1)
            frac = t - i
            v = values[i] * (1.0 - frac) + values[j] * frac
            sampled.append(v)

    vmin = min(sampled)
    vmax = max(sampled)
    if vmax == vmin:
        vmax = vmin + 1e-6

    tick_min = math.floor(vmin / tick_step) * tick_step
    tick_max = math.ceil(vmax / tick_step) * tick_step
    if tick_max == tick_min:
        tick_max = tick_min + tick_step

    height = max(min_height, int((tick_max - tick_min) / tick_step) + 1)

    def value_to_row(v: float) -> int:
        ratio = (v - tick_min) / (tick_max - tick_min)
        y = int(round(ratio * (height - 1)))
        return (height - 1) - y

    grid = [[" " for _ in range(width)] for _ in range(height)]
    prev_row = None
    for x, v in enumerate(sampled):
        row = value_to_row(v)
        if prev_row is not None and prev_row != row:
            step = 1 if row > prev_row else -1
            for r in range(prev_row + step, row, step):
                grid[r][x] = "|"
        grid[row][x] = "•"
        prev_row = row

    label_width = len(f"{tick_max:>4.0f}°C")
    tick_rows = {}
    t = tick_min
    while t <= tick_max + 1e-9:
        tick_rows[value_to_row(t)] = f"{t:>4.0f}°C"
        t += tick_step

    lines = []
    for r in range(height):
        label = tick_rows.get(r, " " * label_width)
        lines.append(f"{label} | {''.join(grid[r])}")

    return "\n".join(lines)


def braille_plot(values: List[float], width: int = 80, height: int = 18, tick_step: float = 10.0) -> str:
    if not values:
        return "(no data)"
    if width < 2:
        width = 2
    if height < 1:
        height = 1
    if tick_step <= 0:
        tick_step = 1.0

    n = len(values)
    px_width = width * 2
    px_height = height * 4

    def is_valid(v: float) -> bool:
        return math.isfinite(v)

    if n == 1:
        sampled = [values[0]] * px_width
    else:
        sampled = []
        for x in range(px_width):
            t = x * (n - 1) / (px_width - 1)
            i = int(t)
            j = min(i + 1, n - 1)
            frac = t - i
            vi = values[i]
            vj = values[j]
            if not is_valid(vi) or not is_valid(vj):
                v = float("nan")
            else:
                v = vi * (1.0 - frac) + vj * frac
            sampled.append(v)

    valid = [v for v in sampled if is_valid(v)]
    if not valid:
        return "(no data)"

    vmin = min(valid)
    vmax = max(valid)
    if vmax == vmin:
        vmax = vmin + 1e-6

    tick_min = math.floor(vmin / tick_step) * tick_step
    tick_max = math.ceil(vmax / tick_step) * tick_step
    if tick_max == tick_min:
        tick_max = tick_min + tick_step

    def value_to_px_row(v: float) -> int:
        ratio = (v - tick_min) / (tick_max - tick_min)
        y = int(round(ratio * (px_height - 1)))
        y = max(0, min(px_height - 1, y))
        return (px_height - 1) - y

    pixels = [bytearray(px_width) for _ in range(px_height)]
    prev_row = None
    for x, v in enumerate(sampled):
        if not is_valid(v):
            prev_row = None
            continue
        row = value_to_px_row(v)
        if prev_row is not None:
            step = 1 if row > prev_row else -1
            for r in range(prev_row, row + step, step):
                pixels[r][x] = 1
        else:
            pixels[row][x] = 1
        prev_row = row

    braille_bits = [
        [0x01, 0x02, 0x04, 0x40],  # dx = 0, dy = 0..3
        [0x08, 0x10, 0x20, 0x80],  # dx = 1, dy = 0..3
    ]

    label_width = len(f"{tick_max:>4.0f}°C")
    tick_rows = {}
    t = tick_min
    while t <= tick_max + 1e-9:
        px_row = value_to_px_row(t)
        cy = px_row // 4
        tick_rows[cy] = f"{t:>4.0f}°C"
        t += tick_step

    lines = []
    for cy in range(height):
        row_chars = []
        for cx in range(width):
            mask = 0
            base_x = cx * 2
            base_y = cy * 4
            for dy in range(4):
                py = base_y + dy
                for dx in range(2):
                    px = base_x + dx
                    if pixels[py][px]:
                        mask |= braille_bits[dx][dy]
            row_chars.append(chr(0x2800 + mask))
        label = tick_rows.get(cy, " " * label_width)
        lines.append(f"{label} | {''.join(row_chars)}")

    return "\n".join(lines)



def clear_screen() -> None:
    # ANSI: clear + home
    sys.stdout.write("\033[2J\033[H")
    sys.stdout.flush()


def move_cursor_home() -> None:
    sys.stdout.write("\033[H")
    sys.stdout.flush()


def main() -> int:
    interval_s = 10.0
    if len(sys.argv) >= 2:
        try:
            interval_s = float(sys.argv[1])
            if interval_s <= 0:
                raise ValueError
        except ValueError:
            print("Usage: ./tempmon.py [interval_seconds]", file=sys.stderr)
            return 2

    if not os.path.isfile(CPU_TCTL_INPUT):
        print(f"CPU sensor file not found: {CPU_TCTL_INPUT}", file=sys.stderr)
        print("Your CPU is either fine or is actively hiding evidence.", file=sys.stderr)
        return 1

    if shutil.which("nvidia-smi") is None:
        print("nvidia-smi not found in PATH (needed for GPU temp).", file=sys.stderr)
        return 1

    samples: List[Sample] = []

    # overwrite log file
    with open(LOG_PATH, "w", encoding="utf-8") as f:
        f.write("iso_time,epoch,cpu_c,gpu_c\n")

    stop = False

    def _handle_sigint(signum, frame):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, _handle_sigint)

    clear_screen()
    print("Temp monitor (Ctrl-C for summary)")
    print(f"Logging to: {LOG_PATH}")
    print(f"Update rate: {interval_s:.2f}s")
    print("")
    # We’ll overwrite these two lines each refresh:
    print("CPU (Tctl):")
    print("GPU:")

    # Main loop
    while not stop:
        now = time.time()
        iso = datetime.fromtimestamp(now).isoformat(timespec="seconds")

        try:
            cpu = read_cpu_tctl_c()
        except Exception as e:
            cpu = float("nan")

        try:
            gpu = read_gpu_c()
        except Exception:
            gpu = float("nan")

        samples.append(Sample(ts=now, cpu_c=cpu, gpu_c=gpu))

        with open(LOG_PATH, "a", encoding="utf-8") as f:
            cpu_s = "" if cpu != cpu else f"{cpu:.2f}"
            gpu_s = "" if gpu != gpu else f"{gpu:.2f}"
            f.write(f"{iso},{now:.0f},{cpu_s},{gpu_s}\n")

        # Update the display in-place
        move_cursor_home()
        print("Temp monitor (Ctrl-C for summary)")
        print(f"Logging to: {LOG_PATH}")
        print(f"Update rate: {interval_s:.2f}s")
        print("")
        cpu_txt = "n/a" if cpu != cpu else f"{cpu:.1f}°C"
        gpu_txt = "n/a" if gpu != gpu else f"{gpu:.1f}°C"
        print(f"CPU (Tctl): {cpu_txt}   @ {iso}")
        print(f"GPU:        {gpu_txt}")

        # Sleep in small chunks so Ctrl-C feels responsive
        remaining = interval_s
        while remaining > 0 and not stop:
            chunk = 0.2 if remaining > 0.2 else remaining
            time.sleep(chunk)
            remaining -= chunk

    # Summary on exit
    print("\n— Summary —")

    # Build clean numeric series
    cpu_vals = [s.cpu_c for s in samples if s.cpu_c == s.cpu_c]
    gpu_vals = [s.gpu_c for s in samples if s.gpu_c == s.gpu_c]

    # Run metadata
    if len(samples) >= 2:
        run_s = samples[-1].ts - samples[0].ts
    else:
        run_s = 0.0
    print(f"Run length: {run_s/60:.1f} min   Samples: {len(samples)}")

    print("\nBraille plots (full run)")
    print("CPU:")
    print(braille_plot(cpu_vals, width=50, height=6, tick_step=10.0))
    print("GPU:")
    print(braille_plot(gpu_vals, width=50, height=6, tick_step=5.0))

    SAFETY_C = 88.0

    def print_sensor_summary(name: str, getter, vals: List[float]) -> Tuple[float, float]:
        if not vals:
            print(f"\n{name}\n  no data")
            return float("nan"), float("nan")

        p50 = percentile(vals, 50)
        p90 = percentile(vals, 90)
        p95 = percentile(vals, 95)
        p99 = percentile(vals, 99)
        mx = max(vals)

        peak_time_s = time_in_condition(samples, lambda s: (getter(s) == getter(s)) and (getter(s) >= p95))
        safety_time_s = time_in_condition(samples, lambda s: (getter(s) == getter(s)) and (getter(s) >= SAFETY_C))
        peak_events, peak_longest_s = peak_event_stats(samples, getter, p95)

        # Peak avg temp (only during peak regime)
        peak_temps = [getter(s) for s in samples if (getter(s) == getter(s)) and (getter(s) >= p95)]
        peak_avg = (sum(peak_temps) / len(peak_temps)) if peak_temps else float("nan")

        first_med, second_med = median_first_second_half(vals)
        drift = second_med - first_med if (first_med == first_med and second_med == second_med) else float("nan")

        peak_pct = (peak_time_s / run_s * 100.0) if run_s > 0 else 0.0
        safety_pct = (safety_time_s / run_s * 100.0) if run_s > 0 else 0.0

        print(f"\n{name}")
        print(f"  Typical (p50):        {p50:.1f}°C")
        print(f"  Working (p90–p95):    {p90:.1f}–{p95:.1f}°C")
        print(f"  Peak regime (≥ p95):  ≥ {p95:.1f}°C")
        print(f"  Extreme (p99):        {p99:.1f}°C")
        print(f"  Max:                 {mx:.1f}°C")
        print("")
        print(f"  Time in peak regime:  {peak_time_s:.0f}s ({peak_pct:.1f}%)")
        print(f"  Peak events:          {peak_events}")
        print(f"  Longest peak hold:    {peak_longest_s:.0f}s")
        if peak_avg == peak_avg:
            print(f"  Peak avg temp:        {peak_avg:.1f}°C")
        else:
            print(f"  Peak avg temp:        n/a")
        print("")
        print(f"  Safety ≥ {SAFETY_C:.0f}°C:        {safety_time_s:.0f}s ({safety_pct:.2f}%)")
        if drift == drift:
            print(f"  Drift (2nd−1st med):  {drift:+.1f}°C")
        else:
            print(f"  Drift (2nd−1st med):  n/a")

        return p95, p99

    cpu_p95, _ = print_sensor_summary("CPU (Tctl)", lambda s: s.cpu_c, cpu_vals)
    gpu_p95, _ = print_sensor_summary("GPU", lambda s: s.gpu_c, gpu_vals)

    # Peak overlap time (both in their own peak regime)
    if cpu_p95 == cpu_p95 and gpu_p95 == gpu_p95:
        overlap_s = time_in_condition(
            samples,
            lambda s: (s.cpu_c == s.cpu_c and s.gpu_c == s.gpu_c and s.cpu_c >= cpu_p95 and s.gpu_c >= gpu_p95),
        )
        overlap_pct = (overlap_s / run_s * 100.0) if run_s > 0 else 0.0
        print("\nOverlap")
        print(f"  CPU/GPU peak overlap: {overlap_s:.0f}s ({overlap_pct:.2f}%)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
