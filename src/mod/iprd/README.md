## iprd module
[IPR Daemon](https://github.com/bitcap-co/ipr-daemon) integration.

IPR Daemon (iprd) is an standalone IP report listening backend that listens live on the wire across a facility's network. IP report messages are written to a subscribable TCP stream with a configurable endpoint for easy reading/integration with front-ends/applications.

### Structure
The iprd module consists of the following components:
 - `IPRDListener` - QTcpSocket listener that subscribes to a running IPR Daemon TCP stream and emits signals when new data is available.
 - `IPRDSocket` - QTcpSocket handler for iprd that facilitates sending commands to a running IPR Daemon instance (i.e. sending 'iprd_status' to get the daemon's status/health)
 - `IPRDServiceListener` - QObject-based Zeroconf service listener that discovers running IPR Daemon instances on the network via mDNS/DNS-SD. Emits signals when new services are found/updated/removed.
 - `IPRDController` - High-level state machine that coordinates network monitoring, service discovery, endpoint selection, and the `IPRDListener` lifecycle. It supports discovered and manually configured endpoints, handles suspend/resume and network changes, forwards received reports, and retries failed connections based on current endpoint mode policy.

### Overview

#### The IPRD Controller class
The `IPRDController` class is an "all-in-one" state machine controller that handles coordination between a multitude of individual components to manage the lifecycle of an `IPRDEndpoint` connection over the network for an iprd instance.
The controller holds an `IPRDListener` to subscribe and receive reports from the instance's TCP stream, an `IPRDServiceListener` to discover running iprd instances on the network via mDNS/DNS-SD, and an `mod.networkmonitor.NetworkMonitor` to monitor network connectivity and handle network state transitions/changes.

##### Supported Endpoint Modes
`IPRDEndpointMode` holds the supported endpoint modes for the `IPRDController`.
 - `MANUAL` - Manually configured iprd instance via a socket address (e.g. `<IP>:<PORT>`).
 - `DISCOVERED` - Discovered iprd instances via mDNS/DNS-SD over the network.

##### Manual vs. Discovered Endpoint Recovery Policy
Depending on the method used to connect to an iprd instance ("MANUAL" or "DISCOVERED"), `IPRDController` will use different recovery policies:
  - `MANUAL` - Retries the manual endpoint on failure with exponential backoff. Capped at 30s per attempt.
  - `DISCOVERED` - If the discovered endpoint fails, `IPRDController` will retry the connection with exponential backoff IF the current network remains unchanged. Otherwise, it will try re-discovering over the network for a new endpoint automatically while network is available.

If no network is available (No WiFi/Ethernet or currently not on a private LAN), the current `IPRDController` state is set to `WAITING_FOR_NETWORK` and recovery is paused until network is restored.

##### Detecting Network Changes
`IPRDController` monitors the active network on the host for detected network changes via `mod.networkmonitor.NetworkMonitor`. Network snapshots are taken periodically to retrieve the current network state and a small fingerprint is generated to identify network state transitions.

##### Host Suspend/Resume Policy
`IPRDController` also handles host suspend/resume events, pausing the `IPRDListener` and discovery when the host is suspended and resuming when the host is resumed and TCP network stack is available again.

##### Receiving IP Reports events
`IPRDController` holds the `IPRDListener` for the active endpoint. When an IP report event is received from the listener, it is then forwarded directly from the controller with the `report_received` signal.
