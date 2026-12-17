#!/usr/bin/env python3
# send_ipreport.py - Send UDP IP report messages
# Copyright (C) 2024-2026 Matthew Wertman <matt@bitcap.co>
#
# This file is part of bitcap-ipr
# Licensed under the GNU General Public License v3.0; see LICENSE

import argparse
import json
import socket
import time
import zlib
from enum import IntEnum
from typing import override

_DUMMY_MACADDR = "01:0a:0b:0c:0d:0e"

_GOLDSHELL_PAYLOAD_STR = '{"version": "2.2.3", "ip": "", "dhcp": "enable", "model": "Goldshell-DGMAX", "ctrlsn": "", "mac": "", "mask": "255.255.255.0", "gateway": "192.168.9.1", "cpbsn": ["", "", null, ""], "dns": null, "boxsn": "LP24BS45xxxxxxxxxx", "time": "2025-04-28 07:10:19", "ledstatus": false}'
_AURADINE_PAYLOAD_STR = '{"command": "ipreport", "SerialNo": "XXXXX", "ip": "", "mac":"", "model": "", "version": "2.3.0", "hostname": "", "InternalType":"T0"}'
_SEALMINER_PAYLOAD_STR = '{"Type":3,"Status":0,"Substatus":[]}, {"MAC":"","Type":"A2","Firmware":"2025040301","CtrlBoardVersion":"taurus_air_v1.1","Protocol":537929985,"NetInterfaceCnt":3,"UpgradeStatus":0,"MainBoardSN":"","RatedInputPower":4300,"InputPowerLimit":3400,"BoardSnArray":[{},{},{}]}, {"Interface":"eth0","Active":false,"DHCP":true,"IPV4":"192.168.1.2","Netmask":"255.255.255.0","Gateway":"192.168.1.1","DNS1":"114.114.114.114","DNS2":"8.8.8.8","AutoReboot":false}, {"Interface":"eth1","Active":true,"DHCP":true,"IPV4":"","Netmask":"255.255.255.0","Gateway":"192.168.1.1","DNS1":"192.168.1.1","DNS2":"","AutoReboot":false}, {"Interface":"bridge","Active":false,"DHCP":true,"IPV4":"192.168.1.4","Netmask":"255.255.255.0","Gateway":"192.168.1.1","DNS1":"114.114.114.114","DNS2":"8.8.8.8","AutoReboot":false}, {"Pools":[{},{}],"IPSuffixEnable":false,"SocketProxyEnabale":false,"SocketProxy":"","AutoReboot":false}, {"Room":0,"Cabinet":0,"Floor":0,"Pos":0}'


class MinerTypeHint(IntEnum):
    UNKNOWN = 0
    ANTMINER = 14235
    ICERIVER = 11503
    WHATSMINER = 8888
    SEALMINER = 18650
    GOLDSHELL = 1314
    ELPHAPEX = 9999
    AURADINE = 12345
    IPOLLO = 54321
    IBELINK = 6667
    HIVEGPU = 42069

    @override
    def __str__(self) -> str:
        return self.name.lower()

    @property
    def display_name(self) -> str:
        return self.__str__().capitalize()

    @classmethod
    def from_str(cls, name: str) -> "MinerTypeHint":
        try:
            return cls[name.upper()]
        except KeyError:
            return cls.UNKNOWN

    @classmethod
    def from_port(cls, port: int) -> "MinerTypeHint":
        try:
            return cls(port)
        except ValueError:
            return cls.UNKNOWN


