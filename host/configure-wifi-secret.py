"""Copy a Wi-Fi credential saved in NetworkManager to the tablet without printing it.

The passphrase is read from the host's active NetworkManager connection,
converted in memory to a WPA PSK (PBKDF2), and streamed over SSH into a
root-only wpa_supplicant file on the tablet. Nothing is written locally.

Usage:
    uv run host/configure-wifi-secret.py --ssid MyNetwork [--host tablet-usb]
"""

import argparse
import hashlib
import re
import subprocess

parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument("--ssid", required=True, help="SSID of the network the host is connected to")
parser.add_argument("--host", default="tablet-usb", help="SSH destination for the tablet (default: tablet-usb)")
parser.add_argument("--interface", default="wlan0", help="host Wi-Fi interface (default: wlan0)")
args = parser.parse_args()


def nm_value(field, *, device=False, connection=None, secret=False):
    command = ["nmcli", "--escape", "no"]
    if secret:
        command.append("--show-secrets")
    command.extend(["--get-values", field])
    command.extend(["device", "show", args.interface] if device else ["connection", "show", connection])
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode:
        raise SystemExit("NetworkManager could not provide the requested field; no credential was printed.")
    return result.stdout.removesuffix("\n")


connection = nm_value("GENERAL.CON-UUID", device=True)
if not re.fullmatch(r"[0-9a-fA-F-]{36}", connection):
    raise SystemExit("No valid active Wi-Fi connection UUID was found.")
if nm_value("802-11-wireless.ssid", connection=connection) != args.ssid:
    raise SystemExit("The active Wi-Fi connection does not match the requested SSID.")
credential = nm_value("802-11-wireless-security.psk", connection=connection, secret=True)
if re.fullmatch(r"[0-9a-fA-F]{64}", credential):
    psk = credential.lower()
elif 8 <= len(credential.encode("utf-8")) <= 63:
    psk = hashlib.pbkdf2_hmac("sha1", credential.encode("utf-8"), args.ssid.encode("utf-8"), 4096, 32).hex()
else:
    raise SystemExit("The saved Wi-Fi credential was unavailable or invalid; no credential was printed.")

ssid = args.ssid.replace("\\", "\\\\").replace('"', '\\"')
config = (
    "ctrl_interface=DIR=/run/wpa_supplicant GROUP=wheel\n"
    "update_config=0\n"
    "ap_scan=1\n"
    "p2p_disabled=1\n"
    "network={\n"
    f'    ssid="{ssid}"\n'
    f"    psk={psk}\n"
    "    key_mgmt=WPA-PSK\n"
    "    proto=RSN\n"
    "    pairwise=CCMP\n"
    "    group=CCMP\n"
    "}\n"
)
remote = (
    "doas sh -c 'umask 077; mkdir -p /etc/wpa_supplicant; "
    "cat > /etc/wpa_supplicant/wifi.conf; "
    "chmod 600 /etc/wpa_supplicant/wifi.conf'"
)
result = subprocess.run(
    ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", args.host, remote],
    input=config, text=True, capture_output=True, check=False,
)
if result.returncode:
    raise SystemExit("Credential transfer failed; no credential was printed.")
print("Wi-Fi credential transferred to /etc/wpa_supplicant/wifi.conf (root-only). No local secret file was created.")
