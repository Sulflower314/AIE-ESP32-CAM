"""Auto-detect the CH340 COM port and flash the ESP32-CAM firmware.

WiFi credentials are injected into the NVS partition at flash time from
wifi_credentials.csv (git-ignored). The firmware itself contains no
credentials, so changing the hotspot never requires a rebuild.
"""
import csv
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

CRED_CSV = HERE / "wifi_credentials.csv"
CRED_EXAMPLE = HERE / "wifi_credentials.csv.example"
NVS_BIN = FIRMWARE / "wifi_nvs.bin"

IDF_PATH = Path(os.environ.get("IDF_PATH") or "D:/Apps/esp/v6.1.1/esp-idf")
NVS_GEN = IDF_PATH / "components" / "nvs_flash" / "nvs_partition_generator" / "nvs_partition_gen.py"

print("=" * 60)
print(" ESP32-CAM Flash Tool (WiFi credentials injected at flash time)")
print("=" * 60)
print()

# --- 1. Build the NVS image holding the hotspot credentials -------------
if not CRED_CSV.exists():
    print("ERROR: wifi_credentials.csv not found.")
    print(f"  Copy {CRED_EXAMPLE.name} -> {CRED_CSV.name}")
    print("  and fill in your 2.4GHz hotspot SSID / password.")
    sys.exit(1)

# ESP-IDF's nvs_partition_gen.py opens the CSV as plain utf-8, so a BOM
# (Notepad / Excel on Windows) makes the first header "\ufeffkey" and breaks
# generation. Normalize to a clean temporary CSV before handing it over.
with CRED_CSV.open(newline="", encoding="utf-8-sig") as f:
    rows = list(csv.reader(f))
if any("YOUR_HOTSPOT" in cell for row in rows for cell in row):
    print("ERROR: wifi_credentials.csv still contains placeholder values.")
    print("  Fill in the real SSID and password before flashing.")
    sys.exit(1)

if not NVS_GEN.exists():
    print(f"ERROR: nvs_partition_gen.py not found at {NVS_GEN}")
    print("  Set IDF_PATH to your ESP-IDF installation.")
    sys.exit(1)

with tempfile.TemporaryDirectory() as tmpdir:
    norm_csv = Path(tmpdir) / "wifi_credentials.csv"
    with norm_csv.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)
    subprocess.run(
        [sys.executable, str(NVS_GEN), "generate", str(norm_csv), str(NVS_BIN), NVS_SIZE],
        check=True,
    )
print(f"NVS image ready: {NVS_BIN.name} ({NVS_BIN.stat().st_size} bytes)")
print()

# --- 2. Detect the CH340 serial port ------------------------------------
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
    NVS_ADDR, str(NVS_BIN),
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
print(" To change the hotspot: edit wifi_credentials.csv and run this")
print(" script again. No rebuild / recompile needed.")
print("=" * 60)
