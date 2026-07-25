# XIAO ESP32-C3 — Flash / boot loop fix

## Error you saw

```
partition 3 invalid - offset 0x340000 size 0x330000 exceeds flash chip size 0x400000
Failed to verify partition table
```

The **Seeed XIAO ESP32-C3 has 4 MB flash** (`0x400000`). Your Arduino **Partition Scheme** was set for a larger board (8 MB+), so the chip boot-loops forever. This is **not** a sensor-code bug.

## Fix in Arduino IDE (do this before re-upload)

1. **Board:** `Seeed XIAO ESP32C3` (or `ESP32C3 Dev Module` if Seeed package missing)
2. **Flash Size:** `4MB (32Mb)`
3. **Partition Scheme:** pick one that fits 4 MB, for example:
   - **Recommended:** `Minimal SPIFFS (1.9MB APP with OTA/190KB SPIFFS)`
   - or: `Huge APP (3MB No OTA/1MB SPIFFS)`
   - or: `Default 4MB with spiffs (1.2MB APP/1.5MB SPIFFS)`
4. **Do NOT use:** `16M Flash`, `Large SPIFFS`, or any scheme for 8 MB / 16 MB boards
5. **Tools → Erase All Flash Before Sketch Upload:** `Enabled` (once, to clear bad partition table)
6. Upload `sensor_code.ino` again

After a good flash you should see:

```
XIAO ESP32-C3 Multi-Sensor System Starting...
```

—not repeated `ESP-ROM` / `partition table error` lines.

## If it still boot-loops

1. Hold **BOOT**, tap **RESET**, release **BOOT** (download mode)
2. Upload again with **Erase All Flash** enabled
3. Confirm **USB cable** is data-capable (not charge-only)

## Note on SPIFFS

`sensor_code.ino` serves the web dashboard from **inline HTML** (no SPIFFS files). SPIFFS was removed so you can use a smaller partition scheme with more room for the app.
