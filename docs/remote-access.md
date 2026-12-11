# Remote access via Tailscale (phone + laptop, no public exposure)

The whole stack is LAN-only by design (`192.168.1.10`, no port forwards).
Tailscale puts your phone/laptop on the same private network from anywhere.

## 1. Install on gpu-host (Arch)

```bash
sudo pacman -S tailscale
sudo systemctl enable --now tailscaled
sudo tailscale up
tailscale ip -4   # note the 100.x address, e.g. 100.64.0.3
```

Do the same on your phone (App Store / Play Store) and laptop — same
Tailscale account, and they can all reach each other.

## 2. Use the services over the tailnet

Replace the LAN IP with the tailnet IP; everything else is identical:

- Dashboard: `http://100.64.0.3:8888`
- Forge: `http://100.64.0.3:7860`
- Chat/voice services: same ports as in
  [`services.md`](services.md#3-service-quick-reference).

UFW already allows these ports on LAN; allow the tailnet interface too:

```bash
sudo ufw allow in on tailscale0 to any port 7860,8001,8080:8081,8880:8882,8888 proto tcp
```

## 3. What NOT to do

- Do **not** use Tailscale Funnel to publish the dashboard publicly — it has
  no auth and toggles GPU workloads. Tailnet-only.
- The dashboard has no login; anyone on your tailnet can start/stop
  services. Only invite devices you control (admin console → Machines).

## 4. Verify

From your phone (Wi-Fi off, tailnet on): open the dashboard URL. Same
cards, same VRAM guard, no SSH tunnel needed.
