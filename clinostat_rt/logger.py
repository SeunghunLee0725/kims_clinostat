"""CSV data logger for real-time clinostat control."""

import csv
import io
from pathlib import Path


class DataLogger:
    """Logs per-step control data to a CSV file."""

    COLUMNS = [
        "t_s", "theta_rad", "phi_rad",
        "omega1_rad_s", "omega2_rad_s",
        "gx", "gy", "gz", "tasmg_mag",
        "position_source",
    ]

    def __init__(self, path: str | Path | None = None):
        if path is not None:
            self._file: io.TextIOBase = open(path, "w", newline="")
        else:
            self._file = None
        self._writer = None
        if self._file is not None:
            self._writer = csv.writer(self._file)
            self._writer.writerow(self.COLUMNS)

    def log(
        self,
        t: float,
        theta: float,
        phi: float,
        omega1: float,
        omega2: float,
        gx: float,
        gy: float,
        gz: float,
        tasmg_mag: float,
        position_source: str = "estimator",
    ) -> None:
        if self._writer is not None:
            self._writer.writerow([
                f"{t:.4f}", f"{theta:.6f}", f"{phi:.6f}",
                f"{omega1:.6f}", f"{omega2:.6f}",
                f"{gx:.6f}", f"{gy:.6f}", f"{gz:.6f}",
                f"{tasmg_mag:.8f}",
                position_source,
            ])

    def close(self) -> None:
        if self._file is not None:
            self._file.close()
