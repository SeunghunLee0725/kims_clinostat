"""
WitMotion IMU sensor driver.

Supports both common transport modes used in this project:
- UART streaming packets: 0x55 0x51/0x52/0x53 (typical CH340 USB sensor)
- Modbus RTU polling: HWT9073-485 style register map
"""

import struct
import threading
import time

import serial

from modbus_rtu import crc16


STREAM_PACKET_LEN = 11
STREAM_HEADER = 0x55
STREAM_ACCEL = 0x51
STREAM_GYRO = 0x52
STREAM_ANGLE = 0x53
JY901_UNLOCK_CMD = bytes.fromhex("FF AA 69 88 B5")
# JY901 output-content register(0x02): accel(0x02) + gyro(0x04) + angle(0x08)
JY901_ENABLE_STREAM_CMD = bytes.fromhex("FF AA 02 0E 00")

MODBUS_SLAVE_ID = 0x50
MODBUS_REG_DATA_START = 0x0034
MODBUS_REG_DATA_QTY = 9
MODBUS_REG_ANGLE_START = 0x003D
MODBUS_REG_ANGLE_QTY = 6

COMMON_BAUDRATES = (115200, 9600, 57600, 38400, 19200, 230400)


class WitMotionSensor:
    def __init__(self):
        self.port: serial.Serial | None = None
        self._thread: threading.Thread | None = None
        self._running = False

        self.lock = threading.Lock()
        self.ax = 0.0
        self.ay = 0.0
        self.az = 0.0
        self.wx = 0.0
        self.wy = 0.0
        self.wz = 0.0
        self.roll = 0.0
        self.pitch = 0.0
        self.yaw = 0.0

        self.protocol = "unknown"
        self._requested_baudrate = 115200
        self._active_baudrate = 115200
        self._stream_buf = bytearray()

    @property
    def connected(self) -> bool:
        return self.port is not None and self.port.is_open

    def connect(self, port_name: str, baudrate: int = 115200):
        if self.connected:
            return
        self.port = serial.Serial(
            port=port_name,
            baudrate=baudrate,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            bytesize=8,
            timeout=0.1,
        )
        self._requested_baudrate = baudrate
        self._active_baudrate = baudrate
        self.protocol = "unknown"
        self._stream_buf.clear()
        self._running = True
        self._thread = threading.Thread(target=self._io_loop, daemon=True)
        self._thread.start()

    def disconnect(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=1.0)
            self._thread = None
        if self.port and self.port.is_open:
            self.port.close()
        self.port = None
        self.protocol = "unknown"
        self._stream_buf.clear()

    def get_data(self) -> dict:
        with self.lock:
            return {
                "ax": round(self.ax, 4),
                "ay": round(self.ay, 4),
                "az": round(self.az, 4),
                "wx": round(self.wx, 2),
                "wy": round(self.wy, 2),
                "wz": round(self.wz, 2),
                "roll": round(self.roll, 2),
                "pitch": round(self.pitch, 2),
                "yaw": round(self.yaw, 2),
            }

    def _candidate_baudrates(self) -> list[int]:
        seen: set[int] = set()
        ordered: list[int] = []
        for baud in (self._requested_baudrate, *COMMON_BAUDRATES):
            if baud not in seen:
                seen.add(baud)
                ordered.append(baud)
        return ordered

    def _set_baudrate(self, baudrate: int) -> bool:
        if not self.connected or not self.port:
            return False
        if self._active_baudrate != baudrate:
            self.port.baudrate = baudrate
            self._active_baudrate = baudrate
        self.port.reset_input_buffer()
        self.port.reset_output_buffer()
        self._stream_buf.clear()
        return True

    def _io_loop(self):
        probe_index = 0
        baudrates = self._candidate_baudrates()
        while self._running:
            baudrate = baudrates[probe_index % len(baudrates)]
            probe_index += 1

            try:
                if not self._set_baudrate(baudrate):
                    break

                self._prime_jy901_stream()
                if self._try_stream_probe():
                    self.protocol = "stream"
                    self._run_stream_mode()
                    continue

                if self._try_modbus_probe():
                    self.protocol = "modbus"
                    self._run_modbus_mode()
                    continue
            except Exception:
                pass

            self.protocol = "unknown"
            time.sleep(0.2)

    def _prime_jy901_stream(self):
        if not self.port or not self.port.is_open:
            return
        try:
            self.port.write(JY901_UNLOCK_CMD)
            self.port.write(JY901_ENABLE_STREAM_CMD)
            self.port.flush()
            time.sleep(0.05)
        except Exception:
            pass

    def _try_stream_probe(self, timeout_s: float = 0.5) -> bool:
        deadline = time.monotonic() + timeout_s
        frames = 0
        while self._running and time.monotonic() < deadline:
            if not self.port or not self.port.is_open:
                return False
            chunk = self.port.read(64)
            if not chunk:
                continue
            self._stream_buf.extend(chunk)
            frames += self._consume_stream_buffer()
            if frames > 0:
                return True
        return False

    def _run_stream_mode(self):
        last_frame_at = time.monotonic()
        while self._running:
            if not self.port or not self.port.is_open:
                return
            chunk = self.port.read(64)
            if chunk:
                self._stream_buf.extend(chunk)
                parsed = self._consume_stream_buffer()
                if parsed > 0:
                    last_frame_at = time.monotonic()
            elif time.monotonic() - last_frame_at > 1.0:
                # Stream disappeared. Fall back to re-probing.
                return

    def _consume_stream_buffer(self) -> int:
        parsed = 0
        while len(self._stream_buf) >= STREAM_PACKET_LEN:
            if self._stream_buf[0] != STREAM_HEADER:
                del self._stream_buf[0]
                continue

            packet = bytes(self._stream_buf[:STREAM_PACKET_LEN])
            checksum = sum(packet[:10]) & 0xFF
            if checksum != packet[10]:
                del self._stream_buf[0]
                continue

            self._parse_stream_packet(packet)
            del self._stream_buf[:STREAM_PACKET_LEN]
            parsed += 1
        return parsed

    def _parse_stream_packet(self, packet: bytes):
        ptype = packet[1]
        d0 = int.from_bytes(packet[2:4], "little", signed=True)
        d1 = int.from_bytes(packet[4:6], "little", signed=True)
        d2 = int.from_bytes(packet[6:8], "little", signed=True)

        with self.lock:
            if ptype == STREAM_ACCEL:
                self.ax = d0 / 32768.0 * 16.0
                self.ay = d1 / 32768.0 * 16.0
                self.az = d2 / 32768.0 * 16.0
            elif ptype == STREAM_GYRO:
                self.wx = d0 / 32768.0 * 2000.0
                self.wy = d1 / 32768.0 * 2000.0
                self.wz = d2 / 32768.0 * 2000.0
            elif ptype == STREAM_ANGLE:
                self.roll = d0 / 32768.0 * 180.0
                self.pitch = d1 / 32768.0 * 180.0
                self.yaw = d2 / 32768.0 * 180.0

    def _try_modbus_probe(self) -> bool:
        for _ in range(3):
            if self._poll_modbus_once():
                return True
        return False

    def _run_modbus_mode(self):
        misses = 0
        next_t = time.monotonic()
        while self._running:
            ok = self._poll_modbus_once()
            if ok:
                misses = 0
            else:
                misses += 1
                if misses >= 5:
                    return

            next_t += 0.05
            sleep = next_t - time.monotonic()
            if sleep > 0:
                time.sleep(sleep)
            else:
                next_t = time.monotonic()

    def _poll_modbus_once(self) -> bool:
        ok = False
        resp = self._read_holding(MODBUS_REG_DATA_START, MODBUS_REG_DATA_QTY)
        if resp is not None:
            self._parse_modbus_data_block(resp[3:3 + 2 * MODBUS_REG_DATA_QTY])
            ok = True

        resp = self._read_holding(MODBUS_REG_ANGLE_START, MODBUS_REG_ANGLE_QTY)
        if resp is not None:
            self._parse_modbus_angle_block(resp[3:3 + 2 * MODBUS_REG_ANGLE_QTY])
            ok = True

        return ok

    def _read_holding(self, address: int, qty: int) -> bytes | None:
        if not self.port or not self.port.is_open:
            return None

        frame = struct.pack(">BBHH", MODBUS_SLAVE_ID, 0x03, address, qty)
        frame += struct.pack("<H", crc16(frame))

        self.port.reset_input_buffer()
        self.port.write(frame)
        self.port.flush()
        time.sleep(0.04)

        expected = 5 + 2 * qty
        resp = self.port.read(expected + len(frame) + 8)
        if self.port.in_waiting:
            resp += self.port.read(self.port.in_waiting)

        for i in range(len(resp) - expected + 1):
            frame_candidate = bytes(resp[i:i + expected])
            if self._is_valid_modbus_response(frame_candidate, qty):
                return frame_candidate
        return None

    def _is_valid_modbus_response(self, frame: bytes, qty: int) -> bool:
        expected = 5 + 2 * qty
        if len(frame) != expected:
            return False
        if frame[0] != MODBUS_SLAVE_ID or frame[1] != 0x03 or frame[2] != 2 * qty:
            return False
        return crc16(frame[:-2]) == int.from_bytes(frame[-2:], "little")

    def _parse_modbus_data_block(self, payload: bytes):
        vals = struct.unpack(">9h", payload)
        ax, ay, az = vals[0:3]
        gx, gy, gz = vals[3:6]
        with self.lock:
            self.ax = ax * 16.0 / 32768.0
            self.ay = ay * 16.0 / 32768.0
            self.az = az * 16.0 / 32768.0
            self.wx = gx * 2000.0 / 32768.0
            self.wy = gy * 2000.0 / 32768.0
            self.wz = gz * 2000.0 / 32768.0

    def _parse_modbus_angle_block(self, payload: bytes):
        regs = struct.unpack(">6H", payload)
        roll32 = struct.unpack(">i", struct.pack(">HH", regs[1], regs[0]))[0]
        pitch32 = struct.unpack(">i", struct.pack(">HH", regs[3], regs[2]))[0]
        yaw32 = struct.unpack(">i", struct.pack(">HH", regs[5], regs[4]))[0]
        scale = 180.0 / (1 << 31)
        with self.lock:
            self.roll = roll32 * scale
            self.pitch = pitch32 * scale
            self.yaw = yaw32 * scale
