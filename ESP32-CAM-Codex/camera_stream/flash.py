"""Auto-detect the CH340 COM port and flash the ESP32-CAM firmware.

WiFi credentials are asked interactively on every flash. Nothing is written
to disk; the NVS image is built in a temporary directory and deleted right
after flashing. The firmware itself contains no credentials.
"""
import csv
import getpass
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import serial.tools.list_ports

HERE = Path(__file__).resolve().parent
FIRMWARE = HERE / "firmware"

# From partitions_singleapp.csv: nvs @ 0x11000, size 0x6000 (24 KiB).
NVS_ADDR = "0x11000"
NVS_SIZE = "24576"

IDF_PATH = Path(os.environ.get("IDF_PATH") or "D:/Apps/esp/v6.1.1/esp-idf")
NVS_GEN = IDF_PATH / "components" / "nvs_flash" / "nvs_partition_generator" / "nvs_partition_gen.py"

print("=" * 60)
print(" ESP32-CAM Flash Tool (WiFi credentials asked at flash time)")
print("=" * 60)
print()
print("Enter the 2.4GHz hotspot you want the board to join.")
print("Credentials are used for this flash only - nothing is saved to disk.")
print()

ssid = input("WiFi SSID: ").strip()
password = getpass.getpass("WiFi password (hidden): ").strip()

if not ssid or not password:
    print("ERROR: SSID and password must not be empty.")
    sys.exit(1)
if len(ssid) > 32 or len(password) > 64:
    print("ERROR: SSID must be <= 32 chars, password <= 64 chars.")
    sys.exit(1)

if not NVS_GEN.exists():
    print(f"ERROR: nvs_partition_gen.py not found at {NVS_GEN}")
    print("  Set IDF_PATH to your ESP-IDF installation.")
    sys.exit(1)

# Build a temporary CSV + NVS image. The whole temp directory (including
# the plaintext password) is removed as soon as this block exits.
with tempfile.TemporaryDirectory() as tmpdir:
    tmp = Path(tmpdir)
    cred_csv = tmp / "wifi_credentials.csv"
    nvs_bin = tmp / "wifi_nvs.bin"

    with cred_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["key", "type", "encoding", "value"])
        writer.writerow(["wifi_cfg", "namespace", "", ""])
        writer.writerow(["ssid", "data", "string", ssid])
        writer.writerow(["password", "data", "string", password])

    subprocess.run(
        [sys.executable, str(NVS_GEN), "generate", str(cred_csv), str(nvs_bin), NVS_SIZE],
        check=True,
    )
    print(f"NVS image ready ({nvs_bin.stat().st_size} bytes, temporary)")
    print()

    # --- Detect the CH340 serial port ------------------------------------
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
        NVS_ADDR, str(nvs_bin),
    ]
    subprocess.run(cmd, cwd=str(FIRMWARE), check=True)

print()
print("=" * 60)
print(" Flash finished. Now:")
print("  1. Remove the IO0-GND jumper")
print("  2. Press RST on the board")
print("  3. Board reads hotspot credentials from NVS (0x11000)")
print("  4. Read board IP from serial monitor, open http://<IP>/")
print("     (no credentials in NVS -> fallback AP: ESP32-CAM / 12345678)")
print()
print(" Temporary credentials were deleted. To change the hotspot, just run")
print(" this script again and type the new values. No rebuild needed.")
print("=" * 60)