def gen_report(hint: MinerTypeHint, host: str) -> bytes | None:
    match hint:
        case MinerTypeHint.ANTMINER:
            return f"{host},{_DUMMY_MACADDR}".encode()
        case MinerTypeHint.ICERIVER:
            return f"addr:{host}".encode()
        case MinerTypeHint.WHATSMINER:
            return f"IP:{host} MAC:{_DUMMY_MACADDR}".encode()
        case MinerTypeHint.ELPHAPEX:
            return b"DG_IPREPORT_ONLY"
        case MinerTypeHint.IPOLLO:
            return f"IP Addr: [{host}] MAC Addr:[{_DUMMY_MACADDR}]".encode()
        case MinerTypeHint.HIVEGPU:
            return f"HiveOS {host}".encode()
        case MinerTypeHint.IBELINK:
            return b"AZZ\xf0\x01\x00\x00\x00\x00" + b"".join(
                field.ljust(32, b"\x00")
                for field in (
                    host.encode(),
                    b"255.255.255.0",
                    b"192.18.0.1",
                    _DUMMY_MACADDR.encode(),
                    b"cgminer-6.0.44",
                )
            )
        case MinerTypeHint.GOLDSHELL:
            payload = json.loads(_GOLDSHELL_PAYLOAD_STR)
            payload["ip"] = host
            payload["mac"] = _DUMMY_MACADDR
            return json.dumps(payload).encode()
        case MinerTypeHint.AURADINE:
            payload = json.loads(_AURADINE_PAYLOAD_STR)
            payload["ip"] = host
            payload["mac"] = _DUMMY_MACADDR
            return json.dumps(payload).encode()
        case MinerTypeHint.SEALMINER:
            payload = json.loads(f"[{_SEALMINER_PAYLOAD_STR}]")
            payload[3]["IPV4"] = host
            payload[1]["MAC"] = _DUMMY_MACADDR
            return zlib.compress(json.dumps(payload).encode())
        case _:
            return None


class DgramNSP(argparse.Namespace):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.message: str | None = None
        self.type: str
        self.port: int
        self.source: str
        self.dest: str
        self.broadcast: bool = False
        self.hex: bool = False
        self.count: int = 1


def parse_args():
    parser = argparse.ArgumentParser(
        description="Simulate IP report messages from a miner."
    )
    parser.add_argument(
        "message", nargs="?", default=None, help="The message payload to send."
    )
    hint_group = parser.add_mutually_exclusive_group(required=True)
    hint_group.add_argument(
        "--type",
        "-t",
        choices=[str(t) for t in MinerTypeHint if t.name != "UNKNOWN"],
        help="The type of miner to simulate.",
    )
    hint_group.add_argument(
        "--port", "-p", type=int, help="Specified UDP destination port."
    )

    parser.add_argument(
        "--source",
        "-s",
        type=str,
        required=True,
        help="Specified source IP address. Only used for UDP payload.",
    )
    dest_group = parser.add_mutually_exclusive_group()
    dest_group.add_argument(
        "--dest",
        "-d",
        type=str,
        default="127.0.0.1",
        help="Specified destination host. Defaults to locahost.",
    )
    dest_group.add_argument(
        "--broadcast", "-b", action="store_true", help="Send to broadcast address."
    )

    parser.add_argument(
        "--hex",
        "-x",
        action="store_true",
        help="Treat message payload as a hex string.",
    )

    parser.add_argument(
        "--count",
        "-c",
        type=int,
        default=1,
        help="Number of times to send the message. Defaults to 1.",
    )
    nsp = parser.parse_args(namespace=DgramNSP())
    return nsp


def main():
    args = parse_args()
    if args.message and args.type:
        print("Error: cannot specify both message and type.")
        raise SystemExit(1)
    is_broadcast = False
    if args.broadcast:
        is_broadcast = True
        args.dest = "255.255.255.255"
    if args.message is None:
        hint = MinerTypeHint.UNKNOWN
        if args.type:
            hint = MinerTypeHint.from_str(args.type)
            args.port = hint.value
        elif args.port:
            hint = MinerTypeHint.from_port(args.port)
        payload = gen_report(hint, args.source)
        if payload is None:
            print(
                f"Error: {args.port} is not a known miner port. Please specify a message."
            )
            raise SystemExit(1)
    else:
        if args.hex:
            try:
                payload = bytes.fromhex(args.message)
            except ValueError as e:
                print(f"Error: invalid hex string — {e}")
                raise SystemExit(1)
        else:
            payload = args.message.encode("utf-8")
    print(f"Sending payload ({len(payload)} bytes): {payload}; count={args.count}")

    def send_loop():
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            if is_broadcast:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            for i in range(args.count):
                sock.sendto(payload, (args.dest, args.port))
                print(
                    f"[{i + 1}/{args.count}] Sent {len(payload)} byte(s) to {args.dest}:{args.port}"
                )
                if i < args.count - 1:
                    time.sleep(2)

    try:
        send_loop()
    except KeyboardInterrupt:
        print("\nCancelled send.")


if __name__ == "__main__":
    main()
