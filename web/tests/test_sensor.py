import math
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sensor import WitMotionSensor  # noqa: E402


def _stream_packet(ptype: int, d0: int, d1: int, d2: int, d3: int = 0) -> bytes:
    packet = bytearray([0x55, ptype])
    for value in (d0, d1, d2, d3):
        packet.extend(int(value).to_bytes(2, "little", signed=True))
    packet.append(sum(packet) & 0xFF)
    return bytes(packet)


def _modbus_angle_payload(*degrees: float) -> bytes:
    words = []
    for deg in degrees:
        raw = int(round(deg * (1 << 31) / 180.0))
        high, low = struct.unpack(">HH", struct.pack(">i", raw))
        words.extend([low, high])
    return struct.pack(">6H", *words)


def test_stream_packets_update_sensor_state():
    sensor = WitMotionSensor()
    sensor._stream_buf.extend(
        b"\x00\x01"
        + _stream_packet(0x51, 16384, -16384, 2048)
        + _stream_packet(0x52, 16384, 0, -16384)
        + _stream_packet(0x53, 16384, -8192, 0)
    )

    parsed = sensor._consume_stream_buffer()

    assert parsed == 3
    data = sensor.get_data()
    assert math.isclose(data["ax"], 8.0, abs_tol=1e-4)
    assert math.isclose(data["ay"], -8.0, abs_tol=1e-4)
    assert math.isclose(data["az"], 1.0, abs_tol=1e-4)
    assert math.isclose(data["wx"], 1000.0, abs_tol=1e-2)
    assert math.isclose(data["wz"], -1000.0, abs_tol=1e-2)
    assert math.isclose(data["roll"], 90.0, abs_tol=1e-2)
    assert math.isclose(data["pitch"], -45.0, abs_tol=1e-2)


def test_invalid_stream_checksum_is_ignored():
    sensor = WitMotionSensor()
    bad = bytearray(_stream_packet(0x51, 100, 200, 300))
    bad[-1] ^= 0xFF
    sensor._stream_buf.extend(bad)

    parsed = sensor._consume_stream_buffer()

    assert parsed == 0
    assert sensor.get_data()["ax"] == 0.0


def test_modbus_blocks_update_sensor_state():
    sensor = WitMotionSensor()
    sensor._parse_modbus_data_block(struct.pack(">9h", 16384, -16384, 2048, 16384, 0, -16384, 0, 0, 0))
    sensor._parse_modbus_angle_block(_modbus_angle_payload(90.0, -45.0, 30.0))

    data = sensor.get_data()
    assert math.isclose(data["ax"], 8.0, abs_tol=1e-4)
    assert math.isclose(data["ay"], -8.0, abs_tol=1e-4)
    assert math.isclose(data["az"], 1.0, abs_tol=1e-4)
    assert math.isclose(data["wx"], 1000.0, abs_tol=1e-2)
    assert math.isclose(data["wz"], -1000.0, abs_tol=1e-2)
    assert math.isclose(data["roll"], 90.0, abs_tol=0.02)
    assert math.isclose(data["pitch"], -45.0, abs_tol=0.02)
    assert math.isclose(data["yaw"], 30.0, abs_tol=0.02)


def test_requested_baudrate_is_first_probe_candidate():
    sensor = WitMotionSensor()
    sensor._requested_baudrate = 57600
    assert sensor._candidate_baudrates()[0] == 57600
