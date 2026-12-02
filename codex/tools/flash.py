"""Verify or flash a complete ESP32-CAM door firmware image."""

import argparse
from contextlib import ExitStack
import csv
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import shlex
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
LEVELS = {2: "level2-face-detection", 3: "level3-face-access", 4: "level4-face-management"}
IDF_PYTHON = Path("C:/Espressif/tools/python/v6.1.1/venv/Scripts/python.exe")


ARCHIVE = ROOT / "reference/legacy-level3/flash_args"
LEVEL4_ARCHIVE = ROOT / "reference/legacy-level4/flasher_args.json"
LEVEL4_EXPERIMENT = ROOT / "reference/experimental-level4/flasher_args.json"
# Application images from the original BAT package and the level3-1.0 release.
LEGACY_LEVEL3_DIGESTS = {
    "54590f17ab40cf208d4370196aae680e574085cef538f51b6b82bd924cbc69c3",
    "ddade24a0b0fe5904995c088c2fa8007d96a5ed37c43ce229ad5f438e035975c",
}


def read_app_version(image):
    """Read the version from an ESP-IDF application image."""
    with image.open("rb") as source:
        # ESP-IDF places esp_app_desc_t at the start of the first segment.
        source.seek(24 + 8)
        description = source.read(16 + 32)
    if len(description) != 48 or struct.unpack_from("<I", description)[0] != 0xABCD5432:
        return None
    version = description[16:].split(b"\0", 1)[0].decode("utf-8", errors="replace").strip()
    return version if version.isprintable() else None


def read_images(directory, verify_checksums, manifest_name="flasher_args.json"):
    directory = directory.resolve()
    manifest = directory / manifest_name
    if manifest.name == "flash_args":
        # The original release predates the JSON manifest and ships these three images.
        lines = manifest.read_text(encoding="utf-8-sig").splitlines()
        flags = shlex.split(lines[0])
        files = dict(shlex.split(line) for line in lines[1:] if line.strip())
        roles = {}
        for offset, name in files.items():
            role = {"bootloader.bin": "bootloader", "partition-table.bin": "partition-table"}.get(
                Path(name).name, "app"
            )
            if role in roles:
                raise ValueError("Use flasher_args.json for packages with extra data images.")
            roles[role] = {"offset": offset, "file": name}
        config = {
            "extra_esptool_args": {"chip": "esp32"}, "write_flash_args": flags,
            "flash_files": files, **roles,
        }
    elif manifest.name == "flasher_args.json":
        config = json.loads(manifest.read_text(encoding="utf-8-sig"))
    else:
        raise ValueError("请选择 flasher_args.json 或 flash_args。")
    if config["extra_esptool_args"]["chip"] != "esp32":
        raise ValueError("This board requires an esp32 image.")

    images = {}
    for address, name in config["flash_files"].items():
        image = (directory / name).resolve()
        image.relative_to(directory)
        if not image.is_file():
            raise FileNotFoundError(image)
        images[address] = image
    for role in ("bootloader", "partition-table", "app"):
        entry = config[role]
        if images[entry["offset"]] != (directory / entry["file"]).resolve():
            raise ValueError(f"Firmware manifest mismatch: {role}")
    for role in ("app", "bootloader"):
        with images[config[role]["offset"]].open("rb") as source:
            header = source.read(24)
        if len(header) != 24 or header[0] != 0xE9 or header[12:14] != b"\0\0":
            raise ValueError(f"{role}: expected a classic ESP32 image.")
    flags = config["write_flash_args"]
    if (len(flags) % 2 or any(flag.replace("_", "-") not in
            {"--flash-mode", "--flash-size", "--flash-freq"} for flag in flags[::2])
            or any(not value or value.startswith(("-", "@")) for value in flags[1::2])):
        raise ValueError("Unsupported flash settings in the manifest.")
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


def imported_firmware_level(manifest):
    config, images = read_images(manifest.parent, False, manifest.name)
    with images[config["app"]["offset"]].open("rb") as image:
        if file_digest(image, "sha256").hexdigest() in LEGACY_LEVEL3_DIGESTS:
            return 3
    return None


