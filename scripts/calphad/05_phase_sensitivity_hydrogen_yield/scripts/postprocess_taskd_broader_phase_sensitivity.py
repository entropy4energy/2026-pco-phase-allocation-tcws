#!/usr/bin/env python3

from __future__ import annotations

import argparse
import math
import os
import re
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, MutableMapping, Optional, Sequence, Tuple
import xml.etree.ElementTree as ET

os.environ.setdefault("ARTIFACT_TOOL_RPC_DAEMON_STARTUP_TIMEOUT_S", "120")

from artifact_tool import SpreadsheetFile, Workbook


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
NS = {"main": MAIN_NS, "r": REL_NS, "rel": PKG_REL_NS}

CATION_ELEMENTS = ("Fe", "Mg", "Co", "Ni")
PHASE_UNIVERSE = (
    "ALPHA_SPINEL",
    "BCC_A2",
    "COLUMBITE",
    "CORUNDUM",
    "FCC_A1",
    "GAS",
    "HALITE",
    "HCP_A3",
    "IONIC_LIQ",
    "SPINEL",
)
CONDENSED_PHASES = tuple(p for p in PHASE_UNIVERSE if p != "GAS")
CANDIDATE_PHASES = (
    "CORUNDUM",
    "ALPHA_SPINEL",
    "IONIC_LIQ",
    "FCC_A1",
    "BCC_A2",
    "HCP_A3",
    "COLUMBITE",
)
XFE_GRID = tuple(round(0.100 + 0.025 * i, 3) for i in range(13))
EXPERIMENTAL_XFE = (0.125, 0.250, 0.375)
BRANCH_TEMPERATURES = (800, 1100)
MASS_QC_TOL = 1.0e-5
CATION_QC_TOL = 1.0e-4
POSITIVE_TOL = 1.0e-12
PHASE_FLAG_WT_PERCENT = 0.5

BROAD_FILE_CONFIG = {
    "sens_red_r_all.xlsx": ("RED_LOCAL", "R"),
    "sens_red_s_all.xlsx": ("RED_LOCAL", "S"),
    "sens_red_s_deep_all.xlsx": ("RED_DEEP", "S"),
    "sens_ws800_r_all.xlsx": ("STEAM_800", "R"),
    "sens_ws800_s_all.xlsx": ("STEAM_800", "S"),
    "sens_ws1100_r_all.xlsx": ("STEAM_1100", "R"),
    "sens_ws1100_s_all.xlsx": ("STEAM_1100", "S"),
}

DEFAULT_FILES = {
    "packet": "c2_13x_packet_definitions.xlsx",
    "lambda": "StageG_Figure6c_SingleLinear_Final_13x_Model.xlsx",
    "taskd": "taskd_phase_resolved_source_allocation_13x_final_model.xlsx",
    "restricted_d1": "taskd_d1_local_equilibrium_reduction_13x_output.xlsx",
    "restricted_d2": "taskd_d2_halite_reduced_endmember_13x_output.xlsx",
    "restricted_ws800": "taskd_d4_steam_800c_13x_output.xlsx",
    "restricted_ws1100": "taskd_d4_steam_1100c_13x_output.xlsx",
}

# Existing single-linear eta relations used for non-anchor compositions.
# The exact experimental anchors are recomputed against the exact-lambda
# restricted baseline below and are not taken from these fitted relations.
DEFAULT_ETA_FITS = {
    800: (0.01509768889810425, 0.4781425455016508),
    1100: (0.1119930145966011, 0.2678177134817566),
}


# ---------------------------------------------------------------------------
# Small utilities
# ---------------------------------------------------------------------------


def normalize_xfe(value: float) -> float:
    return round(float(value) + 0.0, 3)


