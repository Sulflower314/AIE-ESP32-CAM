"""Verify or flash a complete Level 2 or Level 3 ESP32-CAM image."""

import argparse
from contextlib import ExitStack
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
LEVELS = {2: "level2-face-detection", 3: "level3-face-access"}


def read_images(directory, verify_checksums):
    directory = directory.resolve()
    manifest = directory / "flasher_args.json"
    config = json.loads(manifest.read_text(encoding="utf-8"))
    if config["extra_esptool_args"]["chip"] != "esp32":
        raise ValueError("This board requires an esp32 image.")

    images = {}
    for address, name in config["flash_files"].items():
        image = (directory / name).resolve()
        image.relative_to(directory)
        if not image.is_file():
            raise FileNotFoundError(image)
        images[address] = image
    if len(images) != 3 or not {"bootloader", "partition-table", "app"} <= config.keys():
        raise ValueError("Expected a bootloader, partition table and app image.")
    if verify_checksums:
        lines = (directory / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
        hashes = {name: digest for digest, name in (line.split("  ", 1) for line in lines)}
        for path in (manifest, *images.values()):
            name = path.relative_to(directory).as_posix()
            if sha256(path.read_bytes()).hexdigest() != hashes.get(name):
                raise ValueError(f"Checksum mismatch for {name}.")
    return config, images


def validate_wifi(ssid, password):
    if "\0" in ssid or not 1 <= len(ssid.encode("utf-8")) <= 32:
        raise ValueError("热点名称需为 1–32 字节。")
    if "\0" in password or (password and not 8 <= len(password.encode("utf-8")) <= 63):
        raise ValueError("热点密码需为 8–63 字节。开放网络可留空。")


def create_wifi_image(directory, partition_table, ssid, password):

    table = partition_table.read_bytes()
    for start in range(0, len(table) - 31, 32):
        magic, kind, subtype, offset, size, raw_label, _ = struct.unpack_from(
            "<HBBII16sI", table, start
        )
        if magic == 0x50AA and (kind, subtype) == (1, 2) and raw_label.rstrip(b"\0") == b"nvs":
            break
    else:
        raise ValueError("No NVS partition found in the image.")

    template = directory / "wifi.csv"
    image = directory / "wifi.bin"
    with template.open("w", newline="", encoding="utf-8") as output:
        csv.writer(output).writerows([
            ("key", "type", "encoding", "value"),
            ("wifi_cfg", "namespace", "", ""),
            ("ssid", "data", "string", ssid),
            ("password", "data", "string", password),
        ])
    try:
        subprocess.run(
            [sys.executable, "-m", "esp_idf_nvs_partition_gen", "generate", str(template), str(image), hex(size)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except subprocess.CalledProcessError as error:
        raise ValueError("无法生成 Wi-Fi 配置镜像。请检查控制台依赖和热点设置。") from error
    finally:
        template.unlink(missing_ok=True)
    return hex(offset), image


def select_port():
    from serial.tools.list_ports import comports

    ports = [
        port.device for port in comports()
        if port.vid == 0x1A86 or "CH340" in (port.description or "").upper()
    ]
    if len(ports) == 1:
        return ports[0]
    if ports:
        raise ValueError(f"Multiple CH340 ports found. Select one with --port ({', '.join(ports)}).")
    raise ValueError("No CH340 port found. Connect it or pass an explicit --port.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("level", type=int, choices=LEVELS)
    parser.add_argument("--port", help="Serial port, for example COM5")
    parser.add_argument("--from-build", type=Path, help="Use a local ESP-IDF build directory")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="Validate files without using serial")
    action.add_argument("--wifi-stdin", action="store_true", help="Read Wi-Fi configuration from stdin")
    action.add_argument("--use-ap", action="store_true", help="Reset Wi-Fi NVS to board AP mode")
    args = parser.parse_args()
    directory = args.from_build or (ROOT / LEVELS[args.level] / "firmware/prebuilt")
    try:
        config, images = read_images(directory, verify_checksums=args.from_build is None)
        if config["app"]["file"] != LEVELS[args.level].replace("-", "_") + ".bin":
            raise ValueError(f"The image is for a different level: {config['app']['file']}")
        if args.check:
            print(f"Level {args.level} image verified ({len(images)} flash files).")
            return 0

        port = args.port or select_port()
        with ExitStack() as cleanup:
            if args.wifi_stdin or args.use_ap:
                ssid, password = "", ""
                if args.wifi_stdin:
                    ssid, password = json.loads(sys.stdin.buffer.readline().decode("utf-8"))
                    validate_wifi(ssid, password)
                temporary = cleanup.enter_context(TemporaryDirectory(prefix="aie-flash-"))
                partition = images[config["partition-table"]["offset"]]
                address, image = create_wifi_image(Path(temporary), partition, ssid, password)
                images[address] = image

            print(f"FLASH_CONNECT {port}", flush=True)
            command = [
                sys.executable, "-u", "-m", "esptool", "--chip", "esp32", "--port", port,
                "--baud", "115200", "--before", "no-reset", "--after", "no-reset",
                "write-flash", *config["write_flash_args"],
            ]
            for address, image in images.items():
                command.extend((address, str(image)))
            subprocess.run(command, check=True, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        print("Flash complete. Disconnect IO0 from GND and reset the board.")
        return 0
    except (ImportError, KeyError, OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Flash: {error}\n")


if __name__ == "__main__":
    sys.exit(main())