def wifi_partition(partition_table):
    table = partition_table.read_bytes()
    for start in range(0, len(table) - 31, 32):
        magic, kind, subtype, offset, size, raw_label, _ = struct.unpack_from(
            "<HBBII16sI", table, start
        )
        if magic == 0x50AA and (kind, subtype) == (1, 2) and raw_label.rstrip(b"\0") == b"nvs":
            return offset, size
    return None


def create_wifi_image(directory, size, ssid, password):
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
    return image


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


def esptool_runtime():
    # Match the working ESP-IDF BAT on this machine. Keep the project venv
    # usable on PCs that only have the door console installed.
    if IDF_PYTHON.is_file():
        command = [str(IDF_PYTHON), "-u", "-m", "esptool"]
        try:
            probe = subprocess.run(
                [*command, "version"], capture_output=True, timeout=5,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
        else:
            if probe.returncode == 0:
                return str(IDF_PYTHON), "460800"
    return sys.executable, "115200"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("level", type=int, choices=LEVELS, nargs="?")
    parser.add_argument("--port", help="Serial port, for example COM5")
    parser.add_argument("--manual-reset", action="store_true", help="Wait for a manual reset into download mode")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--from-build", type=Path, help="Use a local ESP-IDF build directory")
    source.add_argument("--package", type=Path, help="Use the selected ESP32 firmware manifest")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="Validate files without using serial")
    action.add_argument("--wifi-stdin", action="store_true", help="Read Wi-Fi configuration from stdin")
    action.add_argument("--use-ap", action="store_true", help="Reset Wi-Fi NVS to board AP mode")
    args = parser.parse_args()
    if args.package:
        manifest = args.package.resolve()
    elif args.level:
        directory = args.from_build or ROOT / LEVELS[args.level] / "firmware/prebuilt"
        manifest = directory.resolve() / "flasher_args.json"
    else:
        parser.error("Select a level or --package.")
    directory = manifest.parent
    try:
        checksums = (not args.from_build and not args.package) or (directory / "SHA256SUMS.txt").is_file()
        config, images = read_images(directory, checksums, manifest.name)
        if args.level and config["app"]["file"] != LEVELS[args.level].replace("-", "_") + ".bin":
            raise ValueError(f"The image is for a different level: {config['app']['file']}")
        if args.check:
            print(f"{config['app']['file']} verified ({len(images)} flash files).")
            return 0

        port = args.port or select_port()
        with ExitStack() as cleanup:
            nvs = wifi_partition(images[config["partition-table"]["offset"]])
            if nvs:
                offset, size = nvs
                for address, image in list(images.items()):
                    start = int(address, 0)
                    end = start + image.stat().st_size
                    if start == offset and end <= offset + size:
                        del images[address]  # Wi-Fi mode controls this partition, even for imported packages.
                    elif start < offset + size and end > offset:
                        raise ValueError(f"{image.name} overlaps the Wi-Fi NVS partition.")
            if args.wifi_stdin or args.use_ap:
                if not nvs:
                    raise ValueError("No NVS partition found in the image.")
                ssid, password = "", ""
                if args.wifi_stdin:
                    ssid, password = json.loads(sys.stdin.buffer.readline().decode("utf-8"))
                    validate_wifi(ssid, password)
                temporary = cleanup.enter_context(TemporaryDirectory(prefix="aie-flash-"))
                images[hex(offset)] = create_wifi_image(Path(temporary), size, ssid, password)

            python, baud = esptool_runtime()
            print(f"FLASH_CONNECT {port}", flush=True)
            print(f"esptool Python: {python} | Port: {port} | Baud: {baud}", flush=True)
            print(f"Firmware: {directory / config['app']['file']}", flush=True)
            command = [python, "-u", str(Path(__file__).with_name("esp_writer.py").resolve())]
            if args.manual_reset:
                command.append("--manual-reset")
            command.extend([port, baud, *config["write_flash_args"]])
            for address, image in images.items():
                command.extend((address, str(image)))
            result = subprocess.run(
                command, cwd=directory.resolve(),
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            )
            if result.returncode:
                return result.returncode
        print("Flash complete. Disconnect IO0 from GND and reset the board.")
        return 0
    except (ImportError, IndexError, TypeError, KeyError, OSError, ValueError) as error:
        parser.exit(1, f"Flash: {error}\n")


if __name__ == "__main__":
    sys.exit(main())
