#!/usr/bin/env python3
"""
클리노스탯 서보모터 시간 기반 속도 제어 프로그램
Raspberry Pi + MCP4725 DAC x2 + LM358 오프앰프 → SGD7S 서보팩

사용법:
  1. 스케줄 직접 실행:  python3 clinostat_control.py
  2. 수동 속도 설정:    python3 clinostat_control.py --inner 3.0 --outer 5.0
  3. 스케줄 파일 지정:  python3 clinostat_control.py --schedule schedule.csv
  4. 정지:             python3 clinostat_control.py --stop
"""

import time
import argparse
import csv
import signal
import sys
from datetime import datetime, timedelta

try:
    import board
    import busio
    import adafruit_mcp4725
except ImportError:
    print("필요한 라이브러리를 설치하세요:")
    print("  sudo pip3 install adafruit-circuitpython-mcp4725")
    sys.exit(1)


# ============================================================
# 시스템 설정
# ============================================================

# MCP4725 I2C 주소
INNER_DAC_ADDR = 0x60  # 내부 회전자 (A0=GND)
OUTER_DAC_ADDR = 0x61  # 외부 회전자 (A0=VCC)

# 서보팩 파라미터
PN300 = 600  # ±10V 시 최대 모터 rpm

# 감속비
INNER_GEAR_RATIO = 3    # 내부: 1/3
OUTER_GEAR_RATIO = 50   # 외부: 1/50

# DAC 설정
DAC_MAX_VALUE = 4095    # 12bit DAC (0~4095)
DAC_MAX_VOLTAGE = 5.0   # MCP4725 출력 범위 (V)
AMP_GAIN = 2.0          # LM358 증폭률
MAX_OUTPUT_VOLTAGE = DAC_MAX_VOLTAGE * AMP_GAIN  # = 10V

# 안전 한계 (실제 회전 rpm)
INNER_MAX_RPM = 200.0   # 내부 최대 rpm (10V 시)
OUTER_MAX_RPM = 12.0    # 외부 최대 rpm (10V 시)


# ============================================================
# DAC 제어 클래스
# ============================================================

class ClinostatController:
    def __init__(self):
        self.i2c = busio.I2C(board.SCL, board.SDA)
        self.inner_dac = adafruit_mcp4725.MCP4725(self.i2c, address=INNER_DAC_ADDR)
        self.outer_dac = adafruit_mcp4725.MCP4725(self.i2c, address=OUTER_DAC_ADDR)
        self.inner_dac.value = 0
        self.outer_dac.value = 0
        print("DAC 초기화 완료 (내부: 0x{:02X}, 외부: 0x{:02X})".format(
            INNER_DAC_ADDR, OUTER_DAC_ADDR))

    def rpm_to_dac(self, rpm, gear_ratio):
        """실제 rpm → DAC 값 변환"""
        motor_rpm = rpm * gear_ratio
        voltage = motor_rpm / PN300 * MAX_OUTPUT_VOLTAGE
        voltage = max(0, min(voltage, MAX_OUTPUT_VOLTAGE))
        # DAC 값: 0~4095 → 0~5V (오프앰프가 2배 증폭)
        dac_voltage = voltage / AMP_GAIN
        dac_value = int(dac_voltage / DAC_MAX_VOLTAGE * DAC_MAX_VALUE)
        return max(0, min(dac_value, DAC_MAX_VALUE))

    def rpm_to_voltage(self, rpm, gear_ratio):
        """실제 rpm → 서보팩 입력 전압 계산 (표시용)"""
        motor_rpm = rpm * gear_ratio
        return motor_rpm / PN300 * MAX_OUTPUT_VOLTAGE

    def set_speed(self, inner_rpm, outer_rpm):
        """내부/외부 회전자 속도 설정"""
        # 안전 한계 확인
        if inner_rpm > INNER_MAX_RPM:
            print(f"⚠ 내부 rpm({inner_rpm})이 최대값({INNER_MAX_RPM})을 초과합니다!")
            return False
        if outer_rpm > OUTER_MAX_RPM:
            print(f"⚠ 외부 rpm({outer_rpm})이 최대값({OUTER_MAX_RPM})을 초과합니다!")
            return False

        inner_dac = self.rpm_to_dac(inner_rpm, INNER_GEAR_RATIO)
        outer_dac = self.rpm_to_dac(outer_rpm, OUTER_GEAR_RATIO)

        # MCP4725 라이브러리는 0~65535 범위 사용 (16bit 스케일링)
        self.inner_dac.value = inner_dac << 4  # 12bit → 16bit
        self.outer_dac.value = outer_dac << 4

        inner_v = self.rpm_to_voltage(inner_rpm, INNER_GEAR_RATIO)
        outer_v = self.rpm_to_voltage(outer_rpm, OUTER_GEAR_RATIO)

        print(f"[{datetime.now().strftime('%H:%M:%S')}] "
              f"내부: {inner_rpm:6.2f} rpm ({inner_v:.2f}V) | "
              f"외부: {outer_rpm:6.2f} rpm ({outer_v:.2f}V)")
        return True

    def stop(self):
        """모터 정지 (0V 출력)"""
        self.inner_dac.value = 0
        self.outer_dac.value = 0
        print(f"[{datetime.now().strftime('%H:%M:%S')}] 모터 정지 (0V)")

    def cleanup(self):
        """종료 시 정리"""
        self.stop()
        self.i2c.deinit()
        print("DAC 연결 종료")


