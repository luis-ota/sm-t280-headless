# Tailscale, monitoring and Docker/Coolify

## Tailscale

Alpine's `tailscale` 1.76.6 works, with three adjustments for Linux 3.10:

1. The packaged OpenRC service fails with `Could not parse iab`: it drops capabilities to ambient sets, which 3.10 lacks. `rootfs/etc/init.d/tablet-tailnet` runs `tailscaled` as root without capability tricks.
2. There is no nf_tables. Install `iptables-legacy` and expose it as `iptables` (symlinks in `/usr/local/sbin`). Otherwise tailscaled dies with `exec: "iptables": executable file not found`.
3. Even then, rule checks fail (`Couldn't load target 'standard'`), so run `tailscale set --netfilter-mode=off`. Tailnet traffic works; Tailscale just doesn't manage host firewall rules.

```sh
doas tailscale up --hostname=tablet --accept-dns=false --operator=$USER
doas tailscale set --netfilter-mode=off
```

Disable key expiry for the node in the admin console if it should stay connected.

## Docker: stock kernel versus rebuilt kernel

The original vendor configuration was checked with Moby's
`contrib/check-config.sh` against `/proc/config.gz`. It lacked:

- **Namespaces:** `NAMESPACES`, `NET_NS`, `PID_NS`, `IPC_NS`, `UTS_NS`, `USER_NS`. Only the mount namespace exists.
- **cgroups:** `MEMCG`, `CGROUP_DEVICE`, `CPUSETS`, `CGROUP_PIDS`. Only cpu, cpuacct, freezer and debug exist.
- **Networking:** `VETH`, `BRIDGE`, `BRIDGE_NETFILTER`, `IP_NF_NAT`, `NETFILTER_XT_MATCH_ADDRTYPE`.
- **Other:** `POSIX_MQUEUE`, `OVERLAY_FS` (overlayfs only landed in 3.18).

Podman, crun and LXC require the same namespaces. This list describes the
original configuration, not the current rebuilt kernel.

### Verified rebuilt-kernel status (2026-12-01)

Linux 3.10.108 with the additional container options now runs Docker 27.3.1
on ARMv7. A small ARMv7 Alpine container completed with `--network none` in
the earlier kernel validation. The current inspection confirmed:

- The manually started daemon uses `/run/docker-experiment/docker.sock`,
  `/var/lib/docker-experiment`, cgroup v1 and the `vfs` storage driver.
- Bridge creation, Docker iptables management, IP masquerading and IP
  forwarding are disabled. This is an isolated experiment, **not a validated
  general-purpose container host**.
- Docker Compose is absent. There is no claim that the default Docker socket
  or automatic daemon startup works.
- Root storage has approximately 775 MiB available on a 1.7 GiB filesystem.
  `vfs` copies layers and is inappropriate for casually deploying large images
  into that space.

Do not restart the experimental daemon, change networking, flash, or reboot
as part of monitoring setup.

### Coolify integration remains blocked

The inspected Coolify installation runs **4.7.10**, using helper **1.0.19**
and Sentinel **1.1.5**. Registry manifest inspection found Linux `amd64` and
`arm64` images, but **no `arm/v7` image** for either helper or Sentinel.
ARM64 binaries cannot run on this 32-bit ARMv7 tablet. No tablet server entry
was present in the inspected Coolify server inventory.

The official [self-hosting requirements](https://coolify.io/docs/get-started/installation)
also specify amd64 or arm64. Running one Alpine container does not establish
Coolify compatibility. Do not fake server validation, rebuild unsupported
helpers, or deploy standalone applications as a workaround without explicit
approval.

A genuine 32–64 GB microSD could address image/storage capacity later, but
does **not** fix ARMv7 helper support, missing Compose or unvalidated Docker
networking. That card is not installed yet. Do not rely on the counterfeit
card, format a future card, or migrate Docker data prematurely. After a genuine
card arrives, capacity verification, a verified backup, mount/data-root design,
and an approved migration can be planned separately. Architecture compatibility
must still be resolved before any Coolify deployment.

## Lightweight monitoring

The official `node_exporter` 1.10.0 linux-armv7 binary runs under OpenRC,
as `nobody`, bound only to the configured Tailscale address. CPU, memory
counters, load, uptime, disk I/O and network counters are available. Some
native collectors cannot consume this vendor kernel's interfaces:

- `MemAvailable` is absent from `/proc/meminfo`. A dashboard can prefer the
  native metric and fall back to `MemFree + Buffers + Cached + SReclaimable -
  Shmem`. This is an **estimate**, not the kernel's exact MemAvailable algorithm.
- The filesystem collector rejects vendor `/proc/self/mountinfo` records.
- One thermal zone returns `EINVAL`; the other identifies the **battery**,
  not the CPU. Do not label battery temperature as CPU temperature.
- A charger attribute returns `EINVAL` and breaks the native power supply
  collector. Battery `capacity`, `temp`, `voltage_now` and `status` can be read
  independently. Vendor `current_now` units were not established, so current
  and power are deliberately not exported.

`tools/node-exporter-compat-metrics` supplements these failures using the
existing exporter's textfile collector. It emits root filesystem size/free/
available bytes from `statfs`, battery percentage, temperature in Celsius,
voltage in volts, battery status, and a collection timestamp. Failed sensor
reads are omitted rather than replaced by zero. The file is atomically
replaced in `/run/node-exporter/textfile`, avoiding periodic flash writes.

The provided OpenRC service refreshes the file at startup and every 60 seconds
through the existing supervisor's healthcheck hook. It does not start another
daemon, enable global cron maintenance, or change Docker/Tailscale. Collection
failure preserves the previous sample and does not restart the exporter.
Dashboard compatibility queries must reject samples older than 180 seconds.
Native collector failures remain visible instead of being disguised as success.

Install the script as `/usr/local/bin/node-exporter-compat-metrics` with mode
`0755` before using `rootfs/etc/init.d/node-exporter`. Configure
`listen_address` in `/etc/conf.d/node-exporter` with the device's actual
Tailscale IP and port 9100; the default remains loopback-only. Back up the
existing service and configuration, verify checksums, validate shell syntax,
then restart **only** node-exporter. Confirm successful textfile scraping and
an advancing collection timestamp.

Tests: `uv run tools/test_compat_metrics.py`. The tests cover units, reserved
filesystem blocks, missing sensors, atomic replacement and preserving the
previous sample on collection failure.

### Outage alerts

The existing Prometheus target uses `job="node", host="tablet"`. The existing
Grafana host-down rule evaluates `up{job="node"} == bool 0` with a three-minute
pending period, includes the tablet, is not paused, and routes directly to the
existing Telegram receiver. Actual evaluation showed all four hosts normal,
with healthy rule evaluation and no silences. Do not remove the tablet from
that job or downgrade its outage alerts.

Existing Telegram notification counters show previous sends. This verifies
configuration and evaluation, **not a newly forced tablet-outage delivery
test**. No outage was deliberately induced, no contact test was sent, and no
alert routing was modified. If stronger end-to-end delivery evidence is needed,
coordinate a clearly labelled notification test rather than taking SSH or the
tailnet down.

## Power

Estimated wall power: ~1.2 W idle with the screen off, ~2.5 W with the tmux mirror on, ~4.5 W with the LLM generating continuously (charger losses included). That is roughly 1–3 kWh per month. Keeping a Li-ion tablet at 100% charge 24/7 ages the battery; check it for swelling.
