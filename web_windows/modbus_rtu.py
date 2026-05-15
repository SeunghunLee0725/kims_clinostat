"""
Modbus RTU 통신 모듈
- AC Servo (Leadshine): 500kbps 고정, PR0 Velocity 모드
- BLDC (Oriental Motor): 가변 baudrate, Direct Data Operation
"""

import struct
import time
import threading
import serial


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x0001:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc


def to_u16(value: int) -> int:
    return value & 0xFFFF


def to_u32(value: int) -> int:
    return value & 0xFFFFFFFF


class ACServo:
    """Leadshine AC Servo - Modbus RTU (FC 06h / FC 03h)"""

    def __init__(self):
        self.port: serial.Serial | None = None
        self.lock = threading.Lock()
        self.slave_id = 1

    @property
    def connected(self) -> bool:
        return self.port is not None and self.port.is_open

    def connect(self, port_name: str, baudrate: int = 38400):
        # C# 원본 동일: 8N1, DTR/RTS ON.
        # 첫 connect 직후 drive가 명령을 무시하는 현상이 있어, 사용자가 수동으로
        # "disconnect→1~2초 대기→reconnect" 하던 동작을 그대로 흉내낸다.
        # 짧은 (수백 ms) 대기로는 부족하므로 충분한 시간(~1.5s)을 둔다.
        if self.connected:
            return
        cfg = dict(
            port=port_name,
            baudrate=baudrate,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            bytesize=8,
            timeout=0.5,
            write_timeout=0.5,
        )
        # 1차 open + 짧은 유지
        p = serial.Serial(**cfg)
        p.dtr = True
        p.rts = True
        time.sleep(0.8)
        p.close()
        # 사용자가 마우스로 disconnect 후 reconnect 사이에 걸리던 정도
        time.sleep(1.2)
        # 2차 open (실제 사용)
        self.port = serial.Serial(**cfg)
        self.port.dtr = True
        self.port.rts = True
        time.sleep(0.3)
        self.port.reset_input_buffer()
        self.port.reset_output_buffer()

    def disconnect(self):
        if self.port and self.port.is_open:
            self.port.close()
        self.port = None

    def _write_single_register(self, address: int, value: int):
        """FC 06h: Write Single Register"""
        if not self.connected:
            return
        frame = struct.pack(">BBH H", self.slave_id, 0x06, address, to_u16(value))
        crc = crc16(frame)
        frame += struct.pack("<H", crc)
        with self.lock:
            self.port.reset_input_buffer()
            self.port.write(frame)
            self.port.flush()
            time.sleep(0.005)  # 프레임 간 최소 간격

    def _read_holding_registers(self, address: int, quantity: int) -> bytes | None:
        """FC 03h: Read Holding Registers"""
        if not self.connected:
            return None
        frame = struct.pack(">BBH H", self.slave_id, 0x03, address, quantity)
        crc = crc16(frame)
        frame += struct.pack("<H", crc)
        with self.lock:
            self.port.reset_input_buffer()
            self.port.write(frame)
            self.port.flush()
            time.sleep(0.05)  # 응답 대기 (C# 원본과 동일)
            # 가용 데이터 모두 읽기
            resp = self.port.read(self.port.in_waiting or 64)
        return resp if len(resp) > 0 else None

    def enable(self):
        """서보 Enable: e-stop 해제 + alarm clear + PR mode + SRV-ON.
        직전 stop()에서 0x6002=0x0040(e-stop) 이 남아있으면 trigger가 무시될 수 있어
        명시적으로 클리어한 뒤 다시 enable 한다."""
        # e-stop bit 해제
        self._write_single_register(0x6002, 0x0000)
        time.sleep(0.03)
        # alarm clear (bit7 펄스)
        self._write_single_register(0x6002, 0x0080)
        time.sleep(0.15)
        self._write_single_register(0x6002, 0x0000)
        time.sleep(0.05)
        # Pr0.01 = 6 (PR mode)
        self._write_single_register(0x0003, 6)
        # Pr0.26 (Virtual IO) bit4 = SI5 가상 ON → SRV-ON
        self._write_single_register(0x0035, 0x0010)

    def disable(self):
        """서보 Disable: e-stop + Virtual IO 해제"""
        self._write_single_register(0x6002, 0x0040)  # e-stop
        time.sleep(0.05)
        self._write_single_register(0x0035, 0x0000)  # Virtual IO 해제

    def set_velocity(self, speed_rpm: int, accel_ms: int = 100, decel_ms: int = 100):
        """PR0 Velocity 모드로 연속 회전"""
        speed_rpm = max(-3000, min(speed_rpm, 3000))
        self._write_single_register(0x6200, 3)       # PR0 Mode = Velocity
        self._write_single_register(0x6201, 0)       # Position High (unused)
        self._write_single_register(0x6202, 0)       # Position Low (unused)
        self._write_single_register(0x6203, speed_rpm)
        self._write_single_register(0x6204, accel_ms)
        self._write_single_register(0x6205, decel_ms)
        self._write_single_register(0x6002, 0x0010)  # Trigger PR0

    def emergency_stop(self):
        self._write_single_register(0x6002, 0x0040)

    def comm_test(self) -> bytes | None:
        """통신 테스트: 레지스터 0x0003 읽기"""
        return self._read_holding_registers(0x0003, 1)

    def get_actual_rpm(self) -> int | None:
        """PrB.06 Actual velocity (signed 16-bit, motor rpm 단위)"""
        resp = self._read_holding_registers(0x0B06, 1)
        if resp is None or len(resp) < 5:
            return None
        # 응답에 echo가 섞일 수 있음 (4-wire 풀듀플렉스)
        # 우리 요청 프레임 길이 8을 제외하고 응답 부분만 파싱
        for i in range(len(resp) - 4):
            if resp[i] == self.slave_id and resp[i+1] == 0x03 and resp[i+2] == 2:
                val = (resp[i+3] << 8) | resp[i+4]
                return val - 0x10000 if val >= 0x8000 else val
        return None