def to_float(value: Any, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace("−", "-")
    if not text:
        return default
    try:
        return float(text)
    except ValueError:
        return default


def clean_text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def col_to_index(column: str) -> int:
    result = 0
    for char in column.upper():
        if "A" <= char <= "Z":
            result = result * 26 + ord(char) - ord("A") + 1
    return result - 1


def index_to_col(index: int) -> str:
    index += 1
    chars: List[str] = []
    while index:
        index, remainder = divmod(index - 1, 26)
        chars.append(chr(ord("A") + remainder))
    return "".join(reversed(chars))


def x_token(xfe: float) -> str:
    return f"x{int(round(xfe * 1000)):04d}"


def is_experimental_x(xfe: float) -> bool:
    return normalize_xfe(xfe) in EXPERIMENTAL_XFE


def pct_delta(new: float, old: float) -> float:
    return 100.0 * (new - old) / old if abs(old) > 0 else math.nan


def finite_or_none(value: float) -> Optional[float]:
    return value if math.isfinite(value) else None


def assert_required_files(input_dir: Path, names: Iterable[str]) -> None:
    missing = [name for name in names if not (input_dir / name).exists()]
    if missing:
        raise FileNotFoundError(
            "Missing required input file(s):\n  - " + "\n  - ".join(missing)
        )


# ---------------------------------------------------------------------------
# Minimal XLSX reader (cached values only)
# ---------------------------------------------------------------------------


class XlsxReader:
    """Read tabular XLSX content using only zipfile + ElementTree."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._zip = zipfile.ZipFile(self.path)
        self.shared_strings = self._load_shared_strings()
        self.sheet_paths = self._load_sheet_paths()

    def close(self) -> None:
        self._zip.close()

    def __enter__(self) -> "XlsxReader":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def _load_shared_strings(self) -> List[str]:
        if "xl/sharedStrings.xml" not in self._zip.namelist():
            return []
        root = ET.fromstring(self._zip.read("xl/sharedStrings.xml"))
        strings: List[str] = []
        for si in root.findall("main:si", NS):
            parts = [node.text or "" for node in si.iter(f"{{{MAIN_NS}}}t")]
            strings.append("".join(parts))
        return strings

    def _load_sheet_paths(self) -> Dict[str, str]:
        workbook = ET.fromstring(self._zip.read("xl/workbook.xml"))
        relationships = ET.fromstring(
            self._zip.read("xl/_rels/workbook.xml.rels")
        )
        rel_map = {
            rel.attrib["Id"]: rel.attrib["Target"] for rel in relationships
        }
        result: Dict[str, str] = {}
        sheets_node = workbook.find("main:sheets", NS)
        if sheets_node is None:
            return result
        for sheet in sheets_node:
            name = sheet.attrib["name"]
            rel_id = sheet.attrib[f"{{{REL_NS}}}id"]
            target = rel_map[rel_id].lstrip("/")
            if not target.startswith("xl/"):
                target = "xl/" + target
            # Normalize ../ components without touching the real file system.
            parts: List[str] = []
            for part in target.split("/"):
                if part == "..":
                    if parts:
                        parts.pop()
                elif part not in ("", "."):
                    parts.append(part)
            result[name] = "/".join(parts)
        return result

    @property
    def sheet_names(self) -> List[str]:
        return list(self.sheet_paths)

    def read_sheet(self, name: str) -> List[List[Any]]:
        if name not in self.sheet_paths:
            raise KeyError(f"Worksheet {name!r} not found in {self.path.name}")
        root = ET.fromstring(self._zip.read(self.sheet_paths[name]))
        cells: Dict[Tuple[int, int], Any] = {}
        max_row = -1
        max_col = -1
        for cell in root.findall(".//main:c", NS):
            ref = cell.attrib.get("r", "")
            match = re.match(r"([A-Z]+)(\d+)", ref)
            if not match:
                continue
            col = col_to_index(match.group(1))
            row = int(match.group(2)) - 1
            cell_type = cell.attrib.get("t")
            value_node = cell.find("main:v", NS)
            if cell_type == "inlineStr":
                inline = cell.find("main:is", NS)
                if inline is None:
                    value: Any = ""
                else:
                    value = "".join(
                        node.text or "" for node in inline.iter(f"{{{MAIN_NS}}}t")
                    )
            elif value_node is None:
                value = None
            elif cell_type == "s":
                value = self.shared_strings[int(value_node.text or "0")]
            elif cell_type == "b":
                value = (value_node.text or "0") == "1"
            elif cell_type == "str":
                value = value_node.text or ""
            else:
                text = value_node.text or ""
                try:
                    number = float(text)
                    value = int(number) if number.is_integer() else number
                except ValueError:
                    value = text
            cells[(row, col)] = value
            max_row = max(max_row, row)
            max_col = max(max_col, col)

        if max_row < 0:
            return []
        matrix = [[None] * (max_col + 1) for _ in range(max_row + 1)]
        for (row, col), value in cells.items():
            matrix[row][col] = value
        return matrix


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class PacketDefinition:
    xfe: float
    packet: str
    source_file: str
    ncat_a: float
    mass_a: float
    oxygen_a: float
    z: Dict[str, float]
    mref: float = 0.0
    oxygen_a_total: float = 0.0


@dataclass
class PhaseData:
    mass: float = 0.0
    amount: float = 0.0
    oxygen: float = 0.0
    cations: Dict[str, float] = field(
        default_factory=lambda: {element: 0.0 for element in CATION_ELEMENTS}
    )

    def scaled(self, factor: float) -> "PhaseData":
        return PhaseData(
            mass=self.mass * factor,
            amount=self.amount * factor,
            oxygen=self.oxygen * factor,
            cations={key: value * factor for key, value in self.cations.items()},
        )

    @staticmethod
    def combine(weight_a: float, a: "PhaseData", weight_b: float, b: "PhaseData") -> "PhaseData":
        return PhaseData(
            mass=weight_a * a.mass + weight_b * b.mass,
            amount=weight_a * a.amount + weight_b * b.amount,
            oxygen=weight_a * a.oxygen + weight_b * b.oxygen,
            cations={
                element: weight_a * a.cations.get(element, 0.0)
                + weight_b * b.cations.get(element, 0.0)
                for element in CATION_ELEMENTS
            },
        )


@dataclass
class CalcResult:
    source_file: str
    source_sheet: str
    xfe: float
    state: str
    packet: str
    temperature_c: float
    pressure_bar: float
    ac_o2: Optional[float]
    ac_h2o: Optional[float]
    ac_h2: Optional[float]
    phases: Dict[str, PhaseData]
    system_mass: float
    stable_phase_ids: List[str]
    max_abs_cation_error: float = 0.0
    max_rel_cation_error: float = 0.0
    sum_condensed_mass: float = 0.0
    mass_closure_error: float = 0.0
    cation_qc: str = ""
    mass_qc: str = ""

    @property
    def p_o2(self) -> Optional[float]:
        return None if self.ac_o2 is None else self.ac_o2 * self.pressure_bar

    @property
    def p_h2o(self) -> Optional[float]:
        return None if self.ac_h2o is None else self.ac_h2o * self.pressure_bar

    @property
    def p_h2(self) -> Optional[float]:
        return None if self.ac_h2 is None else self.ac_h2 * self.pressure_bar


@dataclass
class SampleState:
    scenario: str
    xfe: float
    state: str
    branch_temperature_c: Optional[int]
    phases: Dict[str, PhaseData]

    @property
    def condensed_mass(self) -> float:
        return sum(self.phases[p].mass for p in CONDENSED_PHASES)

    @property
    def condensed_oxygen(self) -> float:
        return sum(self.phases[p].oxygen for p in CONDENSED_PHASES)

    @property
    def condensed_amount(self) -> float:
        return sum(self.phases[p].amount for p in CONDENSED_PHASES)

    def phase_wt_percent(self, phase: str) -> float:
        total = self.condensed_mass
        return 100.0 * self.phases[phase].mass / total if total > 0 else 0.0

    @property
    def stable_phases(self) -> List[str]:
        return [p for p in CONDENSED_PHASES if self.phases[p].mass > POSITIVE_TOL]


@dataclass
class ModelParameter:
    xfe: float
    temperature_c: int
    lambda_value: float
    lambda_source: str
    eta_value: float
    eta_source: str
    lambda_intercept: float
    lambda_slope: float
    eta_intercept: float
    eta_slope: float


@dataclass
class CapacityResult:
    scenario: str
    xfe: float
    temperature_c: int
    parameter: ModelParameter
    mref: float
    oxygen_a: float
    oxygen_tr: float
    oxygen_ws: float
    y_inventory: float
    y_steam_raw: float
    y_steam_nonnegative: float
    y_infinity: float
    g_thermo: float
    y60: float
    ordering_qc: str
    reduced_mass: float
    steam_mass: float


# ---------------------------------------------------------------------------
# Input parsing
# ---------------------------------------------------------------------------


def header_map(row: Sequence[Any]) -> Dict[str, int]:
    return {clean_text(value): index for index, value in enumerate(row) if clean_text(value)}


def load_packet_definitions(path: Path) -> Tuple[Dict[Tuple[float, str], PacketDefinition], Dict[float, Tuple[float, float]]]:
    packets: Dict[Tuple[float, str], PacketDefinition] = {}
    reference: Dict[float, Tuple[float, float]] = {}
    with XlsxReader(path) as reader:
        rows = reader.read_sheet("Packet_Definitions")
        if not rows:
            raise ValueError("Packet_Definitions sheet is empty")
        hm = header_map(rows[0])
        for row in rows[1:]:
            xfe = normalize_xfe(to_float(row[hm["xFe"]], math.nan))
            if not math.isfinite(xfe):
                continue
            source_phase = clean_text(row[hm["source_phase"]]).upper()
            packet = "R" if source_phase == "HALITE" else "S"
            definition = PacketDefinition(
                xfe=xfe,
                packet=packet,
                source_file=clean_text(row[hm["source_file"]]),
                ncat_a=to_float(row[hm["ncat_A_mol"]]),
                mass_a=to_float(row[hm["mass_A_g"]]),
                oxygen_a=to_float(row[hm["O_A_mol"]]),
                z={
                    "Fe": to_float(row[hm["zFe"]]),
                    "Mg": to_float(row[hm["zMg"]]),
                    "Co": to_float(row[hm["zCo"]]),
                    "Ni": to_float(row[hm["zNi"]]),
                },
            )
            packets[(xfe, packet)] = definition

        ref_rows = reader.read_sheet("Reference_Mass")
        rm = header_map(ref_rows[0])
        for row in ref_rows[1:]:
            xfe = normalize_xfe(to_float(row[rm["xFe"]], math.nan))
            if not math.isfinite(xfe):
                continue
            mref = to_float(row[rm["mref_g_sum_packets"]])
            oxygen_total = sum(
                packets[(xfe, packet)].oxygen_a for packet in ("R", "S")
            )
            reference[xfe] = (mref, oxygen_total)
            for packet in ("R", "S"):
                packets[(xfe, packet)].mref = mref
                packets[(xfe, packet)].oxygen_a_total = oxygen_total

    expected_keys = {(x, packet) for x in XFE_GRID for packet in ("R", "S")}
    missing = expected_keys.difference(packets)
    if missing:
        raise ValueError(f"Packet definitions missing: {sorted(missing)}")
    return packets, reference


def parse_xfe_from_name(name: str) -> float:
    match = re.search(r"x(\d{4})", name)
    if not match:
        raise ValueError(f"Cannot parse x_Fe from worksheet name: {name}")
    return normalize_xfe(int(match.group(1)) / 1000.0)


def parse_vertical_calc(
    rows: Sequence[Sequence[Any]],
    *,
    source_file: str,
    source_sheet: str,
    xfe: float,
    state: str,
    packet: str,
    expected_z: Mapping[str, float],
) -> CalcResult:
    phases = {phase: PhaseData() for phase in PHASE_UNIVERSE}
    temperature_c = math.nan
    pressure_bar = math.nan
    ac_o2: Optional[float] = None
    ac_h2o: Optional[float] = None
    ac_h2: Optional[float] = None
    system_mass = math.nan
    stable_ids: List[str] = []

    for index, row in enumerate(rows):
        label = clean_text(row[0] if len(row) > 0 else None)
        value = row[1] if len(row) > 1 else None
        unit = clean_text(row[2] if len(row) > 2 else None)
        if label == "Temperature" and unit == "[°C]":
            temperature_c = to_float(value, math.nan)
        elif label == "Pressure" and unit == "[bar]":
            pressure_bar = to_float(value, math.nan)
        elif label == "Activity of O2 referred to the phase GAS":
            ac_o2 = to_float(value)
        elif label == "Activity of H2O1 referred to the phase GAS":
            ac_h2o = to_float(value)
        elif label == "Activity of H2 referred to the phase GAS":
            ac_h2 = to_float(value)
        elif label.startswith("Amount of "):
            quantity = label[len("Amount of ") :]
            if " in " in quantity:
                component, phase = quantity.split(" in ", 1)
                phase = phase.strip().upper()
                component = component.strip()
                if phase not in phases:
                    phases[phase] = PhaseData()
                if unit == "[mol]":
                    if component == "O":
                        phases[phase].oxygen = to_float(value)
                    elif component in CATION_ELEMENTS:
                        phases[phase].cations[component] = to_float(value)
            else:
                phase = quantity.strip().upper()
                # Thermo-Calc may also export system-level element totals
                # (e.g. ``Amount of O`` or ``Amount of Fe``).  These are not
                # phases and must not enter the condensed-phase mass sum.
                if phase in {"O", "FE", "MG", "CO", "NI", "H"}:
                    continue
                if phase not in phases:
                    phases[phase] = PhaseData()
                if unit == "[g]":
                    phases[phase].mass = to_float(value)
                elif unit == "[mol]":
                    phases[phase].amount = to_float(value)

        if label == "System":
            for following in rows[index + 1 : index + 10]:
                next_label = clean_text(following[0] if following else None)
                next_unit = clean_text(following[2] if len(following) > 2 else None)
                if next_label == "Mass" and next_unit == "[g]":
                    system_mass = to_float(following[1], math.nan)
                    break

    # Stable phase identifiers, including composition-set suffixes.
    stable_start = None
    for index, row in enumerate(rows):
        if clean_text(row[0] if row else None) == "Stable Phases":
            stable_start = index + 1
            break
    if stable_start is not None:
        for row in rows[stable_start:]:
            label = clean_text(row[0] if row else None)
            if label and "#" in label and len(row) >= 3:
                if to_float(row[2], 0.0) > POSITIVE_TOL:
                    stable_ids.append(label)

    sum_condensed_mass = sum(phases[p].mass for p in CONDENSED_PHASES)
    if not math.isfinite(system_mass):
        system_mass = sum(phases[p].mass for p in phases)
    mass_closure_error = sum_condensed_mass - system_mass

    cation_totals = {
        element: sum(phase.cations.get(element, 0.0) for phase in phases.values())
        for element in CATION_ELEMENTS
    }
    abs_errors = {
        element: cation_totals[element] - expected_z[element]
        for element in CATION_ELEMENTS
    }
    rel_errors = {
        element: abs(abs_errors[element]) / abs(expected_z[element])
        if abs(expected_z[element]) > 0
        else 0.0
        for element in CATION_ELEMENTS
    }
    max_abs = max(abs(value) for value in abs_errors.values())
    max_rel = max(rel_errors.values())

    return CalcResult(
        source_file=source_file,
        source_sheet=source_sheet,
        xfe=xfe,
        state=state,
        packet=packet,
        temperature_c=temperature_c,
        pressure_bar=pressure_bar,
        ac_o2=ac_o2,
        ac_h2o=ac_h2o,
        ac_h2=ac_h2,
        phases=phases,
        system_mass=system_mass,
        stable_phase_ids=stable_ids,
        max_abs_cation_error=max_abs,
        max_rel_cation_error=max_rel,
        sum_condensed_mass=sum_condensed_mass,
        mass_closure_error=mass_closure_error,
        cation_qc="PASS" if max_abs < CATION_QC_TOL else "FAIL",
        mass_qc="PASS" if abs(mass_closure_error) < MASS_QC_TOL else "FAIL",
    )


def load_vertical_workbook(
    path: Path,
    *,
    state: Optional[str],
    packet: Optional[str],
    packets: Mapping[Tuple[float, str], PacketDefinition],
    infer_from_sheet: bool = False,
) -> List[CalcResult]:
    results: List[CalcResult] = []
    with XlsxReader(path) as reader:
        for sheet_name in reader.sheet_names:
            xfe = parse_xfe_from_name(sheet_name)
            current_packet = packet
            current_state = state
            if infer_from_sheet:
                upper = sheet_name.upper()
                current_packet = "R" if "HALITE" in upper else "S"
                current_state = "RED_LOCAL"
            if current_packet is None or current_state is None:
                raise ValueError("State and packet could not be inferred")
            rows = reader.read_sheet(sheet_name)
            results.append(
                parse_vertical_calc(
                    rows,
                    source_file=path.name,
                    source_sheet=sheet_name,
                    xfe=xfe,
                    state=current_state,
                    packet=current_packet,
                    expected_z=packets[(xfe, current_packet)].z,
                )
            )
    return results


def parse_row_table_steam_calc(
    rows: Sequence[Sequence[Any]],
    *,
    source_file: str,
    source_sheet: str,
    xfe: float,
    temperature_c: int,
    packet: str,
    expected_z: Mapping[str, float],
) -> CalcResult:
    if not rows:
        raise ValueError(f"Empty worksheet: {source_sheet}")
    hm = header_map(rows[0])
    h2_col = hm.get("Activity of H2 referred to the phase GAS")
    if h2_col is None:
        raise ValueError(f"H2 activity column missing in {source_sheet}")
    data_rows = [row for row in rows[1:] if len(row) > h2_col and row[h2_col] not in (None, "")]
    selected = min(data_rows, key=lambda row: abs(math.log10(max(to_float(row[h2_col]), 1e-300)) + 4.0))

    phases = {phase: PhaseData() for phase in PHASE_UNIVERSE}
    for phase in ("HALITE", "SPINEL"):
        phases[phase].mass = to_float(selected[hm.get(f"Amount of {phase} [g]", -1)]) if hm.get(f"Amount of {phase} [g]") is not None else 0.0
        phases[phase].amount = to_float(selected[hm.get(f"Amount of {phase} [mol]", -1)]) if hm.get(f"Amount of {phase} [mol]") is not None else 0.0
        oxygen_col = hm.get(f"Amount of O in {phase} [mol]")
        phases[phase].oxygen = to_float(selected[oxygen_col]) if oxygen_col is not None else 0.0
        for element in CATION_ELEMENTS:
            col = hm.get(f"Amount of {element} in {phase} [mol]")
            phases[phase].cations[element] = to_float(selected[col]) if col is not None else 0.0

    pressure_col = hm.get("Pressure [bar]")
    h2o_col = hm.get("Activity of H2O1 referred to the phase GAS")
    temp_col = hm.get("Temperature [°C]")
    pressure = to_float(selected[pressure_col]) if pressure_col is not None else 0.1
    temp = to_float(selected[temp_col]) if temp_col is not None else float(temperature_c)
    ac_h2o = to_float(selected[h2o_col]) if h2o_col is not None else 0.4
    ac_h2 = to_float(selected[h2_col])

    sum_mass = sum(phases[p].mass for p in CONDENSED_PHASES)
    cation_totals = {
        element: sum(phases[p].cations[element] for p in PHASE_UNIVERSE)
        for element in CATION_ELEMENTS
    }
    abs_errors = {
        element: cation_totals[element] - expected_z[element]
        for element in CATION_ELEMENTS
    }
    max_abs = max(abs(value) for value in abs_errors.values())
    max_rel = max(
        abs(abs_errors[element]) / abs(expected_z[element])
        if abs(expected_z[element]) > 0
        else 0.0
        for element in CATION_ELEMENTS
    )
    stable = [f"{phase}#1" for phase in ("HALITE", "SPINEL") if phases[phase].mass > POSITIVE_TOL]
    return CalcResult(
        source_file=source_file,
        source_sheet=source_sheet,
        xfe=xfe,
        state=f"STEAM_{temperature_c}",
        packet=packet,
        temperature_c=temp,
        pressure_bar=pressure,
        ac_o2=None,
        ac_h2o=ac_h2o,
        ac_h2=ac_h2,
        phases=phases,
        system_mass=sum_mass,
        stable_phase_ids=stable,
        max_abs_cation_error=max_abs,
        max_rel_cation_error=max_rel,
        sum_condensed_mass=sum_mass,
        mass_closure_error=0.0,
        cation_qc="PASS" if max_abs < CATION_QC_TOL else "FAIL",
        mass_qc="PASS",
    )


def load_row_table_steam_workbook(
    path: Path,
    *,
    temperature_c: int,
    packets: Mapping[Tuple[float, str], PacketDefinition],
) -> List[CalcResult]:
    results: List[CalcResult] = []
    with XlsxReader(path) as reader:
        for sheet_name in reader.sheet_names:
            xfe = parse_xfe_from_name(sheet_name)
            packet = "R" if "HALITE" in sheet_name.upper() else "S"
            results.append(
                parse_row_table_steam_calc(
                    reader.read_sheet(sheet_name),
                    source_file=path.name,
                    source_sheet=sheet_name,
                    xfe=xfe,
                    temperature_c=temperature_c,
                    packet=packet,
                    expected_z=packets[(xfe, packet)].z,
                )
            )
    return results


def load_lambda_inputs(path: Path) -> Tuple[Dict[Tuple[float, int], float], Dict[int, Tuple[float, float]]]:
    anchors: Dict[Tuple[float, int], float] = {}
    fits: Dict[int, Tuple[float, float]] = {}
    with XlsxReader(path) as reader:
        rows = reader.read_sheet("Lambda_Anchor_Fit")
        hm = header_map(rows[2])
        for row in rows[3:]:
            if not row or row[0] in (None, ""):
                continue
            temperature = int(round(to_float(row[hm["T_C"]])))
            xfe = normalize_xfe(to_float(row[hm["xFe"]]))
            anchors[(xfe, temperature)] = to_float(row[hm["lambda_anchor"]])
        fit_rows = reader.read_sheet("Lambda_Fits")
        fm = header_map(fit_rows[2])
        for row in fit_rows[3:]:
            if not row or row[0] in (None, ""):
                continue
            temperature = int(round(to_float(row[fm["T_C"]])))
            fits[temperature] = (
                to_float(row[fm["intercept_a"]]),
                to_float(row[fm["slope_b"]]),
            )
    return anchors, fits


def load_taskd_metadata(path: Path) -> Tuple[Dict[Tuple[float, int], float], Dict[int, Tuple[float, float]]]:
    experimental_yields: Dict[Tuple[float, int], float] = {}
    eta_fits: Dict[int, Tuple[float, float]] = dict(DEFAULT_ETA_FITS)
    with XlsxReader(path) as reader:
        rows = reader.read_sheet("Experiment_Anchors")
        hm = header_map(rows[0])
        for row in rows[1:]:
            if not row or row[0] in (None, ""):
                continue
            xfe = normalize_xfe(to_float(row[hm["xFe"]]))
            temperature = int(round(to_float(row[hm["TWS_C"]])))
            experimental_yields[(xfe, temperature)] = to_float(row[hm["Y_H2_exp_umol_g"]])
        if "D6_Eta_Fits" in reader.sheet_names:
            fit_rows = reader.read_sheet("D6_Eta_Fits")
            fm = header_map(fit_rows[0])
            for row in fit_rows[1:]:
                if not row or row[0] in (None, ""):
                    continue
                temperature = int(round(to_float(row[fm["TWS_C"]])))
                eta_fits[temperature] = (
                    to_float(row[fm["eta_intercept_a"]]),
                    to_float(row[fm["eta_slope_b"]]),
                )
    return experimental_yields, eta_fits


# ---------------------------------------------------------------------------
# Sample-scale reconstruction
# ---------------------------------------------------------------------------


def calc_lookup(results: Sequence[CalcResult]) -> Dict[Tuple[float, str, str], CalcResult]:
    lookup: Dict[Tuple[float, str, str], CalcResult] = {}
    for result in results:
        key = (result.xfe, result.state, result.packet)
        if key in lookup:
            raise ValueError(f"Duplicate calculation key: {key}")
        lookup[key] = result
    return lookup


def empty_phase_map() -> Dict[str, PhaseData]:
    return {phase: PhaseData() for phase in PHASE_UNIVERSE}


def combine_packets_to_sample(
    r_calc: CalcResult,
    s_calc: CalcResult,
    r_definition: PacketDefinition,
    s_definition: PacketDefinition,
) -> Dict[str, PhaseData]:
    phases = empty_phase_map()
    for phase in PHASE_UNIVERSE:
        r_scaled = r_calc.phases[phase].scaled(r_definition.ncat_a)
        s_scaled = s_calc.phases[phase].scaled(s_definition.ncat_a)
        phases[phase] = PhaseData.combine(1.0, r_scaled, 1.0, s_scaled)
    return phases


def combine_effective_reduction(
    r_calc: CalcResult,
    s_local: CalcResult,
    s_deep: CalcResult,
    lambda_value: float,
    r_definition: PacketDefinition,
    s_definition: PacketDefinition,
) -> Dict[str, PhaseData]:
    phases = empty_phase_map()
    for phase in PHASE_UNIVERSE:
        r_scaled = r_calc.phases[phase].scaled(r_definition.ncat_a)
        s_effective_per_mol = PhaseData.combine(
            1.0 - lambda_value,
            s_local.phases[phase],
            lambda_value,
            s_deep.phases[phase],
        )
        s_scaled = s_effective_per_mol.scaled(s_definition.ncat_a)
        phases[phase] = PhaseData.combine(1.0, r_scaled, 1.0, s_scaled)
    return phases


def lambda_for(
    xfe: float,
    temperature_c: int,
    anchors: Mapping[Tuple[float, int], float],
    fits: Mapping[int, Tuple[float, float]],
) -> Tuple[float, str]:
    key = (normalize_xfe(xfe), temperature_c)
    if key in anchors:
        return anchors[key], "exact_experimental_anchor"
    intercept, slope = fits[temperature_c]
    return intercept + slope * xfe, "published_single_linear_fit"


def build_sample_states(
    scenario: str,
    basic_results: Sequence[CalcResult],
    packets: Mapping[Tuple[float, str], PacketDefinition],
    lambda_anchors: Mapping[Tuple[float, int], float],
    lambda_fits: Mapping[int, Tuple[float, float]],
) -> Dict[Tuple[float, str], SampleState]:
    lookup = calc_lookup(basic_results)
    states: Dict[Tuple[float, str], SampleState] = {}
    for xfe in XFE_GRID:
        r_def = packets[(xfe, "R")]
        s_def = packets[(xfe, "S")]
        r_local = lookup[(xfe, "RED_LOCAL", "R")]
        s_local = lookup[(xfe, "RED_LOCAL", "S")]
        s_deep = lookup[(xfe, "RED_DEEP", "S")]
        steam800_r = lookup[(xfe, "STEAM_800", "R")]
        steam800_s = lookup[(xfe, "STEAM_800", "S")]
        steam1100_r = lookup[(xfe, "STEAM_1100", "R")]
        steam1100_s = lookup[(xfe, "STEAM_1100", "S")]

        states[(xfe, "RED_LOCAL")] = SampleState(
            scenario, xfe, "RED_LOCAL", None,
            combine_packets_to_sample(r_local, s_local, r_def, s_def),
        )
        states[(xfe, "RED_DEEP")] = SampleState(
            scenario, xfe, "RED_DEEP", None,
            combine_packets_to_sample(r_local, s_deep, r_def, s_def),
        )
        for temperature in BRANCH_TEMPERATURES:
            lam, _ = lambda_for(xfe, temperature, lambda_anchors, lambda_fits)
            state_name = f"RED_EFFECTIVE_{temperature}"
            states[(xfe, state_name)] = SampleState(
                scenario,
                xfe,
                state_name,
                temperature,
                combine_effective_reduction(
                    r_local, s_local, s_deep, lam, r_def, s_def
                ),
            )
        states[(xfe, "STEAM_800")] = SampleState(
            scenario, xfe, "STEAM_800", 800,
            combine_packets_to_sample(steam800_r, steam800_s, r_def, s_def),
        )
        states[(xfe, "STEAM_1100")] = SampleState(
            scenario, xfe, "STEAM_1100", 1100,
            combine_packets_to_sample(steam1100_r, steam1100_s, r_def, s_def),
        )
    return states


def preliminary_capacity(
    scenario: str,
    xfe: float,
    temperature_c: int,
    states: Mapping[Tuple[float, str], SampleState],
    reference: Mapping[float, Tuple[float, float]],
    lambda_value: float,
    lambda_source: str,
    eta_value: float,
    eta_source: str,
    lambda_fit: Tuple[float, float],
    eta_fit: Tuple[float, float],
) -> CapacityResult:
    reduced = states[(xfe, f"RED_EFFECTIVE_{temperature_c}")]
    steam = states[(xfe, f"STEAM_{temperature_c}")]
    mref, oxygen_a = reference[xfe]
    oxygen_tr = reduced.condensed_oxygen
    oxygen_ws = steam.condensed_oxygen
    y_inventory = (oxygen_a - oxygen_tr) / mref * 1.0e6
    y_steam_raw = (oxygen_ws - oxygen_tr) / mref * 1.0e6
    y_nonnegative = max(0.0, y_steam_raw)
    y_infinity = max(0.0, min(y_nonnegative, y_inventory))
    g_thermo = y_infinity / y_inventory if y_inventory > 0 else math.nan
    y60 = eta_value * y_infinity
    ordering_qc = (
        "PASS"
        if y60 >= -1e-9 and y60 <= y_infinity + 1e-9 and y_infinity <= y_inventory + 1e-9
        else "FAIL"
    )
    parameter = ModelParameter(
        xfe=xfe,
        temperature_c=temperature_c,
        lambda_value=lambda_value,
        lambda_source=lambda_source,
        eta_value=eta_value,
        eta_source=eta_source,
        lambda_intercept=lambda_fit[0],
        lambda_slope=lambda_fit[1],
        eta_intercept=eta_fit[0],
        eta_slope=eta_fit[1],
    )
    return CapacityResult(
        scenario=scenario,
        xfe=xfe,
        temperature_c=temperature_c,
        parameter=parameter,
        mref=mref,
        oxygen_a=oxygen_a,
        oxygen_tr=oxygen_tr,
        oxygen_ws=oxygen_ws,
        y_inventory=y_inventory,
        y_steam_raw=y_steam_raw,
        y_steam_nonnegative=y_nonnegative,
        y_infinity=y_infinity,
        g_thermo=g_thermo,
        y60=y60,
        ordering_qc=ordering_qc,
        reduced_mass=reduced.condensed_mass,
        steam_mass=steam.condensed_mass,
    )


def build_model_and_capacities(
    restricted_states: Mapping[Tuple[float, str], SampleState],
    broad_states: Mapping[Tuple[float, str], SampleState],
    reference: Mapping[float, Tuple[float, float]],
    lambda_anchors: Mapping[Tuple[float, int], float],
    lambda_fits: Mapping[int, Tuple[float, float]],
    experimental_yields: Mapping[Tuple[float, int], float],
    eta_fits: Mapping[int, Tuple[float, float]],
) -> Tuple[List[ModelParameter], List[CapacityResult]]:
    # First calculate the exact-lambda restricted equilibrium upper bounds.
    exact_eta: Dict[Tuple[float, int], float] = {}
    for xfe in EXPERIMENTAL_XFE:
        for temperature in BRANCH_TEMPERATURES:
            lam, lam_source = lambda_for(xfe, temperature, lambda_anchors, lambda_fits)
            provisional = preliminary_capacity(
                "restricted",
                xfe,
                temperature,
                restricted_states,
                reference,
                lam,
                lam_source,
                1.0,
                "provisional",
                lambda_fits[temperature],
                eta_fits[temperature],
            )
            y_exp = experimental_yields[(xfe, temperature)]
            if provisional.y_infinity <= 0:
                raise ValueError(f"Non-positive Y_infinity at anchor {(xfe, temperature)}")
            exact_eta[(xfe, temperature)] = y_exp / provisional.y_infinity

    parameters: List[ModelParameter] = []
    capacities: List[CapacityResult] = []
    for xfe in XFE_GRID:
        for temperature in BRANCH_TEMPERATURES:
            lam, lam_source = lambda_for(xfe, temperature, lambda_anchors, lambda_fits)
            anchor_key = (xfe, temperature)
            if anchor_key in exact_eta:
                eta = exact_eta[anchor_key]
                eta_source = "exact_anchor_recomputed"
            else:
                eta_intercept, eta_slope = eta_fits[temperature]
                eta = eta_intercept + eta_slope * xfe
                eta_source = "published_single_linear_fit"
            parameter = ModelParameter(
                xfe=xfe,
                temperature_c=temperature,
                lambda_value=lam,
                lambda_source=lam_source,
                eta_value=eta,
                eta_source=eta_source,
                lambda_intercept=lambda_fits[temperature][0],
                lambda_slope=lambda_fits[temperature][1],
                eta_intercept=eta_fits[temperature][0],
                eta_slope=eta_fits[temperature][1],
            )
            parameters.append(parameter)
            for scenario, states in (
                ("restricted", restricted_states),
                ("broader", broad_states),
            ):
                capacities.append(
                    preliminary_capacity(
                        scenario,
                        xfe,
                        temperature,
                        states,
                        reference,
                        lam,
                        lam_source,
                        eta,
                        eta_source,
                        lambda_fits[temperature],
                        eta_fits[temperature],
                    )
                )
    return parameters, capacities


# ---------------------------------------------------------------------------
# Workbook output helpers
# ---------------------------------------------------------------------------


TITLE_FILL = "#0F4C5C"
HEADER_FILL = "#2C7A7B"
SUBHEADER_FILL = "#D9EAF0"
ANCHOR_FILL = "#FFF2CC"
PASS_FILL = "#E2F0D9"
FAIL_FILL = "#F4CCCC"
GRID_COLOR = "#B7C9CE"


def apply_standard_sheet_style(sheet, last_col: int, title: str, subtitle: str) -> None:
    end_col = index_to_col(last_col - 1)
    sheet.merge_cells(f"A1:{end_col}1")
    sheet.get_range("A1").values = [[title]]
    sheet.get_range(f"A1:{end_col}1").format = {
        "fill": TITLE_FILL,
        "font": {"bold": True, "color": "#FFFFFF", "size": 15},
        "horizontal_alignment": "left",
        "vertical_alignment": "center",
        "row_height": 26,
    }
    sheet.merge_cells(f"A2:{end_col}2")
    sheet.get_range("A2").values = [[subtitle]]
    sheet.get_range(f"A2:{end_col}2").format = {
        "fill": "#EAF3F5",
        "font": {"italic": True, "color": "#234E52", "size": 10},
        "wrap_text": True,
        "row_height": 34,
    }


def write_data_sheet(
    wb: Workbook,
    name: str,
    title: str,
    subtitle: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    *,
    widths: Optional[Sequence[float]] = None,
    number_formats: Optional[Mapping[int, str]] = None,
    anchor_rows: Optional[Iterable[int]] = None,
    pass_fail_columns: Optional[Sequence[int]] = None,
) -> Any:
    sheet = wb.worksheets.add(name)
    apply_standard_sheet_style(sheet, len(headers), title, subtitle)
    header_row = 4
    sheet.get_range_by_indexes(header_row - 1, 0, 1, len(headers)).values = [list(headers)]
    sheet.get_range_by_indexes(header_row - 1, 0, 1, len(headers)).format = {
        "fill": HEADER_FILL,
        "font": {"bold": True, "color": "#FFFFFF", "size": 10},
        "horizontal_alignment": "center",
        "vertical_alignment": "center",
        "wrap_text": True,
        "row_height": 36,
        "borders": {"bottom": {"color": "#FFFFFF", "style": "continuous", "weight": 1}},
    }
    if rows:
        sheet.get_range_by_indexes(header_row, 0, len(rows), len(headers)).values = [list(row) for row in rows]
        body = sheet.get_range_by_indexes(header_row, 0, len(rows), len(headers))
        body.format = {
            "font": {"size": 9},
            "vertical_alignment": "center",
            "wrap_text": False,
            "borders": {
                "bottom": {"color": GRID_COLOR, "style": "continuous", "weight": 1},
                "right": {"color": GRID_COLOR, "style": "continuous", "weight": 1},
            },
        }
        for col_index, fmt in (number_formats or {}).items():
            sheet.get_range_by_indexes(header_row, col_index, len(rows), 1).format.number_format = fmt
        for row_index in anchor_rows or []:
            if 0 <= row_index < len(rows):
                sheet.get_range_by_indexes(header_row + row_index, 0, 1, len(headers)).format.fill = ANCHOR_FILL
        for col_index in pass_fail_columns or []:
            rng = sheet.get_range_by_indexes(header_row, col_index, len(rows), 1)
            rng.conditional_formats.add_custom(
                f'={index_to_col(col_index)}{header_row+1}="PASS"', {"fill": PASS_FILL, "font": {"color": "#375623", "bold": True}}
            )
            rng.conditional_formats.add_custom(
                f'={index_to_col(col_index)}{header_row+1}="FAIL"', {"fill": FAIL_FILL, "font": {"color": "#9C0006", "bold": True}}
            )
    sheet.freeze_panes.freeze_rows(header_row)
    if widths:
        for index, width in enumerate(widths):
            sheet.get_range_by_indexes(0, index, max(5, len(rows) + header_row), 1).format.column_width = width
    else:
        sheet.get_range(f"A1:{index_to_col(len(headers)-1)}{max(5, len(rows)+header_row)}").format.autofit_columns()
    return sheet


def add_formula_column(sheet, start_row: int, end_row: int, col_index: int, formula_builder) -> None:
    formulas = [[formula_builder(row)] for row in range(start_row, end_row + 1)]
    sheet.get_range_by_indexes(start_row - 1, col_index, len(formulas), 1).formulas = formulas


# ---------------------------------------------------------------------------
# Build all output worksheets
# ---------------------------------------------------------------------------


def build_output_workbook(
    input_dir: Path,
    broad_results: Sequence[CalcResult],
    restricted_results: Sequence[CalcResult],
    packets: Mapping[Tuple[float, str], PacketDefinition],
    reference: Mapping[float, Tuple[float, float]],
    broad_states: Mapping[Tuple[float, str], SampleState],
    restricted_states: Mapping[Tuple[float, str], SampleState],
    parameters: Sequence[ModelParameter],
    capacities: Sequence[CapacityResult],
) -> Workbook:
    wb = Workbook.create()

    # Common lookups.
    parameter_lookup = {(p.xfe, p.temperature_c): p for p in parameters}
    capacity_lookup = {(c.scenario, c.xfe, c.temperature_c): c for c in capacities}

    # README -----------------------------------------------------------------
    readme_headers = ["Item", "Result"]
    readme_rows = [
        ["Purpose", "Post-process the Task D broader-phase sensitivity calculations and compare them with the restricted phase-set reconstruction."],
        ["Composition grid", "13 compositions: x_Fe = 0.100, 0.125, ..., 0.400."],
        ["Broader calculations", "91 packet calculations: 13 compositions × 7 state/packet combinations."],
        ["Broader phase set", "HALITE, SPINEL, CORUNDUM, ALPHA_SPINEL, IONIC_LIQ, FCC_A1, BCC_A2, HCP_A3, and GAS; COLUMBITE is also audited where present in exports."],
        ["Reference condition", "Task A packet inventories, as-synthesized oxygen inventory, and reference mass are unchanged."],
        ["Model parameters", "The same lambda_T(x) and eta_T(x) relations are used for the restricted and broader calculations. No sensitivity parameter was refitted."],
        ["Capacity definition", "Y_inventory = (n_O^A - n_O^TR)/m_ref × 10^6; Y_infinity is the cycle-consistent nonnegative steam-equilibrium upper bound; Y_H2^60 = eta × Y_infinity."],
        ["Cation closure tolerance", f"Maximum allowed absolute closure error: {CATION_QC_TOL:.0e} mol per mol packet cations."],
        ["Mass closure tolerance", f"Maximum allowed phase-mass closure error: {MASS_QC_TOL:.0e} g per mol packet cations."],
        ["Important interpretation", "This is a phase-set sensitivity audit. Broader-phase quantities are compared with the existing restricted reconstruction without recalibrating lambda or eta."],
    ]
    write_data_sheet(
        wb, "README", "Task D Broader-Phase Sensitivity Post-processing",
        "Workbook generated directly from the Thermo-Calc exports and the existing Task A/Task C/Task D model files.",
        readme_headers, readme_rows, widths=[28, 105]
    )

    # Source provenance -------------------------------------------------------
    provenance_headers = ["Role", "File", "Worksheet(s)/selection", "Data used", "Basis", "Notes"]
    provenance_rows = [
        ["Broader reduction", "sens_red_r_all.xlsx", "13 worksheets", "R-packet local reduction", "1 mol packet cations", "1300 °C, P_tot=0.1 bar, AC(O2)=1e-5"],
        ["Broader reduction", "sens_red_s_all.xlsx", "13 worksheets", "S-packet local reduction", "1 mol packet cations", "1300 °C, P_tot=0.1 bar, AC(O2)=1e-5"],
        ["Broader deeper endpoint", "sens_red_s_deep_all.xlsx", "13 worksheets", "S-packet deeper reduction", "1 mol packet cations", "SPINEL suppressed; broader competing phases restored"],
        ["Broader steam", "sens_ws800_r_all.xlsx", "13 worksheets", "R-packet steam state", "1 mol packet cations", "800 °C, AC(H2O1)=0.4, AC(H2)=1e-4"],
        ["Broader steam", "sens_ws800_s_all.xlsx", "13 worksheets", "S-packet steam state", "1 mol packet cations", "800 °C, AC(H2O1)=0.4, AC(H2)=1e-4"],
        ["Broader steam", "sens_ws1100_r_all.xlsx", "13 worksheets", "R-packet steam state", "1 mol packet cations", "1100 °C, AC(H2O1)=0.4, AC(H2)=1e-4"],
        ["Broader steam", "sens_ws1100_s_all.xlsx", "13 worksheets", "S-packet steam state", "1 mol packet cations", "1100 °C, AC(H2O1)=0.4, AC(H2)=1e-4"],
        ["Packet definitions", DEFAULT_FILES["packet"], "Packet_Definitions / Reference_Mass", "n_cat,p^A, m_p^A, n_O,p^A, z_j,p, m_ref", "1 mol total sample cations", "Task A as-synthesized cation allocation"],
        ["Lambda", DEFAULT_FILES["lambda"], "Lambda_Anchor_Fit / Lambda_Fits", "Exact anchors and single-linear fits", "dimensionless", "Exact anchors used at x_Fe=0.125, 0.250, 0.375"],
        ["Eta and H2 anchors", DEFAULT_FILES["taskd"], "Experiment_Anchors / D6_Eta_Fits", "Experimental H2 yields and published eta fits", "dimensionless eta", "Exact eta anchors are recomputed against exact-lambda restricted Y_infinity"],
        ["Restricted reduction", DEFAULT_FILES["restricted_d1"], "26 worksheets", "Restricted R/S local endpoints", "1 mol packet cations", "HALITE + SPINEL + GAS"],
        ["Restricted deeper endpoint", DEFAULT_FILES["restricted_d2"], "13 worksheets", "Restricted S deeper endpoint", "1 mol packet cations", "HALITE + GAS"],
        ["Restricted steam", DEFAULT_FILES["restricted_ws800"], "row nearest AC(H2)=1e-4", "Restricted 800 °C steam states", "1 mol packet cations", "HALITE + SPINEL"],
        ["Restricted steam", DEFAULT_FILES["restricted_ws1100"], "row nearest AC(H2)=1e-4", "Restricted 1100 °C steam states", "1 mol packet cations", "HALITE + SPINEL"],
    ]
    write_data_sheet(
        wb, "Source_Provenance", "Input Data Provenance",
        "Every output quantity can be traced to the file, worksheet selection, and normalization basis listed below.",
        provenance_headers, provenance_rows,
        widths=[24, 42, 34, 35, 24, 60]
    )

    # Packet definitions ------------------------------------------------------
    packet_headers = [
        "x_Fe", "Packet", "Task A source", "n_cat,p^A (mol)", "m_p^A (g)",
        "n_O,p^A (mol)", "z_Fe,p", "z_Mg,p", "z_Co,p", "z_Ni,p",
        "m_ref (g)", "n_O^A total (mol)", "Experimental anchor?", "Packet label",
    ]
    packet_rows: List[List[Any]] = []
    packet_anchor_rows: List[int] = []
    for xfe in XFE_GRID:
        for packet in ("R", "S"):
            p = packets[(xfe, packet)]
            packet_rows.append([
                xfe, packet, p.source_file, p.ncat_a, p.mass_a, p.oxygen_a,
                p.z["Fe"], p.z["Mg"], p.z["Co"], p.z["Ni"], p.mref,
                p.oxygen_a_total, "yes" if is_experimental_x(xfe) else "no",
                "rocksalt-associated" if packet == "R" else "spinel-associated",
            ])
            if is_experimental_x(xfe):
                packet_anchor_rows.append(len(packet_rows) - 1)
    write_data_sheet(
        wb, "Packet_Definitions", "Task A Phase-Associated Packet Definitions",
        "Fixed cation inventories and as-synthesized oxygen/mass references used to restore every packet calculation to the sample scale.",
        packet_headers, packet_rows,
        widths=[9, 8, 25, 15, 13, 15, 12, 12, 12, 12, 13, 17, 16, 24],
        number_formats={0: "0.000", 3: "0.000000", 4: "0.000000", 5: "0.000000", 6: "0.000000", 7: "0.000000", 8: "0.000000", 9: "0.000000", 10: "0.000000", 11: "0.000000"},
        anchor_rows=packet_anchor_rows,
    )

    # Raw broader calculation QC --------------------------------------------
    raw_headers = [
        "Source file", "Source sheet", "x_Fe", "State", "Packet", "T (°C)",
        "P_tot (bar)", "AC(O2)", "pO2 (bar)", "AC(H2O1)", "pH2O (bar)",
        "AC(H2)", "pH2 (bar)", "Max |cation error| (mol/molcat)",
        "Max relative cation error", "System mass (g/molcat)",
        "Sum phase mass (g/molcat)", "Mass closure error (g/molcat)",
        "Cation QC", "Mass QC", "Thermo-Calc stable phase IDs",
    ]
    raw_rows = []
    for calc in sorted(broad_results, key=lambda c: (c.source_file, c.xfe, c.packet)):
        raw_rows.append([
            calc.source_file, calc.source_sheet, calc.xfe, calc.state, calc.packet,
            calc.temperature_c, calc.pressure_bar, calc.ac_o2, calc.p_o2,
            calc.ac_h2o, calc.p_h2o, calc.ac_h2, calc.p_h2,
            calc.max_abs_cation_error, calc.max_rel_cation_error,
            calc.system_mass, calc.sum_condensed_mass, calc.mass_closure_error,
            calc.cation_qc, calc.mass_qc, ", ".join(calc.stable_phase_ids),
        ])
    write_data_sheet(
        wb, "Raw_Calc_QC", "Raw Broader-Phase Calculation QC",
        "Mass and cation closure for every one-mol-packet Thermo-Calc calculation. GAS is excluded from the condensed-phase mass sum.",
        raw_headers, raw_rows,
        widths=[29, 40, 8, 19, 8, 9, 11, 12, 12, 12, 12, 12, 12, 18, 18, 18, 20, 19, 11, 11, 30],
        number_formats={2: "0.000", 5: "0.0", 6: "0.000000", 7: "0.000E+00", 8: "0.000E+00", 9: "0.000000", 10: "0.000E+00", 11: "0.000E+00", 12: "0.000E+00", 13: "0.000E+00", 14: "0.000E+00", 15: "0.000000", 16: "0.000000", 17: "0.000E+00"},
        pass_fail_columns=[18, 19],
    )

    # Packet phase amounts ---------------------------------------------------
    packet_phase_headers = [
        "Source file", "Source sheet", "x_Fe", "State", "T (°C)", "Packet",
        "Phase", "Mass (g/mol packet cations)", "Amount (mol/mol packet cations)",
        "O (mol/mol packet cations)", "Packet solid wt.%", "Sample mass (g)",
        "Sample amount (mol)", "Sample O (mol)", ">0.5 wt.% in packet?", "Positive?",
    ]
    packet_phase_rows = []
    for calc in sorted(broad_results, key=lambda c: (c.source_file, c.xfe, c.packet)):
        pdef = packets[(calc.xfe, calc.packet)]
        total_mass = sum(calc.phases[p].mass for p in CONDENSED_PHASES)
        for phase in PHASE_UNIVERSE:
            pdata = calc.phases[phase]
            packet_wt = 100.0 * pdata.mass / total_mass if phase != "GAS" and total_mass > 0 else 0.0
            packet_phase_rows.append([
                calc.source_file, calc.source_sheet, calc.xfe, calc.state,
                calc.temperature_c, calc.packet, phase, pdata.mass, pdata.amount,
                pdata.oxygen, packet_wt, pdata.mass * pdef.ncat_a,
                pdata.amount * pdef.ncat_a, pdata.oxygen * pdef.ncat_a,
                "yes" if packet_wt >= PHASE_FLAG_WT_PERCENT else "no",
                "yes" if pdata.mass > POSITIVE_TOL else "no",
            ])
    write_data_sheet(
        wb, "Packet_Phase_Amounts", "Packet- and Sample-Scale Phase Amounts",
        "All restored candidate phases are retained, including zero-valued phases. Sample-scale values equal the one-mol-packet results multiplied by n_cat,p^A.",
        packet_phase_headers, packet_phase_rows,
        widths=[29, 40, 8, 18, 9, 8, 18, 19, 20, 18, 16, 16, 18, 16, 16, 11],
        number_formats={2: "0.000", 4: "0.0", 7: "0.000000", 8: "0.000000", 9: "0.000000", 10: "0.000000", 11: "0.000000", 12: "0.000000", 13: "0.000000"},
    )

    # Sample phase amounts ---------------------------------------------------
    sample_phase_headers = [
        "Scenario", "x_Fe", "Sample state", "Cycle branch T (°C)", "Phase",
        "Sample phase mass (g)", "Sample phase amount (mol)", "Sample phase O (mol)",
        "Solid wt.%", ">0.5 wt.%?", "Positive?",
    ]
    sample_phase_rows = []
    state_order = ["RED_LOCAL", "RED_DEEP", "RED_EFFECTIVE_800", "RED_EFFECTIVE_1100", "STEAM_800", "STEAM_1100"]
    for scenario, states in (("restricted", restricted_states), ("broader", broad_states)):
        for xfe in XFE_GRID:
            for state_name in state_order:
                state = states[(xfe, state_name)]
                for phase in CONDENSED_PHASES:
                    pdata = state.phases[phase]
                    wt = state.phase_wt_percent(phase)
                    sample_phase_rows.append([
                        scenario, xfe, state_name, state.branch_temperature_c,
                        phase, pdata.mass, pdata.amount, pdata.oxygen, wt,
                        "yes" if wt >= PHASE_FLAG_WT_PERCENT else "no",
                        "yes" if pdata.mass > POSITIVE_TOL else "no",
                    ])
    write_data_sheet(
        wb, "Sample_Phase_Amounts", "Whole-Sample Phase Amounts",
        "Restricted and broader states restored to the same Task A sample basis. Effective reduction states use the unchanged lambda_T(x) interpolation.",
        sample_phase_headers, sample_phase_rows,
        widths=[13, 8, 23, 15, 18, 19, 20, 18, 13, 13, 11],
        number_formats={1: "0.000", 3: "0", 5: "0.000000", 6: "0.000000", 7: "0.000000", 8: "0.000000"},
    )

    # State summary ----------------------------------------------------------
    state_summary_headers = [
        "Scenario", "x_Fe", "State", "Branch T (°C)", "Condensed mass (g)",
        "Condensed O (mol)", "Stable positive phases", "Phase wt.% sum",
    ]
    for phase in CONDENSED_PHASES:
        state_summary_headers.extend([f"{phase} mass (g)", f"{phase} wt.%"])
    state_summary_rows = []
    for scenario, states in (("restricted", restricted_states), ("broader", broad_states)):
        for xfe in XFE_GRID:
            for state_name in state_order:
                state = states[(xfe, state_name)]
                row: List[Any] = [
                    scenario, xfe, state_name, state.branch_temperature_c,
                    state.condensed_mass, state.condensed_oxygen,
                    ", ".join(state.stable_phases),
                    sum(state.phase_wt_percent(p) for p in CONDENSED_PHASES),
                ]
                for phase in CONDENSED_PHASES:
                    row.extend([state.phases[phase].mass, state.phase_wt_percent(phase)])
                state_summary_rows.append(row)
    state_sheet = write_data_sheet(
        wb, "State_Summary", "Restricted and Broader Whole-Sample State Summary",
        "Each row reports the restored condensed mass, oxygen inventory, stable phase identity, and solid-normalized phase fractions.",
        state_summary_headers, state_summary_rows,
        widths=[13, 8, 23, 15, 18, 17, 32, 14] + [16, 13] * len(CONDENSED_PHASES),
        number_formats={1: "0.000", 3: "0", 4: "0.000000", 5: "0.000000", 7: "0.000000", **{8 + 2*i: "0.000000" for i in range(len(CONDENSED_PHASES))}, **{9 + 2*i: "0.000000" for i in range(len(CONDENSED_PHASES))}},
    )

    # Model parameters -------------------------------------------------------
    model_headers = [
        "x_Fe", "T (°C)", "lambda", "lambda source", "eta", "eta source",
        "lambda fit intercept", "lambda fit slope", "eta fit intercept", "eta fit slope",
    ]
    model_rows = [[
        p.xfe, p.temperature_c, p.lambda_value, p.lambda_source, p.eta_value,
        p.eta_source, p.lambda_intercept, p.lambda_slope, p.eta_intercept,
        p.eta_slope,
    ] for p in parameters]
    model_anchor_rows = [i for i, p in enumerate(parameters) if is_experimental_x(p.xfe)]
    write_data_sheet(
        wb, "Model_Parameters", "Unchanged Lambda and Eta Parameters",
        "Exact anchors are used at the three experimental compositions. The published single-linear relations are used only between anchors; no sensitivity result is refitted.",
        model_headers, model_rows,
        widths=[9, 9, 13, 29, 13, 28, 18, 18, 17, 17],
        number_formats={0: "0.000", 1: "0", 2: "0.000000000", 4: "0.000000000", 6: "0.000000000", 7: "0.000000000", 8: "0.000000000", 9: "0.000000000"},
        anchor_rows=model_anchor_rows,
    )

    # Capacity calculations --------------------------------------------------
    capacity_headers = [
        "Scenario", "x_Fe", "T (°C)", "lambda", "lambda source", "eta", "eta source",
        "m_ref (g)", "n_O^A (mol)", "n_O^TR,eff (mol)", "n_O^WS (mol)",
        "Y_inventory (µmol H2/g)", "Y_steam,eq raw (µmol H2/g)",
        "Y_steam,eq nonnegative", "Y_infinity cycle-consistent", "g_thermo",
        "Y_H2^60 (µmol H2/g)", "Ordering QC", "Reduced solid mass (g)", "Steam solid mass (g)",
    ]
    sorted_capacities = sorted(capacities, key=lambda c: (c.scenario, c.xfe, c.temperature_c))
    capacity_rows = [[
        c.scenario, c.xfe, c.temperature_c, c.parameter.lambda_value,
        c.parameter.lambda_source, c.parameter.eta_value, c.parameter.eta_source,
        c.mref, c.oxygen_a, c.oxygen_tr, c.oxygen_ws,
        None, None, None, None, None, None, None, c.reduced_mass, c.steam_mass,
    ] for c in sorted_capacities]
    cap_sheet = write_data_sheet(
        wb, "Capacity_Calculations", "Task D Capacity Reconstruction",
        "Formula-driven sample-scale oxygen balances for the restricted and broader phase sets. Y_infinity is capped by Y_inventory to maintain cycle consistency.",
        capacity_headers, capacity_rows,
        widths=[13, 8, 9, 12, 26, 12, 27, 14, 15, 17, 15, 20, 21, 20, 23, 14, 19, 13, 20, 19],
        number_formats={1: "0.000", 2: "0", 3: "0.000000000", 5: "0.000000000", 7: "0.000000", 8: "0.000000", 9: "0.000000", 10: "0.000000", 11: "0.000000", 12: "0.000000", 13: "0.000000", 14: "0.000000", 15: "0.000000000", 16: "0.000000", 18: "0.000000", 19: "0.000000"},
        pass_fail_columns=[17],
    )
    data_start = 5
    data_end = data_start + len(capacity_rows) - 1
    # Columns L:R (0-based 11:17) are formulas.
    add_formula_column(cap_sheet, data_start, data_end, 11, lambda r: f"=(I{r}-J{r})/H{r}*1E6")
    add_formula_column(cap_sheet, data_start, data_end, 12, lambda r: f"=(K{r}-J{r})/H{r}*1E6")
    add_formula_column(cap_sheet, data_start, data_end, 13, lambda r: f"=MAX(0,M{r})")
    add_formula_column(cap_sheet, data_start, data_end, 14, lambda r: f"=MAX(0,MIN(N{r},L{r}))")
    add_formula_column(cap_sheet, data_start, data_end, 15, lambda r: f"=IF(L{r}>0,O{r}/L{r},NA())")
    add_formula_column(cap_sheet, data_start, data_end, 16, lambda r: f"=F{r}*O{r}")
    add_formula_column(cap_sheet, data_start, data_end, 17, lambda r: f'=IF(AND(Q{r}>=-1E-9,Q{r}<=O{r}+1E-9,O{r}<=L{r}+1E-9),"PASS","FAIL")')

    # Capacity sensitivity ---------------------------------------------------
    sens_headers = [
        "x_Fe", "T (°C)", "lambda", "eta",
        "Yinv restricted", "Yinv broad", "Delta Yinv", "Delta Yinv (%)",
        "Yinf restricted", "Yinf broad", "Delta Yinf", "Delta Yinf (%)",
        "g restricted", "g broad", "Delta g", "Delta g (%)",
        "Y60 restricted", "Y60 broad", "Delta Y60", "Delta Y60 (%)",
    ]
    sens_rows = []
    sens_anchor_rows = []
    for xfe in XFE_GRID:
        for temperature in BRANCH_TEMPERATURES:
            parameter = parameter_lookup[(xfe, temperature)]
            restricted = capacity_lookup[("restricted", xfe, temperature)]
            broad = capacity_lookup[("broader", xfe, temperature)]
            sens_rows.append([
                xfe, temperature, parameter.lambda_value, parameter.eta_value,
                restricted.y_inventory, broad.y_inventory, None, None,
                restricted.y_infinity, broad.y_infinity, None, None,
                restricted.g_thermo, broad.g_thermo, None, None,
                restricted.y60, broad.y60, None, None,
            ])
            if is_experimental_x(xfe):
                sens_anchor_rows.append(len(sens_rows) - 1)
    sens_sheet = write_data_sheet(
        wb, "Capacity_Sensitivity", "Restricted-versus-Broader Capacity Sensitivity",
        "Absolute and relative differences are calculated without refitting lambda or eta. Positive deltas mean the broader phase set gives a larger value.",
        sens_headers, sens_rows,
        widths=[8, 9, 12, 12] + [16, 16, 16, 15] * 4,
        number_formats={0: "0.000", 1: "0", 2: "0.000000000", 3: "0.000000000", **{i: "0.000000" for i in range(4, 20)}},
        anchor_rows=sens_anchor_rows,
    )
    sens_start = 5
    sens_end = sens_start + len(sens_rows) - 1
    formula_map = {
        6: lambda r: f"=F{r}-E{r}",
        7: lambda r: f"=IF(E{r}<>0,100*G{r}/E{r},NA())",
        10: lambda r: f"=J{r}-I{r}",
        11: lambda r: f"=IF(I{r}<>0,100*K{r}/I{r},NA())",
        14: lambda r: f"=N{r}-M{r}",
        15: lambda r: f"=IF(M{r}<>0,100*O{r}/M{r},NA())",
        18: lambda r: f"=R{r}-Q{r}",
        19: lambda r: f"=IF(Q{r}<>0,100*S{r}/Q{r},NA())",
    }
    for col_index, builder in formula_map.items():
        add_formula_column(sens_sheet, sens_start, sens_end, col_index, builder)

    # Phase audit summary ----------------------------------------------------
    phase_audit_headers = [
        "Calculation/state", "Packet", "T (°C)", "Compositions audited",
        "Stable condensed phases", "Maximum restored candidate-phase mass (g/molcat)", "Conclusion",
    ]
    phase_audit_rows = []
    audit_groups = [
        ("RED_LOCAL", "R", 1300),
        ("RED_LOCAL", "S", 1300),
        ("RED_DEEP", "S", 1300),
        ("STEAM_800", "R", 800),
        ("STEAM_800", "S", 800),
        ("STEAM_1100", "R", 1100),
        ("STEAM_1100", "S", 1100),
    ]
    for state_name, packet, temperature in audit_groups:
        group = [c for c in broad_results if c.state == state_name and c.packet == packet]
        phase_ids = sorted({phase.split("#")[0] for c in group for phase in c.stable_phase_ids})
        max_candidate = max(
            c.phases[p].mass for c in group for p in CANDIDATE_PHASES
        )
        phase_audit_rows.append([
            state_name, packet, temperature, len(group), ", ".join(phase_ids),
            max_candidate,
            "No restored competing condensed phase stabilized" if max_candidate <= POSITIVE_TOL else "Competing phase stabilized",
        ])
    phase_sheet = write_data_sheet(
        wb, "Phase_Audit_Summary", "Broader-Phase Stability Audit",
        "Stable phase identities from all 91 broader-phase packet calculations and whole-sample phase-fraction ranges after sample-scale restoration.",
        phase_audit_headers, phase_audit_rows,
        widths=[24, 9, 9, 20, 30, 32, 50],
        number_formats={2: "0", 3: "0", 5: "0.000E+00"},
    )
    # Second table on same sheet.
    second_start = 15
    second_headers = ["Whole-sample state", "Stable phase", "Minimum wt.%", "x_Fe at minimum", "Maximum wt.%", "x_Fe at maximum"]
    phase_sheet.get_range_by_indexes(second_start - 1, 0, 1, len(second_headers)).values = [second_headers]
    phase_sheet.get_range_by_indexes(second_start - 1, 0, 1, len(second_headers)).format = {
        "fill": SUBHEADER_FILL,
        "font": {"bold": True, "color": "#234E52"},
        "horizontal_alignment": "center",
        "wrap_text": True,
    }
    second_rows = []
    for state_name in state_order:
        for phase in ("HALITE", "SPINEL"):
            values = [(xfe, broad_states[(xfe, state_name)].phase_wt_percent(phase)) for xfe in XFE_GRID]
            min_x, min_value = min(values, key=lambda item: item[1])
            max_x, max_value = max(values, key=lambda item: item[1])
            second_rows.append([state_name, phase, min_value, min_x, max_value, max_x])
    phase_sheet.get_range_by_indexes(second_start, 0, len(second_rows), len(second_headers)).values = second_rows
    phase_sheet.get_range_by_indexes(second_start, 0, len(second_rows), len(second_headers)).format.number_format = "0.000000"

    # Candidate phase audit --------------------------------------------------
    candidate_headers = [
        "Candidate phase", "Maximum mass (g/mol packet cations)",
        "Maximum amount (mol/mol packet cations)", "Maximum O (mol/mol packet cations)",
        "Positive packet calculations", "Status",
    ]
    candidate_rows = []
    for phase in CANDIDATE_PHASES:
        max_mass = max(calc.phases[phase].mass for calc in broad_results)
        max_amount = max(calc.phases[phase].amount for calc in broad_results)
        max_oxygen = max(calc.phases[phase].oxygen for calc in broad_results)
        positive = sum(calc.phases[phase].mass > POSITIVE_TOL for calc in broad_results)
        candidate_rows.append([
            phase, max_mass, max_amount, max_oxygen, positive,
            "NOT STABLE" if positive == 0 else "STABLE IN SELECTED CALCULATIONS",
        ])
    write_data_sheet(
        wb, "Candidate_Phase_Audit", "Restored Candidate-Phase Audit",
        "Maximum amounts over all 91 broader-phase packet calculations. A zero positive-count means the restored phase never stabilized at the audited conditions.",
        candidate_headers, candidate_rows,
        widths=[22, 28, 30, 27, 22, 34],
        number_formats={1: "0.000E+00", 2: "0.000E+00", 3: "0.000E+00", 4: "0"},
    )

    # QC summary -------------------------------------------------------------
    broad_cation_max = max(broad_results, key=lambda c: c.max_abs_cation_error)
    broad_rel_max = max(broad_results, key=lambda c: c.max_rel_cation_error)
    broad_mass_max = max(broad_results, key=lambda c: abs(c.mass_closure_error))
    phase_norm_max = max(
        abs(sum(state.phase_wt_percent(p) for p in CONDENSED_PHASES) - 100.0)
        for state in list(broad_states.values()) + list(restricted_states.values())
    )
    ordering_failures = [c for c in capacities if c.ordering_qc != "PASS"]
    max_phase_delta = (0.0, None)
    for xfe in XFE_GRID:
        for state_name in state_order:
            for phase in CONDENSED_PHASES:
                delta = broad_states[(xfe, state_name)].phase_wt_percent(phase) - restricted_states[(xfe, state_name)].phase_wt_percent(phase)
                if abs(delta) > abs(max_phase_delta[0]):
                    max_phase_delta = (delta, (xfe, state_name, phase))
    max_yinf = max(
        ((capacity_lookup[("broader", x, t)].y_infinity - capacity_lookup[("restricted", x, t)].y_infinity, x, t) for x in XFE_GRID for t in BRANCH_TEMPERATURES),
        key=lambda item: abs(item[0]),
    )
    max_y60 = max(
        ((capacity_lookup[("broader", x, t)].y60 - capacity_lookup[("restricted", x, t)].y60, x, t) for x in XFE_GRID for t in BRANCH_TEMPERATURES),
        key=lambda item: abs(item[0]),
    )
    qc_headers = ["QC item", "Result", "Location / interpretation", "Status"]
    qc_rows = [
        ["Broader calculation count", len(broad_results), "Expected 91", "PASS" if len(broad_results) == 91 else "FAIL"],
        ["Maximum absolute cation closure error", broad_cation_max.max_abs_cation_error, f"{broad_cation_max.source_file} / {broad_cation_max.source_sheet}", "PASS" if broad_cation_max.max_abs_cation_error < CATION_QC_TOL else "FAIL"],
        ["Maximum relative cation closure error", broad_rel_max.max_rel_cation_error, f"{broad_rel_max.source_file} / {broad_rel_max.source_sheet}", "PASS" if broad_rel_max.max_abs_cation_error < CATION_QC_TOL else "FAIL"],
        ["Maximum phase-mass closure error", abs(broad_mass_max.mass_closure_error), f"{broad_mass_max.source_file} / {broad_mass_max.source_sheet}", "PASS" if abs(broad_mass_max.mass_closure_error) < MASS_QC_TOL else "FAIL"],
        ["Maximum whole-sample phase-normalization error (pp)", phase_norm_max, "Across restricted and broader states", "PASS" if phase_norm_max < 1e-8 else "FAIL"],
        ["Capacity-ordering failures", len(ordering_failures), "Required: 0 <= Y60 <= Yinf <= Yinventory", "PASS" if not ordering_failures else "FAIL"],
        ["Maximum absolute phase-fraction difference (pp)", abs(max_phase_delta[0]), str(max_phase_delta[1]), "PASS" if abs(max_phase_delta[0]) < 0.001 else "REVIEW"],
        ["Maximum absolute Delta Y_infinity (µmol H2/g)", abs(max_yinf[0]), f"x_Fe={max_yinf[1]:.3f}, T={max_yinf[2]} °C", "PASS" if abs(max_yinf[0]) < 0.01 else "REVIEW"],
        ["Maximum absolute Delta Y_H2^60 (µmol H2/g)", abs(max_y60[0]), f"x_Fe={max_y60[1]:.3f}, T={max_y60[2]} °C", "PASS" if abs(max_y60[0]) < 0.01 else "REVIEW"],
    ]
    write_data_sheet(
        wb, "QC_Summary", "Quality-Control Summary",
        "Compact audit of calculation count, mass/cation closure, phase normalization, capacity ordering, and restricted-versus-broader sensitivity.",
        qc_headers, qc_rows,
        widths=[45, 24, 58, 13],
        number_formats={1: "0.000E+00"},
        pass_fail_columns=[3],
    )

    # Key manuscript tables --------------------------------------------------
    key_sheet = wb.worksheets.add("Key_Manuscript_Tables")
    apply_standard_sheet_style(
        key_sheet, 8, "Manuscript-Ready Sensitivity Tables",
        "Stable phases and exact-anchor Task D quantities for direct use in the Supporting Information or response to reviewers."
    )
    stable_headers = ["Calculation", "Packet", "T (°C)", "Stable condensed phases", "Restored candidate phase?", "Conclusion"]
    key_sheet.get_range("A4:F4").values = [stable_headers]
    key_sheet.get_range("A4:F4").format = {"fill": HEADER_FILL, "font": {"bold": True, "color": "#FFFFFF"}, "wrap_text": True}
    stable_rows = [[row[0], row[1], row[2], row[4], "no" if row[5] <= POSITIVE_TOL else "yes", row[6]] for row in phase_audit_rows]
    key_sheet.get_range_by_indexes(4, 0, len(stable_rows), 6).values = stable_rows
    anchor_start = 14
    anchor_headers = ["x_Fe", "T (°C)", "lambda", "eta", "Y_inventory", "Y_infinity", "g_thermo", "Y_H2^60"]
    key_sheet.get_range_by_indexes(anchor_start - 1, 0, 1, len(anchor_headers)).values = [anchor_headers]
    key_sheet.get_range_by_indexes(anchor_start - 1, 0, 1, len(anchor_headers)).format = {"fill": SUBHEADER_FILL, "font": {"bold": True, "color": "#234E52"}, "wrap_text": True}
    anchor_rows = []
    for xfe in EXPERIMENTAL_XFE:
        for temperature in BRANCH_TEMPERATURES:
            c = capacity_lookup[("broader", xfe, temperature)]
            anchor_rows.append([xfe, temperature, c.parameter.lambda_value, c.parameter.eta_value, c.y_inventory, c.y_infinity, c.g_thermo, c.y60])
    key_sheet.get_range_by_indexes(anchor_start, 0, len(anchor_rows), len(anchor_headers)).values = anchor_rows
    key_sheet.get_range_by_indexes(anchor_start, 0, len(anchor_rows), len(anchor_headers)).format.number_format = "0.000000"
    key_sheet.freeze_panes.freeze_rows(4)
    for idx, width in enumerate([16, 12, 13, 13, 18, 18, 14, 18]):
        key_sheet.get_range_by_indexes(0, idx, 30, 1).format.column_width = width

    return wb


# ---------------------------------------------------------------------------
# Main workflow
# ---------------------------------------------------------------------------


def run(input_dir: Path, output_path: Path) -> None:
    required = list(BROAD_FILE_CONFIG) + list(DEFAULT_FILES.values())
    assert_required_files(input_dir, required)

    packets, reference = load_packet_definitions(input_dir / DEFAULT_FILES["packet"])
    lambda_anchors, lambda_fits = load_lambda_inputs(input_dir / DEFAULT_FILES["lambda"])
    experimental_yields, eta_fits = load_taskd_metadata(input_dir / DEFAULT_FILES["taskd"])

    broad_results: List[CalcResult] = []
    for filename, (state, packet) in BROAD_FILE_CONFIG.items():
        broad_results.extend(
            load_vertical_workbook(
                input_dir / filename,
                state=state,
                packet=packet,
                packets=packets,
            )
        )

    restricted_results: List[CalcResult] = []
    restricted_results.extend(
        load_vertical_workbook(
            input_dir / DEFAULT_FILES["restricted_d1"],
            state=None,
            packet=None,
            packets=packets,
            infer_from_sheet=True,
        )
    )
    restricted_results.extend(
        load_vertical_workbook(
            input_dir / DEFAULT_FILES["restricted_d2"],
            state="RED_DEEP",
            packet="S",
            packets=packets,
        )
    )
    restricted_results.extend(
        load_row_table_steam_workbook(
            input_dir / DEFAULT_FILES["restricted_ws800"],
            temperature_c=800,
            packets=packets,
        )
    )
    restricted_results.extend(
        load_row_table_steam_workbook(
            input_dir / DEFAULT_FILES["restricted_ws1100"],
            temperature_c=1100,
            packets=packets,
        )
    )

    if len(broad_results) != 91:
        raise ValueError(f"Expected 91 broader calculations, found {len(broad_results)}")
    if len(restricted_results) != 91:
        raise ValueError(f"Expected 91 restricted calculations, found {len(restricted_results)}")

    broad_states = build_sample_states(
        "broader", broad_results, packets, lambda_anchors, lambda_fits
    )
    restricted_states = build_sample_states(
        "restricted", restricted_results, packets, lambda_anchors, lambda_fits
    )
    parameters, capacities = build_model_and_capacities(
        restricted_states,
        broad_states,
        reference,
        lambda_anchors,
        lambda_fits,
        experimental_yields,
        eta_fits,
    )

    wb = build_output_workbook(
        input_dir,
        broad_results,
        restricted_results,
        packets,
        reference,
        broad_states,
        restricted_states,
        parameters,
        capacities,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    SpreadsheetFile.export_xlsx(wb).save(str(output_path))

    # Compact in-process verification.
    sheet_check = wb.inspect({"kind": "sheet", "include": "id,name"})
    if not sheet_check.ndjson:
        raise RuntimeError("Workbook verification failed: no worksheets detected")
    formula_errors = wb.inspect({
        "kind": "match",
        "search_term": "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
        "options": {"use_regex": True, "max_results": 100},
        "summary": "formula error scan",
    })
    if any(token in formula_errors.ndjson for token in ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?")):
        print("WARNING: formula error scan returned possible errors:", file=sys.stderr)
        print(formula_errors.ndjson, file=sys.stderr)

    print(f"Created: {output_path}")
    print(f"Broader packet calculations: {len(broad_results)}")
    print(f"Restricted packet calculations: {len(restricted_results)}")
    print(f"Capacity rows: {len(capacities)}")


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Post-process the Task D broader-phase sensitivity calculations."
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=Path("."),
        help="Directory containing all required XLSX files (default: current directory).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("taskd_broader_phase_sensitivity_postprocessing.xlsx"),
        help="Output workbook path. Relative paths are resolved against --input-dir.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    input_dir = args.input_dir.expanduser().resolve()
    output = args.output.expanduser()
    if not output.is_absolute():
        output = input_dir / output
    run(input_dir, output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
