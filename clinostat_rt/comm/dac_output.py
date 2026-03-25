"""DAC output for MCP4725 via I2C — controls servo drive speed reference.

Hardware chain: MCP4725 (0–5V) → LM358 op-amp (2× gain) → 0–10V → SGD7S servo.
Servo interprets 0–10V as 0–PN300 RPM (default PN300=600).
"""

import logging
import math

logger = logging.getLogger(__name__)

try:
    import board
    import busio
    import adafruit_mcp4725
    _HAS_DAC_HW = True
except ImportError:
    _HAS_DAC_HW = False

# Hardware constants (matching kims_clinostat repo)
_PN300 = 600          # Servo max RPM at 10V
_AMP_GAIN = 2.0       # LM358 op-amp gain
_DAC_MAX_VOLTAGE = 5.0
_DAC_RESOLUTION = 4095  # 12-bit

# Axis configurations
INNER_DAC_ADDR = 0x60
OUTER_DAC_ADDR = 0x61
INNER_GEAR_RATIO = 3
OUTER_GEAR_RATIO = 50
INNER_MAX_RPM = 200.0
OUTER_MAX_RPM = 12.0


def _omega_to_voltage(omega_rad_s: float, gear_ratio: float) -> float:
    """Convert angular velocity (rad/s) to servo reference voltage (0–10V).

    Chain: omega → shaft RPM → motor RPM → voltage.
    """
    shaft_rpm = abs(omega_rad_s) * 60.0 / (2.0 * math.pi)
    motor_rpm = shaft_rpm * gear_ratio
    voltage = motor_rpm / _PN300 * 10.0
    return max(0.0, min(voltage, 10.0))


class DACOutput:
    """Control two MCP4725 DACs for inner and outer axis speed references.

    Args:
        dry_run: If True, skip hardware initialization; log commands only.
    """

    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run
        self._inner_dac = None
        self._outer_dac = None

        if not dry_run:
            if not _HAS_DAC_HW:
                raise ImportError(
                    "DAC hardware libraries not installed. "
                    "Install with: pip install adafruit-circuitpython-mcp4725"
                )
            i2c = busio.I2C(board.SCL, board.SDA)
            self._inner_dac = adafruit_mcp4725.MCP4725(i2c, address=INNER_DAC_ADDR)
            self._outer_dac = adafruit_mcp4725.MCP4725(i2c, address=OUTER_DAC_ADDR)

    def set_speed(
        self,
        inner_omega: float,
        outer_omega: float,
    ) -> None:
        """Set both axis speeds from angular velocities in rad/s.

        Validates against safety limits before writing.

        Raises:
            ValueError: If computed RPM exceeds axis safety limit.
        """
        inner_rpm = abs(inner_omega) * 60.0 / (2.0 * math.pi)
        outer_rpm = abs(outer_omega) * 60.0 / (2.0 * math.pi)

        if inner_rpm > INNER_MAX_RPM:
            raise ValueError(
                f"Inner RPM {inner_rpm:.1f} exceeds limit {INNER_MAX_RPM}"
            )
        if outer_rpm > OUTER_MAX_RPM:
            raise ValueError(
                f"Outer RPM {outer_rpm:.1f} exceeds limit {OUTER_MAX_RPM}"
            )

        inner_v = _omega_to_voltage(inner_omega, INNER_GEAR_RATIO)
        outer_v = _omega_to_voltage(outer_omega, OUTER_GEAR_RATIO)

        self._write_voltage(self._inner_dac, inner_v)
        self._write_voltage(self._outer_dac, outer_v)

    def stop(self) -> None:
        """Set both axes to zero speed."""
        self._write_voltage(self._inner_dac, 0.0)
        self._write_voltage(self._outer_dac, 0.0)

    def _write_voltage(self, dac, target_voltage: float) -> None:
        """Write a 0–10V target to DAC (accounting for op-amp gain)."""
        if target_voltage < 0.0 or target_voltage > 10.0:
            raise ValueError(f"Voltage {target_voltage:.2f}V out of range [0, 10]")

        dac_voltage = target_voltage / _AMP_GAIN  # Scale down for op-amp
        dac_value = int(dac_voltage / _DAC_MAX_VOLTAGE * _DAC_RESOLUTION)
        dac_value = max(0, min(dac_value, _DAC_RESOLUTION))

        if self.dry_run:
            logger.debug("DRY RUN: DAC=%d, V_target=%.3fV", dac_value, target_voltage)
            return

        if dac is None:
            logger.error("DAC object is None in non-dry-run mode")
            return
        dac.value = dac_value << 4  # Adafruit library expects 16-bit
