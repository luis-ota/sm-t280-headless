# Wi-Fi (Spreadtrum SC2331 / Marlin)

The port's kernel config has `CONFIG_SPRDWL` off, which looks like "no Wi-Fi driver". That option belongs to a different chip. This tablet uses **SC2331**, driver `drivers/net/wireless/sc2331`, which the kernel config builds as a module (`CONFIG_SC2331=m`), and the module file is named `sprdwl.ko`.

Loading the module alone fails with `sdio is not ready`: the chip must first be booted.

## Bring-up sequence

1. Power on via `/dev/power_ctl` ioctls.
2. Over **UART** (`/dev/ttyS0`, 115200 8N1): handshake, `CONNECT`, upload `sc2331_fdl.bin` (HDLC framing, CRC-16/0x1021).
3. Over **SDIO** (`/dev/download`): `GETCHIPID` (expect `0x2331xx`), upload `sc2331_fw.bin`, `EXEC`.
4. Send the **RF calibration**: `connectivity_configure.ini` + this tablet's `connectivity_calibration.back.ini`, packed with the vendor loader's field tables.
5. `insmod sprdwl.ko` → `wlan0` and `p2p0` appear.

The loader that implements this is `wcn-loader.py` from <https://github.com/jjjpanda/sm-t280> (tested at commit `f0c3e9e52c3ebf7f5d058065011dc2912eb227e1`). That repository has no license, so it is **not** copied here; download it yourself. It verifies the SHA-256 of every input.

## Inputs (never commit these)

| File | Source |
| --- | --- |
| `sc2331_fdl.bin`, `sc2331_fw.bin`, `connectivity_configure.ini` | `proprietary/etc/` in <https://github.com/underscoremone/proprietary_vendor_samsung_gtexswifi> |
| `compiledsprdwl.ko` | `wifi/` in <https://github.com/19atlas/samsung-gtexswifi-pmos> (vermagic `3.10.108`, matches the v24.12 kernel) |
| `connectivity_calibration.back.ini` | **Your** tablet's `prodnv` partition (read-only `debugfs dump`) |
| `factory-mac.txt` | **Your** tablet's `efs` partition, `/wifi/.mac.info` |
| `loader-rf-tables.json` | Extracted from the vendor `download` binary with `tools/inspect-rf-tables.py` |

```sh
debugfs -R "dump /connectivity_calibration.back.ini private/wcn/connectivity_calibration.back.ini" prodnv.img
debugfs -R "dump /wifi/.mac.info private/wcn/factory-mac.txt" efs.img
uv run --with pyelftools tools/inspect-rf-tables.py download.bin private/wcn/loader-rf-tables.json
```

`inspect-rf-tables.py` parses ELF data only. It never executes the Android binary, and it validates 80 config + 53 calibration records with ordered offsets.

Layout on the tablet:

```
/usr/local/lib/sm-t280-wcn/
  wcn-loader.py
  compiledsprdwl.ko
  private/wcn/{sc2331_fdl.bin,sc2331_fw.bin,connectivity_configure.ini,
               connectivity_calibration.back.ini,loader-rf-tables.json,factory-mac.txt}
```

## Services

| Service | Role |
| --- | --- |
| `sm-t280-wcn` | Restores the factory MAC file the driver reads (`/data/misc/wifi/wifimac.txt`), runs the loader, brings `wlan0` up |
| `tablet-wifi` | `wpa_supplicant` on `wlan0` with `/etc/wpa_supplicant/wifi.conf` (FIFO priority, see below) |
| `dhcpcd` | `rootfs/etc/dhcpcd.conf` restricts it to `wlan0`, so USB recovery networking is untouched |

## Credentials without exposing them

If your computer is already on the network, `host/configure-wifi-secret.py` reads the saved NetworkManager credential, derives the WPA PSK in memory, and streams it over SSH into a root-only file on the tablet:

```sh
uv run host/configure-wifi-secret.py --ssid "YourNetwork" --host tablet-usb
```

## Known driver quirks

- **Scan race:** `wlan_cfg80211_scan` records the scan request only after the synchronous firmware command returns, so a fast completion is dropped and `iw scan` times out. Running the caller at real-time priority avoids it: `rootfs/usr/local/sbin/wifi-scan` (`chrt -f 95 iw dev wlan0 scan`), and `tablet-wifi` runs `wpa_supplicant` the same way.
- Changing the MAC with `ip link set address` is unsupported (`ioctl 0x8924`); the driver reads it from `wifimac.txt` at init.
- 2.4 GHz only. Under very long uptimes the link stalled once and `wpa_supplicant` would not stop; a reboot recovered the chip.
