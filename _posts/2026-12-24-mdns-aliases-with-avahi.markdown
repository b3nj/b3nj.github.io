---
layout: post
title: "mDNS aliases with Avahi: one server, several .local names"
date: 2026-12-24
categories: [homelab]
tags: [avahi, mdns, debian, systemd, caddy, docker]
---

A server running Avahi answers to `hostname.local`. Once you host several web services on it, you might want one name per service: `paperless.local`, `adguard.local`, `logs.local`.
No DNS zone required.

## Install

```sh
sudo apt install avahi-daemon avahi-utils
```

## Try an alias

```sh
avahi-publish -a -R paperless.local 192.168.1.10
```

- `-a` publishes an address record.
- `-R` skips the reverse (PTR) record. Your IP already has one for the real hostname, so without it you get a name collision.

The alias lives as long as the command runs. From another machine:

```sh
ping paperless.local
```

## Make it permanent with a systemd template

Store the server IP (use a static address or a DHCP reservation):

```sh
echo "HOST_IP=192.168.1.10" | sudo tee /etc/default/avahi-alias
```

Create `/etc/systemd/system/avahi-alias@.service`:

```ini
[Unit]
Description=mDNS alias %i
Requires=avahi-daemon.service
After=avahi-daemon.service network-online.target
Wants=network-online.target
PartOf=avahi-daemon.service

[Service]
EnvironmentFile=/etc/default/avahi-alias
ExecStart=/usr/bin/avahi-publish -a -R %i ${HOST_IP}
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

`%i` is whatever follows the `@`, so one unit file serves every alias.

```sh
sudo systemctl daemon-reload
for name in paperless adguard logs; do
  sudo systemctl enable --now "avahi-alias@$name.local.service"
done
```

Remove one:

```sh
sudo systemctl disable --now avahi-alias@logs.local.service
```

## Route each name to its service

mDNS only resolves a name to an IP. A reverse proxy picks the service from the name. With Caddy running in the same Docker network as the services:

```
paperless.local {
	tls internal
	reverse_proxy paperless:8000
}

adguard.local {
	tls internal
	reverse_proxy adguard:80
}

logs.local {
	tls internal
	redir / /select/vmui/
	reverse_proxy victorialogs:9428
}
```

Public CAs such as Let's Encrypt don't issue certificates for `.local`, hence `tls internal`. Trust Caddy's root certificate on your clients to avoid warnings:

```sh
docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt .
```

## Troubleshooting

```sh
systemctl list-units 'avahi-alias@*'
journalctl -u avahi-alias@paperless.local.service
avahi-resolve -n paperless.local
```

| Symptom | Likely cause |
|---|---|
| Name doesn't resolve | Unit not running, UDP 5353 filtered, or client on another VLAN |
| TLS "internal error" with Caddy | No Caddy site block loaded for that name |
| 502 Bad Gateway | Name and proxy work, backend isn't listening on that port |

## Limits

- mDNS stays on the local link. Crossing VLANs needs an mDNS reflector.
- Stick to single-label names: `paperless.local`, not `paperless.server.local`.
- Client support varies, notably on older Android versions.
