"""Liegt eine Adresse im eigenen Netz? (KI-Strategie E6, ADR-0032) – HA-frei.

Für die Datenklasse beim Seitenabruf (tools/web.py), nicht als Sperre. Im Zweifel ja: Lässt sich die Lage nicht klären, zählt
die Quelle als intern. Öffentlich ist ein Server nur, wenn **alle** seine Adressen im Internet liegen.

Grenze: Ein interner Dienst mit öffentlicher Adresse ist so nicht zu erkennen.
"""
from __future__ import annotations

import ipaddress
from typing import Any, Awaitable, Callable, Iterable

# Endungen, die im Internet nicht vergeben sind oder üblicherweise nur im eigenen Netz gelten
_ENDUNGEN = (".local", ".lan", ".internal", ".intranet", ".corp", ".home", ".home.arpa", ".localdomain", ".localhost", ".private")
_NAT64 = ipaddress.ip_network("64:ff9b::/96")


def adresse(text: Any) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(str(text or "").strip("[]"))
    except ValueError:
        return None


def oeffentlich(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Eine Adresse im Internet. Steckt in einer IPv6-Adresse eine IPv4-Adresse, zählt diese."""
    if isinstance(ip, ipaddress.IPv6Address):
        innen = ip.ipv4_mapped or ip.sixtofour or (ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF) if ip in _NAT64 else None)
        if innen is not None:
            return oeffentlich(innen)
        if ip.is_site_local or ip.teredo is not None:
            return False
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_unspecified or ip.is_loopback or ip.is_link_local)


def name_intern(host: str) -> bool:
    """Schon am Namen zu erkennen: ohne Punkt oder mit einer Endung des eigenen Netzes."""
    h = host.lower().rstrip(".")
    return "." not in h or h.endswith(_ENDUNGEN)


async def eigenes_netz(hosts: Iterable[str | None], aufloesen: Callable[[str], Awaitable[Iterable[str]]]) -> bool:
    """Liegt einer der Server im eigenen Netz? ``aufloesen`` liefert die IP-Adressen zu einem Namen oder wirft."""
    namen = set(hosts)
    if not namen:
        return True
    for h in namen:
        if not h:
            return True
        ip = adresse(h)
        if ip is not None:
            if not oeffentlich(ip):
                return True
            continue
        if name_intern(h):
            return True
        try:
            ips = [adresse(x) for x in await aufloesen(h)]
        except Exception:  # noqa: BLE001 - nicht auflösbar: Lage unklar
            return True
        if not ips or any(x is None or not oeffentlich(x) for x in ips):
            return True
    return False
