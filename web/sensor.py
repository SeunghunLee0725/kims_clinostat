"""
WitMotion IMU 센서 모듈
프로토콜: [0x55][Type][D0L][D0H][D1L][D1H][D2L][D2H][D3L][D3H][SUM]
  Type 0x51 = 가속도 (Ax, Ay, Az)
  Type 0x52 = 각속도 (Wx, Wy, Wz)
  Type 0x53 = 각도   (Roll, Pitch, Yaw)
"""

import threading
import serial

PACKET_LEN = 11
HEADER = 0x55


class WitMotionSensor:
    def __init__(self):
        self.port: serial.Serial | None = None
        self._thread: threading.Thread | None = None
        self._running = False

        # 센서 데이터 (스레드 안전하게 접근)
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
        self._running = True
        self._thread = threading.Thread(target=self._read_loop, daemon=True)
        self._thread.start()

    def disconnect(self):
        self._running = False
        if self._thread:
            self._thread.join(timeout=1.0)
            self._thread = None
        if self.port and self.port.is_open:
            self.port.close()
        self.port = None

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

    def _read_loop(self):
        buf = bytearray()
        while self._running:
            try:
                if not self.port or not self.port.is_open:
                    break
                data = self.port.read(64)
                if not data:
                    continue
                buf.extend(data)

                # 패킷 파싱
                while len(buf) >= PACKET_LEN:
                    # 헤더 찾기
                    if buf[0] != HEADER:
                        buf.pop(0)
                        continue

                    packet = buf[:PACKET_LEN]

                    # 체크섬 검증
                    checksum = sum(packet[:10]) & 0xFF
                    if checksum != packet[10]:
                        buf.pop(0)
                        continue

                    self._parse_packet(packet)
                    del buf[:PACKET_LEN]

            except Exception:
                continue

    def _parse_packet(self, packet: bytearray):
        ptype = packet[1]

        # Little-Endian signed 16-bit
        d0 = int.from_bytes(packet[2:4], "little", signed=True)
        d1 = int.from_bytes(packet[4:6], "little", signed=True)
        d2 = int.from_bytes(packet[6:8], "little", signed=True)

        with self.lock:
            if ptype == 0x51:  # 가속도 (g)
                self.ax = d0 / 32768.0 * 16.0
                self.ay = d1 / 32768.0 * 16.0
                self.az = d2 / 32768.0 * 16.0

            elif ptype == 0x52:  # 각속도 (deg/s)
                self.wx = d0 / 32768.0 * 2000.0
                self.wy = d1 / 32768.0 * 2000.0
                self.wz = d2 / 32768.0 * 2000.0

            elif ptype == 0x53:  # 각도 (deg)
                self.roll = d0 / 32768.0 * 180.0
                self.pitch = d1 / 32768.0 * 180.0
                self.yaw = d2 / 32768.0 * 180.0
