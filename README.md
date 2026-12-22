## BitCap IPReporter

## A cross-platform IP Reporter tool for Antminer, Whatsminer, and IceRiver ASICs.

![BitCap IPReporter running on Windows](/.github/imgs/ipr.png)

*BitCap IPReporter running on Windows*


## What's Included
 - Listen for IP Report messages from Antminers, Icerivers, Whatsminers all concurrently.
   - With additional support for:
      - Hammer
      - Volcminer
      - Sealminer
      - Elphapex
      - Goldshell
      - Auradine
      - IBeLink
      - and more on the way!
 - Fully dynamic listening
    - Select what miners to listen for at any time!
    - Listen filtering to ONLY allow specified miners.
 - System Tray support!
 - Check for updates and download/install new releases right from the app!
 - Miner API support including some custom firmwares (Vnish, LuxOS).
 - Use "alternative" (non-default) passwords for miner authentication.
 - Custom "ID Table" view for retrieving identifying information from received miners.
    - Table view for displaying more identifying data like miner type, model, serial number, firmware, pool info, etc.
    - Import/Export table as .CSV.
    - Locate miners by blinking.
  - Support for miner control actions: Start/Stop/Restart/Reboot and more!
 - Miner configuration such as updating pool settings, password authentication, and firmware updates.


## Requirements
A workstation/PC connected to the same local network (LAN) as the miners.

> [!NOTE]
> For WhatsMiners on DHCP, need to be plugged in to same VLAN/network as miner.


## Installation
The BitCap IPReporter (later referred to as IPR) is supported on Debian-flavored Linux (x64), Windows 10/11 (x64), and MacOS (x64/ARM).

Download the latest installer for your OS and Arch from [Releases](https://github.com/bitcap-co/bitcap-ipr/releases).

Portable artifacts are also available!

## Updating
IPR can check GitHub for new releases from **Help -> "Check for Updates"**. To check automatically on launch, enable **"Check for Updates on Startup"** under Settings -> General.

When a newer release is available, IPR downloads the correct binary for your OS and architecture and installs it:
 - **Windows:** runs the installer silently and relaunches the app.
 - **Linux (.deb):** installs via `dpkg` (you'll be prompted for your password) and offers to restart.
 - **MacOS:** opens the downloaded `.dmg` to install manually.

If no matching binary is found for your platform, IPR opens the release page in your browser instead.

## Usage
To start listening with IPR, simply press the "Start" button!
The app will automatically start listening for all supported miners by default. This can be freely adjusted as needed in the "Listener Configuration" section in Settings.

Press the "IP Report" button on the miner and a IP confirmation window should show detailing the IP & MAC addresses.


### API Setup
When using the ID Table, IPR will automatically gather miner data from it's API.

By default, it will use the default authentication. If you have an alternative password set, you can supply it to the IP Reporter by going to the API tab in Settings -> "Settings..." from the menubar.
> [!NOTE]
> On MacOS, go to "Preferences..." (Command + ,)


## Further Configuration
IPR supports various configuration settings to customize the behavior to your liking. See [Configuration](./CONFIGURATION.md) for more information on all the available settings.

#### Choosing a Listening Backend
BitCap IPR already supports IP report listening out-of-the-box. It listens for IP reports directly from the currently connected network(s) from the desktop/host via UDP sockets designated for each miner type/make. This is the default listening backend and does not require any additional setup.
> [!NOTE]
> For the best results, ensure that the desktop/host is connected to the same LAN as the miners.

However, this does have its limitations. For more complex network configurations or to ensure accessibility for all connected miners across a facility/LAN, you may want to use [IPR Daemon](https://github.com/bitcap-co/ipr-daemon), a dedicated daemon that listens for IP reports live "on-the-wire" and can be hosted on a multitude of devices.

#### Using IPR Daemon with BitCap IPR
BitCap IPR has built-in integration with the IPR Daemon (later referred as "iprd"). 
1. Once the iprd instance is running, Go to the "IPR Daemon" section in the "General" tab (Settings -> "Settings..." from the menubar) and check the "Enable IPR Daemon backend" option. This will override the default listening backend and use the iprd instance instead.
2. If the iprd instance was configured with the `-mdns` flag, you can use the "Auto-Discover" option to automatically detect the running iprd instance on the network. OR you can manually enter the socket address of the iprd instance (e.g. `<IP>:<PORT>`).
3. Simply click "Save" and click "Start" to start listening over the network!

## Known Issues & Workarounds
 - ### MacOS binary is damaged/unknown source
> macOS binaries are not signed. Due to this, the IP Reporter will probably fail to launch and get an error stating the the app is from an unknown source.
> To Fix: Manully allow through System Settings -> `Security and Privacy`.
>
> If macOS complains that the app is damaged, run the following command to remove the entry from the anti-virus:
> ```bash
> sudo xattr -dr com.apple.quarantine /path/to/BitCapIPR.app
> ```
> Now the app should be able to run normally.

## Troubleshooting/Reporting Issues
If encountering an issue with the IP reporter, take the following steps:
  1. Go to Help -> "Open Log" to get insight on the issue.
  2. If not able to resolve from log, can report an issue on the repo by going to Help -> "Report Issue". Please include log file or snippet in the issue.


## License
This project is licensed under the GNU General Public License v3.0 -- see [LICENSE.txt](./LICENSE.txt)
  

## Trademarks
The names "bitcap-ipr", "BitCap IPReporter", "Bit Capital Group", "BitCap", and associated logos are not covered by the project license; see [TRADEMARKS.md](./TRADEMARKS.md) or contact sales@bitcap.co for permission.
