"""Auto-detect the CH340 COM port and flash the ESP32-CAM firmware."""
import subprocess
import sys
from pathlib import Path

import serial.tools.list_ports

HERE = Path(__file__).resolve().parent
FIRMWARE = HERE / "firmware"

print("=" * 60)
print(" ESP32-CAM Live Stream - Flash Tool")
print("=" * 60)
print()

ports = [p for p in serial.tools.list_ports.comports() if "CH340" in p.description.upper()]
if not ports:
    print("ERROR: No CH340 serial port found.")
    print("  - Make sure the USB cable is connected")
    print("  - Check Device Manager for the USB-SERIAL CH340 driver")
    sys.exit(1)

port = ports[0].device
print(f"Detected CH340 port: {port}")
print()
print("Before flashing:")
print("  1. IO0 shorted to GND (download mode)")
print("  2. Close other programs using this port")
print()
input("Press Enter to start flashing...")

cmd = [
    sys.executable, "-m", "esptool",
    "--chip", "esp32",
    "--port", port,
    "--baud", "460800",
    "--before", "default-reset",
    "--after", "hard-reset",
    "write-flash",
    "--flash-mode", "dio",
    "--flash-size", "4MB",
    "--flash-freq", "80m",
    "0x1000", str(FIRMWARE / "bootloader" / "bootloader.bin"),
    "0x10000", str(FIRMWARE / "partition_table" / "partition-table.bin"),
    "0x20000", str(FIRMWARE / "camera_stream.bin"),
]
subprocess.run(cmd, cwd=str(FIRMWARE), check=True)

print()
print("=" * 60)
print(" Flash finished. Now:")
print("  1. Remove the IO0-GND jumper")
print("  2. Press RST on the board")
print("  3. Board joins the 2.4GHz hotspot set in main/wifi_config.h")
print("  4. Read the board IP from the serial monitor, open http://<IP>/")
print("     (SoftAP fallback: ESP32-CAM / 12345678 / 192.168.4.1)")
print("=" * 60)
