"""Modbus RTU encoder reader for Yaskawa SGD7S servo drives.

Reads the 17-bit absolute encoder position via Modbus RTU over RS-485.
The SGD7S monitor register 0x0020 returns encoder counts (0–131071 per rev).
"""

import math
import logging

logger = logging.getLogger(__name__)

# Yaskawa SGD7S monitor register addresses
_ENCODER_REGISTER = 0x0020  # Feedback position (encoder counts)
_ENCODER_RESOLUTION = 131072  # 17-bit: 2^17

try:
    from pymodbus.client import ModbusSerialClient
    _HAS_PYMODBUS = True
except ImportError:
    _HAS_PYMODBUS = False
    ModbusSerialClient = None  # type: ignore[assignment,misc]


class ModbusEncoderReader:
    """Read shaft angle from Yaskawa SGD7S via Modbus RTU.

    Args:
        port: Serial port (e.g., '/dev/ttyUSB0').
        slave_id: Modbus slave address of the servo drive.
        baudrate: Communication baud rate.
        gear_ratio: Gear reduction ratio (motor_revs / shaft_rev).
    """

    def __init__(
        self,
        port: str = "/dev/ttyUSB0",
        slave_id: int = 1,
        baudrate: int = 9600,
        gear_ratio: float = 1.0,
    ):
        self.port = port
        self.slave_id = slave_id
        self.baudrate = baudrate
        self.gear_ratio = gear_ratio
        self._client: ModbusSerialClient | None = None

    def connect(self) -> bool:
        if not _HAS_PYMODBUS:
            logger.warning("pymodbus not installed — Modbus reader disabled")
            return False
        self._client = ModbusSerialClient(
            port=self.port,
            baudrate=self.baudrate,
            parity="E",
            stopbits=1,
            bytesize=8,
            timeout=0.005,  # 5ms timeout for 100Hz loop budget
        )
        return self._client.connect()

    def disconnect(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def read_position(self) -> float | None:
        """Read encoder position and return shaft angle in radians.

        Returns:
            Angle in radians [0, 2π), or None on communication failure.
        """
        if self._client is None:
            return None
        try:
            result = self._client.read_holding_registers(
                address=_ENCODER_REGISTER,
                count=2,
                slave=self.slave_id,
            )
            if result.isError():
                return None
            # Combine two 16-bit registers into 32-bit encoder count
            raw = (result.registers[0] << 16) | result.registers[1]
            motor_angle = (raw % _ENCODER_RESOLUTION) / _ENCODER_RESOLUTION * 2.0 * math.pi
            shaft_angle = motor_angle / self.gear_ratio
            return shaft_angle % (2.0 * math.pi)
        except Exception:
            logger.debug("Modbus read failed", exc_info=True)
            return None