class BLDCMotor:
    """Oriental Motor BLDC - Modbus RTU (FC 10h Direct Data)"""

    def __init__(self):
        self.port: serial.Serial | None = None
        self.lock = threading.Lock()
        self.slave_id = 1

    @property
    def connected(self) -> bool:
        return self.port is not None and self.port.is_open

    def connect(self, port_name: str, baudrate: int = 230400):
        if self.connected:
            return
        self.port = serial.Serial(
            port=port_name,
            baudrate=baudrate,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            bytesize=8,
            timeout=0.5,
            write_timeout=0.5,
        )
        self.port.dtr = True
        self.port.rts = True

    def disconnect(self):
        if self.port and self.port.is_open:
            self.port.close()
        self.port = None

    def _write_multiple_registers_32(self, address: int, value: int):
        """FC 10h: 32bit 값을 연속 2개 레지스터에 쓰기"""
        if not self.connected:
            return
        frame = struct.pack(
            ">BBH HB",
            self.slave_id, 0x10, address, 2, 4
        )
        frame += struct.pack(">I", value)
        crc = crc16(frame)
        frame += struct.pack("<H", crc)
        with self.lock:
            self.port.reset_input_buffer()
            self.port.write(frame)
            self.port.flush()
            time.sleep(0.005)

    def _send_direct_data(
        self,
        operation_type: int,
        position: int,
        velocity: int,
        accel_ms: int,
        decel_ms: int,
        torque: int,
        trigger: int,
    ):
        """FC 10h: Direct Data Operation (레지스터 0x005A, 14 registers, 28 bytes)"""
        if not self.connected:
            return
        # Header: [ID][10h][00][5A][00][0E][1C]
        frame = struct.pack(
            ">BBH HB",
            self.slave_id, 0x10, 0x005A, 14, 28
        )
        # 7개 × 32bit = 28 bytes (Big-Endian)
        for val in [operation_type, position, velocity, accel_ms, decel_ms, torque, trigger]:
            frame += struct.pack(">I", to_u32(val))

        crc = crc16(frame)
        frame += struct.pack("<H", crc)
        with self.lock:
            self.port.reset_input_buffer()
            self.port.write(frame)
            self.port.flush()
            time.sleep(0.005)

    def alarm_reset(self):
        """알람 리셋 (bit7 = ALM-RST)"""
        self._write_multiple_registers_32(0x007C, 0x00000080)
        time.sleep(0.3)

    def s_on(self):
        """모터 여자 ON"""
        self.alarm_reset()
        self._write_multiple_registers_32(0x007C, 0x00000001)

    def s_off(self):
        """모터 여자 OFF"""
        self._write_multiple_registers_32(0x007C, 0x00000000)

    def set_velocity(self, speed_rpm: int, accel_ms: int = 100, decel_ms: int = 100):
        """연속 속도 제어 (0x30)"""
        speed_rpm = max(-3000, min(speed_rpm, 3000))
        self._send_direct_data(
            operation_type=0x00000030,
            position=0,
            velocity=speed_rpm,
            accel_ms=accel_ms,
            decel_ms=decel_ms,
            torque=0x000003E8,  # 100.0%
            trigger=0x00000001,
        )

    def stop(self):
        """감속 정지"""
        self._send_direct_data(
            operation_type=0x00000000,
            position=0,
            velocity=0,
            accel_ms=1000,
            decel_ms=2500,
            torque=0x000003E8,
            trigger=0x00000001,
        )

    def comm_test(self) -> bytes | None:
        """통신 테스트: 레지스터 0x007E(Driver output status) 읽기"""
        if not self.connected:
            return None
        frame = struct.pack(
            ">BBH H",
            self.slave_id, 0x03, 0x007E, 2
        )
        crc = crc16(frame)
        frame += struct.pack("<H", crc)
        with self.lock:
            self.port.reset_input_buffer()
            self.port.write(frame)
            self.port.flush()
            time.sleep(0.05)
            resp = self.port.read(self.port.in_waiting or 64)
        return resp if len(resp) > 0 else None

    def get_actual_rpm(self) -> int | None:
        """Feedback speed (r/min) from register 0x00CE (signed 32-bit)"""
        if not self.connected:
            return None
        frame = struct.pack(">BBH H", self.slave_id, 0x03, 0x00CE, 2)
        crc = crc16(frame)
        frame += struct.pack("<H", crc)
        with self.lock:
            self.port.reset_input_buffer()
            self.port.write(frame)
            self.port.flush()
            time.sleep(0.05)
            resp = self.port.read(self.port.in_waiting or 64)
        # set_velocity 의 FC10 응답(8바이트) 등이 섞일 수 있어 패턴 검색.
        # FC03 응답: [ID][03][04][D3][D2][D1][D0][CRC_L][CRC_H]
        for i in range(len(resp) - 8):
            if resp[i] == self.slave_id and resp[i+1] == 0x03 and resp[i+2] == 4:
                return struct.unpack(">i", resp[i+3:i+7])[0]
        return None
