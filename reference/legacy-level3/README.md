# Legacy Level 3 Firmware

This is the original `level3-1.0` firmware built from board source baseline
`d86b3623d54bb3342d9779fdc47ba6e41d03fe9e` with ESP-IDF 6.1.1. It is kept
for rollback on the existing ESP32-CAM with the original partition layout.
The main project uses the newer firmware in each level folder.

In this directory, after attaching the original board in download mode, use
the ESP-IDF PowerShell and substitute the serial port.

```powershell
python -m esptool --chip esp32 --port COM5 --baud 115200 --before no-reset --after no-reset write-flash "@flash_args"
```

This writes the bootloader, partition table and application. Existing Wi-Fi
NVS credentials are preserved. The archive's restored face database is kept
under the Level 3 `data` folder as `archive-faces.json`.
