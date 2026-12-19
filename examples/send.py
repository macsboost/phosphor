"""Phosphor VFD/IP v1 reference sender. Requires websockets 16."""
import argparse
import getpass
import ipaddress
import json
import os
from pathlib import Path
import re
import sys

from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

MAX_DATA = 512
LAN = tuple(map(ipaddress.IPv4Network, ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"]))


class ProtocolError(Exception):
    """The bridge did not confirm the requested operation."""


def iee_text(lines):
    """IEE 036X2 native, 20 columns by 2 rows. No control bytes in user text."""
    if not 1 <= len(lines) <= 2 or any(not re.fullmatch(r"[ -~]{0,20}", line) for line in lines):
        raise ValueError("Use one or two lines of up to 20 printable ASCII characters.")
    return b"\x0e\x16" + "".join(line.ljust(20) for line in lines).ljust(40).encode("ascii")


def reply(socket, timeout):
    message = socket.recv(timeout=timeout)
    if not isinstance(message, str):
        raise ProtocolError("Expected a text reply.")
    try:
        result = json.loads(message)
    except ValueError:
        raise ProtocolError("Malformed bridge reply.") from None
    if not isinstance(result, dict) or "error" in result:
        raise ProtocolError("Bridge rejected the request. Check pairing, active clients and serial settings.")
    return result


def transmit(host, token, payload, baud=19200, framing="8N1", *, port=81):
    """Send an ordered byte stream with at most one outstanding packet."""
    if not re.fullmatch("[0-9a-f]{32}", token):
        raise ValueError("Expected a 32-character lowercase hex USB pairing token.")
    if type(baud) is not int or not 300 <= baud <= 230400 or not re.fullmatch("[78][NEO][12]", framing):
        raise ValueError("Check baud and framing, for example 19200 and 8N1.")
    if not payload:
        raise ValueError("At least one byte is required.")
    # Use a direct connection. A proxy or redirect must never receive the token.
    ip = ipaddress.IPv4Address(host)
    if not (ip.is_loopback or any(ip in network for network in LAN)):
        raise ValueError("Use a private LAN IPv4 address.")
    with connect(f"ws://{ip}:{port}/", compression=None, proxy=None, max_size=1024,
                 open_timeout=5, close_timeout=2) as socket:
        if socket.remote_address[:2] != (str(ip), port):
            raise ProtocolError("Unexpected endpoint.")
        config = {"v": 1, "baud": baud, "format": framing}
        socket.send(json.dumps({**config, "token": token}, separators=(",", ":")))
        ready = reply(socket, 5)
        if ready.get("ok") is not True or any(
            type(ready.get(k)) is not type(v) or ready[k] != v for k, v in config.items()
        ):
            raise ProtocolError("The bridge did not confirm the serial settings.")
        for offset in range(0, len(payload), MAX_DATA):
            packet = payload[offset:offset + MAX_DATA]
            socket.send(packet)
            # Up to 12 bits on the wire per byte, including start, parity and stops.
            count = reply(socket, 5 + 12 * len(packet) / baud).get("ack")
            if type(count) is not int or count != len(packet):
                raise ProtocolError("Unexpected byte count. The display state is uncertain.")


def main():
    parser = argparse.ArgumentParser(description="Send IEE text or a raw VFD stream over a trusted LAN.")
    parser.add_argument("host", help="ESP32 private LAN IPv4 address")
    parser.add_argument("lines", nargs="*", help="One or two quoted lines for an IEE 036X2")
    parser.add_argument("--raw", type=Path, help="Binary command file for the connected VFD")
    parser.add_argument("--baud", type=int, default=19200)
    parser.add_argument("--format", dest="framing", default="8N1")
    args = parser.parse_args()
    if args.raw is not None and args.lines:
        parser.error("Choose raw commands or text.")
    try:
        if args.raw is None and (args.baud not in (1200, 9600, 19200) or args.framing != "8N1"):
            parser.error("IEE 036X2 native text requires 1200, 9600 or 19200 baud and 8N1.")
        payload = args.raw.read_bytes() if args.raw is not None else iee_text(args.lines)
        token = os.environ.get("PHOSPHOR_TOKEN")
        if not token:
            if not sys.stdin.isatty():
                parser.error("Use an interactive terminal or set PHOSPHOR_TOKEN.")
            token = getpass.getpass("USB pairing token: ")
        transmit(args.host, token, payload, args.baud, args.framing)
        print(f"Bridge acknowledged {len(payload)} UART bytes.")
    except (ProtocolError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    except (OSError, EOFError, WebSocketException):
        parser.exit(1, "File or connection error. Check the device and display state before retrying.\n")


if __name__ == "__main__":
    main()