# ============================================================
# 스케줄 실행
# ============================================================

def load_schedule_csv(filepath):
    """CSV 스케줄 파일 로드

    CSV 형식:
      시간(분), 내부rpm, 외부rpm
      0,        3.0,    3.0
      30,       5.0,    5.0
      60,       10.0,   7.0
      120,      0,      0
    """
    schedule = []
    with open(filepath, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        for row in reader:
            if not row or row[0].strip().startswith('#') or row[0].strip().startswith('시간'):
                continue
            minutes = float(row[0].strip())
            inner_rpm = float(row[1].strip())
            outer_rpm = float(row[2].strip())
            schedule.append((minutes, inner_rpm, outer_rpm))
    schedule.sort(key=lambda x: x[0])
    return schedule


# 기본 스케줄 예시: 시간(분), 내부rpm, 외부rpm
DEFAULT_SCHEDULE = [
    #  (분,  내부rpm, 외부rpm)
    (0,     3.0,    3.0),     # 시작: 3rpm / 3rpm
    (60,    5.0,    5.0),     # 1시간 후: 5rpm / 5rpm
    (120,   10.0,   7.0),     # 2시간 후: 10rpm / 7rpm
    (180,   3.33,   9.0),     # 3시간 후: 3.33rpm / 9rpm
    (240,   0.0,    0.0),     # 4시간 후: 정지
]


def run_schedule(controller, schedule):
    """스케줄에 따라 속도 변경"""
    if not schedule:
        print("스케줄이 비어있습니다.")
        return

    print("\n========== 스케줄 실행 ==========")
    print(f"시작 시간: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"총 {len(schedule)}개 단계\n")

    # 스케줄 미리보기
    print("  시간(분)  내부(rpm)  외부(rpm)  내부(V)   외부(V)")
    print("  " + "-" * 55)
    for minutes, inner, outer in schedule:
        iv = controller.rpm_to_voltage(inner, INNER_GEAR_RATIO)
        ov = controller.rpm_to_voltage(outer, OUTER_GEAR_RATIO)
        print(f"  {minutes:7.1f}    {inner:7.2f}    {outer:7.2f}    {iv:6.2f}    {ov:6.2f}")
    print()

    start_time = time.time()

    current_step = -1
    try:
        while True:
            elapsed_minutes = (time.time() - start_time) / 60.0

            # 현재 시간에 해당하는 스케줄 단계 찾기
            new_step = -1
            for i, (minutes, _, _) in enumerate(schedule):
                if elapsed_minutes >= minutes:
                    new_step = i

            # 마지막 단계를 지났고 마지막이 정지(0,0)이면 종료
            if new_step == len(schedule) - 1:
                minutes, inner, outer = schedule[new_step]
                if inner == 0 and outer == 0:
                    if current_step != new_step:
                        controller.stop()
                    print("\n스케줄 완료!")
                    break

            # 단계가 변경되면 속도 갱신
            if new_step != current_step and new_step >= 0:
                current_step = new_step
                _, inner_rpm, outer_rpm = schedule[current_step]
                controller.set_speed(inner_rpm, outer_rpm)

                # 다음 단계 안내
                if current_step + 1 < len(schedule):
                    next_min = schedule[current_step + 1][0]
                    remaining = next_min - elapsed_minutes
                    print(f"  → 다음 변경까지 {remaining:.1f}분")

            time.sleep(1)  # 1초마다 체크

    except KeyboardInterrupt:
        print("\n\n사용자에 의해 중단됨")
        controller.stop()


# ============================================================
# 메인
# ============================================================

def main():
    parser = argparse.ArgumentParser(description='클리노스탯 서보모터 제어')
    parser.add_argument('--inner', type=float, help='내부 회전자 속도 (rpm)')
    parser.add_argument('--outer', type=float, help='외부 회전자 속도 (rpm)')
    parser.add_argument('--schedule', type=str, help='스케줄 CSV 파일 경로')
    parser.add_argument('--stop', action='store_true', help='모터 정지')
    args = parser.parse_args()

    controller = ClinostatController()

    # Ctrl+C 시 안전 정지
    def signal_handler(sig, frame):
        print("\n\n긴급 정지!")
        controller.cleanup()
        sys.exit(0)
    signal.signal(signal.SIGINT, signal_handler)

    try:
        if args.stop:
            controller.stop()

        elif args.inner is not None and args.outer is not None:
            # 수동 속도 설정
            controller.set_speed(args.inner, args.outer)
            print("\nCtrl+C로 정지")
            while True:
                time.sleep(1)

        elif args.schedule:
            # CSV 스케줄 파일 실행
            schedule = load_schedule_csv(args.schedule)
            run_schedule(controller, schedule)

        else:
            # 기본 스케줄 실행
            print("기본 스케줄로 실행합니다.")
            print("커스텀 스케줄: --schedule schedule.csv")
            run_schedule(controller, DEFAULT_SCHEDULE)

    finally:
        controller.cleanup()


if __name__ == '__main__':
    main()
