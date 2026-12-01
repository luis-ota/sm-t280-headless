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

## Docker: what the kernel is missing

Checked with moby's `contrib/check-config.sh` against `/proc/config.gz`:

- **Namespaces:** `NAMESPACES`, `NET_NS`, `PID_NS`, `IPC_NS`, `UTS_NS`, `USER_NS`. Only the mount namespace exists.
- **cgroups:** `MEMCG`, `CGROUP_DEVICE`, `CPUSETS`, `CGROUP_PIDS`. Only cpu, cpuacct, freezer and debug exist.
- **Networking:** `VETH`, `BRIDGE`, `BRIDGE_NETFILTER`, `IP_NF_NAT`, `NETFILTER_XT_MATCH_ADDRTYPE`.
- **Other:** `POSIX_MQUEUE`, `OVERLAY_FS` (overlayfs only landed in 3.18).

podman, crun and LXC need the same namespaces. Coolify validates servers by installing and checking Docker, and documents amd64/arm64 only, so the tablet cannot be a Coolify server with this kernel.

A rebuilt kernel with these options (and an overlayfs backport, or the `vfs` driver on external storage) is being explored separately.

## Lightweight monitoring

What works today is the official `node_exporter` linux-armv7 release (Go 1.24 supports Linux ≥ 3.2), run by OpenRC and bound only to the Tailscale address, then scraped by an existing Prometheus. Collectors such as `pressure` (PSI, 4.20+) won't produce data.

## Power

Estimated wall power: ~1.2 W idle with the screen off, ~2.5 W with the tmux mirror on, ~4.5 W with the LLM generating continuously (charger losses included). That is roughly 1–3 kWh per month. Keeping a Li-ion tablet at 100% charge 24/7 ages the battery; check it for swelling.
