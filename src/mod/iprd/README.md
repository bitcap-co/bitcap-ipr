## iprd module
[IPR Daemon](https://github.com/bitcap-co/ipr-daemon) integration.

### Overview
IPR Daemon (iprd) is an standalone IP report listening backend that listens live on the wire across a facility's network. IP report messages are written to a subscribable TCP stream with a configurable endpoint for easy reading/integration with front-ends/applications.

### Structure
The iprd module consists of the following components:
 - `IPRDListener` - QTcpSocket listener that subscribes to a running IPR Daemon TCP stream and emits signals when new data is available.
 - `IPRDSocket` - QTcpSocket handler for iprd that facilitates sending commands to a running IPR Daemon instance (i.e. sending 'iprd_status' to get the daemon's status/health)
 - `IPRDServiceListener` - QObject-based Zeroconf service listener that discovers running IPR Daemon instances on the network via mDNS/DNS-SD. Emits signals when new services are found/updated/removed.
 - `IPRDController` - High-level state machine that coordinates network monitoring, service discovery, endpoint selection, and the `IPRDListener` lifecycle. It supports discovered and manually configured endpoints, handles suspend/resume and network changes, forwards received reports, and retries failed connections based on current endpoint mode policy.

### Connecting to iprd instances
iprd instances can be discovered automatically via mDNS/DNS-SD over the network (if the `-mdns` flag is enabled) with `IPRDServiceListener` or manually configured via a socket address (e.g. `<IP>:<PORT>`). Default port is `7788`.

### Receiving IP reports from iprd
`IPRDListener` subscribes to the iprd instance's TCP stream via the `iprd_subscribe` command.
Once subscribed, `IPRDListener` emits the `report` signal when an new IP report event is received.

Innately, `IPRDListener` keeps the TCP connection open as long as the iprd instance is alive via an keep-alive enabled TCP socket or until explicitly stopped with `stop()`.


### Sending TCP Commands to iprd
`IPRDSocket` is a TCP socket handler for sending "one-shot" TCP commands to an running iprd instance. Available commands:
  - `iprd_status` - Get the daemon's current status/health.

Use `send_command` to send a `TCPRequest` command to the configured iprd instance. Returns a `TCPResponse`.

`IPRDSocket` also has `status()` method to send the `iprd_status` command and return the response as a direct `ManagerStatus` object.

### IPRDController
`IPRDController` is a high-level state machine for managing an active `IPRDEndpoint`. It coordinates network monitoring, service discovery, endpoint selection, and the `IPRDListener` lifecycle.

#### Detecting Network Changes
`IPRDController` monitors the active network on the host for detected network changes via `mod.networkmonitor.NetworkMonitor`. Network snapshots are taken periodically to retrieve the current network state and a small fingerprint is generated to identify network state transitions.

#### Manual vs. Discovered Endpoint Recovery Policy
Depending on the method used to connect to an iprd instance ("MANUAL" or "DISCOVERED"), `IPRDController` will use different recovery policies:
  - `MANUAL` - Retries the manual endpoint on failure with exponential backoff. Capped at 30s per attempt.
  - `DISCOVERED` - If the discovered endpoint fails, `IPRDController` will retry the connection with exponential backoff IF the current network remains unchanged. Otherwise, it will try re-discovering over the network for a new endpoint automatically while network is available.

If no network is available (No WiFi/Ethernet or currently not on a private LAN), the current `IPRDController` state is set to `WAITING_FOR_NETWORK` and recovery is paused until network is restored.

#### Host Suspend/Resume Policy
`IPRDController` also handles host suspend/resume events, pausing the `IPRDListener` and discovery when the host is suspended and resuming when the host is resumed and TCP network stack is available again.

#### Receiving IP Reports
`IPRDController` holds the `IPRDListener` for the active endpoint. When an IP report event is received from the listener, it is then forwarded directly from the controller with the `report_received` signal.
