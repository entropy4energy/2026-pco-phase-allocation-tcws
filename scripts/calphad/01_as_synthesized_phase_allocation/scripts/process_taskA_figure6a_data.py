#!/usr/bin/env python3

from __future__ import annotations

import argparse
import csv
import math
import struct
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple


def _read_cfb_workbook_stream(path: Path) -> bytes:
    """Extract the Workbook stream from an OLE Compound File .xls workbook."""
    data = path.read_bytes()
    if data[:8] != b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise ValueError(f"{path} is not a legacy OLE .xls file.")

    header = data[:512]
    sector_size = 1 << struct.unpack_from("<H", header, 30)[0]
    first_dir_sector = struct.unpack_from("<I", header, 48)[0]
    n_fat_sectors = struct.unpack_from("<I", header, 44)[0]
    difat = list(struct.unpack_from("<109I", header, 76))
    fat_sector_ids = [sid for sid in difat if sid not in (FREE_SECT, END_OF_CHAIN)]

    fat: List[int] = []
    for sid in fat_sector_ids[:n_fat_sectors]:
        offset = (sid + 1) * sector_size
        fat.extend(struct.unpack_from("<" + "I" * (sector_size // 4), data, offset))

    def read_chain(first_sid: int, size: int | None = None) -> bytes:
        out = bytearray()
        sid = first_sid
        visited = set()
        while sid not in (FREE_SECT, END_OF_CHAIN) and sid < len(fat) and sid not in visited:
            visited.add(sid)
            offset = (sid + 1) * sector_size
            out.extend(data[offset : offset + sector_size])
            sid = fat[sid]
        return bytes(out[:size] if size is not None else out)

    directory = read_chain(first_dir_sector)
    workbook_start = None
    workbook_size = None
    for i in range(0, len(directory), 128):
        entry = directory[i : i + 128]
        if len(entry) < 128:
            break
        name_len = struct.unpack_from("<H", entry, 64)[0]
        name = entry[: name_len - 2].decode("utf-16le", errors="ignore") if name_len >= 2 else ""
        if name in ("Workbook", "Book"):
            workbook_start = struct.unpack_from("<I", entry, 116)[0]
            workbook_size = struct.unpack_from("<Q", entry, 120)[0]
            break

    if workbook_start is None or workbook_size is None:
        raise ValueError("Could not find the Workbook stream in the .xls file.")

    return read_chain(workbook_start, workbook_size)


def _read_biff8_unicode_string(buf: bytes, pos: int) -> Tuple[str, int]:
    """Read a BIFF8 XLUnicodeRichExtendedString from buf starting at pos."""
    char_count = struct.unpack_from("<H", buf, pos)[0]
    pos += 2
    flags = buf[pos]
    pos += 1
    is_16_bit = bool(flags & 0x01)
    has_ext = bool(flags & 0x04)
    has_rich = bool(flags & 0x08)

    rich_runs = 0
    ext_size = 0
    if has_rich:
        rich_runs = struct.unpack_from("<H", buf, pos)[0]
        pos += 2
    if has_ext:
        ext_size = struct.unpack_from("<I", buf, pos)[0]
        pos += 4

    if is_16_bit:
        raw = buf[pos : pos + 2 * char_count]
        text = raw.decode("utf-16le", errors="ignore")
        pos += 2 * char_count
    else:
        raw = buf[pos : pos + char_count]
        text = raw.decode("latin1", errors="ignore")
        pos += char_count

    pos += 4 * rich_runs + ext_size
    return text, pos


def read_thermocalc_xls(path: str | Path) -> List[List[Any]]:
    """Read the first worksheet-like BIFF record table from a Thermo-Calc .xls export."""
    path = Path(path)
    workbook = _read_cfb_workbook_stream(path)

    records: List[Tuple[int, bytes]] = []
    pos = 0
    while pos + 4 <= len(workbook):
        rec_type, rec_len = struct.unpack_from("<HH", workbook, pos)
        pos += 4
        payload = workbook[pos : pos + rec_len]
        pos += rec_len
        records.append((rec_type, payload))

    # Shared String Table, record 0x00FC. Thermo-Calc exports here are small and
    # do not split SST entries across CONTINUE records.
    sst: List[str] = []
    for rec_type, payload in records:
        if rec_type == 0x00FC:
            _total, unique = struct.unpack_from("<II", payload, 0)
            p = 8
            for _ in range(unique):
                text, p = _read_biff8_unicode_string(payload, p)
                sst.append(text)

    cells: Dict[Tuple[int, int], Any] = {}
    for rec_type, payload in records:
        if rec_type == 0x0203:  # NUMBER
            row, col, _xf = struct.unpack_from("<HHH", payload, 0)
            value = struct.unpack_from("<d", payload, 6)[0]
            cells[(row, col)] = value
        elif rec_type == 0x00FD:  # LABELSST
            row, col, _xf, sst_index = struct.unpack_from("<HHHI", payload, 0)
            cells[(row, col)] = sst[sst_index] if sst_index < len(sst) else f"#SST{sst_index}"
        elif rec_type == 0x0204:  # LABEL, rare in these exports
            row, col, _xf = struct.unpack_from("<HHH", payload, 0)
            try:
                value, _ = _read_biff8_unicode_string(payload, 6)
            except Exception:
                value = payload[7:].decode("latin1", errors="ignore")
            cells[(row, col)] = value

    if not cells:
        raise ValueError("No cells were parsed from the workbook stream.")

    max_row = max(r for r, _c in cells)
    max_col = max(c for _r, c in cells)
    return [[cells.get((r, c), "") for c in range(max_col + 1)] for r in range(max_row + 1)]


def _find_first_header(headers: Sequence[str], candidates: Sequence[str]) -> str:
    normalized = {h.strip().lower(): h for h in headers}
    for cand in candidates:
        key = cand.strip().lower()
        if key in normalized:
            return normalized[key]
    raise KeyError(f"Could not find any of these columns: {candidates}")


def _phase_mass_columns(headers: Sequence[str], phase_name: str) -> List[str]:
    """Find mass columns for a phase and all of its composition sets."""
    phase_upper = phase_name.upper()
    cols = []
    for h in headers:
        hu = h.upper().strip()
        if hu.startswith(f"AMOUNT OF {phase_upper}") and hu.endswith("[G]"):
            # Exclude component mass columns such as 'Amount of O in SPINEL [g]'.
            if " IN " not in hu:
                cols.append(h)
    return cols


def _safe_float(x: Any) -> float:
    if x is None or x == "":
        return float("nan")
    return float(x)


def process_rows(table: List[List[Any]]) -> Tuple[List[Dict[str, float]], List[Dict[str, float]], List[Dict[str, float]]]:
    headers = [str(h).strip() for h in table[0]]
    raw_rows = [dict(zip(headers, row)) for row in table[1:] if any(v != "" for v in row)]

    nfe_col = _find_first_header(headers, ["Amount of Fe [mol]", "Amount of FE [mol]"])
    temp_col = _find_first_header(headers, ["Temperature [°C]", "Temperature [C]", "Temperature [deg C]"])
    halite_cols = _phase_mass_columns(headers, "HALITE")
    spinel_cols = _phase_mass_columns(headers, "SPINEL")

    if not halite_cols:
        raise KeyError("No HALITE phase-mass column was found.")
    if not spinel_cols:
        raise KeyError("No SPINEL phase-mass column was found.")

    processed_all: List[Dict[str, float]] = []
    for i, row in enumerate(raw_rows, start=1):
        nfe = _safe_float(row.get(nfe_col))
        temp = _safe_float(row.get(temp_col))
        m_halite = sum(_safe_float(row.get(c)) for c in halite_cols if not math.isnan(_safe_float(row.get(c))))
        m_spinel = sum(_safe_float(row.get(c)) for c in spinel_cols if not math.isnan(_safe_float(row.get(c))))
        m_solid = m_halite + m_spinel
        if not (math.isfinite(nfe) and math.isfinite(m_solid) and m_solid > 0 and m_spinel > 0):
            continue
        xfe = nfe / (nfe + 3.0)
        processed_all.append(
            {
                "raw_row_index": float(i),
                "NFe_mol": nfe,
                "Temperature_C": temp,
                "xFe": xfe,
                "HALITE_mass_g": m_halite,
                "SPINEL_total_mass_g": m_spinel,
                "solid_oxide_mass_g": m_solid,
                "HALITE_wt_percent": 100.0 * m_halite / m_solid,
                "SPINEL_wt_percent": 100.0 * m_spinel / m_solid,
                "HALITE_SPINEL_weight_ratio": m_halite / m_spinel,
            }
        )

    # Collapse duplicated xFe values introduced by Thermo-Calc sweep ordering.
    groups: Dict[float, List[Dict[str, float]]] = defaultdict(list)
    for row in processed_all:
        groups[round(row["xFe"], 12)].append(row)

    plot_rows: List[Dict[str, float]] = []
    for _key, items in groups.items():
        avg = {col: sum(d[col] for d in items) / len(items) for col in items[0].keys()}
        avg["n_averaged_rows"] = float(len(items))
        plot_rows.append(avg)
    plot_rows.sort(key=lambda d: d["xFe"])

    # Interpolate calculated values at the exact experimental compositions.
    experimental_x = [0.125, 0.250, 0.375]
    interp_rows: List[Dict[str, float]] = []
    xs = [r["xFe"] for r in plot_rows]

    def interp(target: float, key: str) -> float:
        if target <= xs[0]:
            return plot_rows[0][key]
        if target >= xs[-1]:
            return plot_rows[-1][key]
        for left, right in zip(plot_rows[:-1], plot_rows[1:]):
            if left["xFe"] <= target <= right["xFe"]:
                f = (target - left["xFe"]) / (right["xFe"] - left["xFe"])
                return left[key] + f * (right[key] - left[key])
        raise ValueError(f"Interpolation failed for xFe={target}")

    for target in experimental_x:
        interp_rows.append(
            {
                "xFe": target,
                "HALITE_wt_percent_interp": interp(target, "HALITE_wt_percent"),
                "SPINEL_wt_percent_interp": interp(target, "SPINEL_wt_percent"),
                "HALITE_SPINEL_ratio_interp": interp(target, "HALITE_SPINEL_weight_ratio"),
            }
        )

    return processed_all, plot_rows, interp_rows


def write_csv(path: str | Path, rows: Sequence[Dict[str, Any]], fieldnames: Sequence[str] | None = None) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if fieldnames is None:
        fieldnames = list(rows[0].keys()) if rows else []
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Process Thermo-Calc Task A composition sweep for Figure 6a.")
    parser.add_argument("input_xls", nargs="?", default="taska_fesweep_tfreeze880_air_tox13.xls")
    parser.add_argument("--outdir", default=".")
    args = parser.parse_args()

    input_path = Path(args.input_xls)
    outdir = Path(args.outdir)
    table = read_thermocalc_xls(input_path)
    processed_all, plot_rows, interp_rows = process_rows(table)

    write_csv(outdir / "TaskA_Figure6a_processed_all_rows.csv", processed_all)
    write_csv(outdir / "TaskA_Figure6a_interpolated_at_XRD_xFe.csv", interp_rows)

    xrd_rows = [
        {"variant": "Fe-lean", "xFe": 0.125, "XRD_HALITE_wt_percent": 74.22, "XRD_SPINEL_wt_percent": 25.79},
        {"variant": "Baseline", "xFe": 0.250, "XRD_HALITE_wt_percent": 54.15, "XRD_SPINEL_wt_percent": 45.85},
        {"variant": "Fe-rich", "xFe": 0.375, "XRD_HALITE_wt_percent": 41.05, "XRD_SPINEL_wt_percent": 58.95},
    ]
    write_csv(outdir / "TaskA_Figure6a_XRD_points.csv", xrd_rows)



if __name__ == "__main__":
    main()
