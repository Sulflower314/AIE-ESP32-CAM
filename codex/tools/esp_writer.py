"""Connect before writing so a handshake retry cannot repeat a partial flash."""

import argparse
import sys

import esptool
from esptool.targets import ESP32ROM
from esptool.util import FatalError


def write(port, baud, manual, arguments):
    # A shorted IO0 and a board reset may already have put the ROM into download
    # mode. Try that state before toggling RTS/DTR as the original BAT does.
    modes = [("no-reset", 25)] if manual else [
        ("no-reset", 2), ("default-reset", 7), ("no-reset", 25),
    ]
    for index, (mode, attempts) in enumerate(modes):
        with ESP32ROM(port, baud=115200) as esp:
            if mode == "no-reset" and attempts == 25:
                print("FLASH_WAIT_RESET", flush=True)
            try:
                esp.connect(mode=mode, attempts=attempts)
            except FatalError as error:
                if index == len(modes) - 1:
                    raise
                print(f"Handshake: {error}", flush=True)
                continue
            esptool.main(["--chip", "esp32", "--baud", baud, "--after", "hard-reset",
                          "write-flash", *arguments], esp=esp)
            return


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manual-reset", action="store_true")
    parser.add_argument("port")
    parser.add_argument("baud")
    parser.add_argument("images", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        write(args.port, args.baud, args.manual_reset, args.images)
    except (FatalError, OSError) as error:
        sys.exit(f"Flash: {error}")
