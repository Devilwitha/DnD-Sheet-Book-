"""Local endpoint selection and actionable connection diagnostics, without scanning."""
import ipaddress
import socket

MAX_ADDRESSES = 8
_LAN = tuple(ipaddress.ip_network(n) for n in
             ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '169.254.0.0/16'))
_VIRTUAL = ('vethernet', 'vmware', 'virtualbox', 'virtual', 'vpn', 'tailscale',
            'wireguard', 'tunnel', 'docker', 'hamachi', 'zerotier', 'loopback', 'wsl')
# Mobilfunk (Android): nur selten erreichbar, deshalb nach WLAN/LAN
_MOBILE = ('rmnet', 'ccmni', 'pdp_ip', 'wwan', 'radio')


def lan_address(value):
    if not isinstance(value, str):
        raise ValueError('Nur lokale IPv4-Adressen sind zulässig.')
    try:
        ip = ipaddress.IPv4Address(value)
    except ValueError:
        raise ValueError('Nur lokale IPv4-Adressen sind zulässig.') from None
    if not any(ip in net for net in _LAN):
        raise ValueError('Nur lokale IPv4-Adressen sind zulässig.')
    return str(ip)


def _psutil_addresses():
    import psutil
    stats = psutil.net_if_stats()
    for name, entries in psutil.net_if_addrs().items():
        if name not in stats or not stats[name].isup:
            continue
        for entry in entries:
            if entry.family == socket.AF_INET:
                yield name, entry.address


def _ifaddr_addresses():
    """Fallback ohne psutil (Android-Build): ifaddr liefert nur konfigurierte Adapter."""
    import ifaddr
    for adapter in ifaddr.get_adapters():
        name = adapter.nice_name or adapter.name
        for ip in adapter.ips:
            if isinstance(ip.ip, str):  # IPv4; IPv6 kommt als Tupel
                yield name, ip.ip


def _default_route_address():
    """IPv4-Adresse der Schnittstelle mit der Standardroute (WLAN/LAN statt VirtualBox & Co.).
    UDP-connect sendet nichts, es wählt nur die Route."""
    sock = None
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(('192.0.2.1', 9))
        return sock.getsockname()[0]
    except OSError:
        return None
    finally:
        if sock is not None:
            sock.close()


def order_candidates(addresses, local=None):
    """Adressen im selben /24-Netz wie dieses Gerät zuerst, sonst Reihenfolge behalten.
    Beispiel: DM meldet 192.168.56.1 (VirtualBox) und 192.168.1.140, Handy hat 192.168.1.127."""
    if local is None:
        try:
            local = [row['address'] for row in local_interfaces()]
        except Exception:
            local = []
    nets = {address.rsplit('.', 1)[0] for address in local if isinstance(address, str) and address.count('.') == 3}
    unique = list(dict.fromkeys(addresses))
    return sorted(unique, key=lambda a: 0 if isinstance(a, str) and a.rsplit('.', 1)[0] in nets else 1)


def _rank(pairs, primary=None):
    result = []
    for name, value in pairs:
        try:
            address = lan_address(value)
        except ValueError:
            continue
        folded = name.casefold()
        result.append({'address': address, 'adapter': name,
                       'virtual': any(word in folded for word in _VIRTUAL),
                       'mobile': any(word in folded for word in _MOBILE),
                       'link_local': ipaddress.IPv4Address(address).is_link_local})
    result.sort(key=lambda r: (r['address'] != primary, r['link_local'], r['virtual'], r['mobile'],
                               r['adapter'].casefold(), r['address']))
    seen = set()
    ordered = []
    for row in result:
        if row['address'] not in seen:
            ordered.append(row)
            seen.add(row['address'])
    return ordered[:MAX_ADDRESSES]


def local_interfaces():
    """Prefer physical LAN/WLAN; retain virtual and mobile-data addresses as fallbacks."""
    primary = _default_route_address()
    for source in (_psutil_addresses, _ifaddr_addresses):
        try:
            ranked = _rank(list(source()), primary)
        except Exception:
            continue
        if ranked:
            return ranked
    return []


BUSY_HELP = ('Auf diesem Gerät läuft noch deine eigene DM-Sitzung. Ein Gerät kann nicht gleichzeitig '
             'DM und Spieler sein.\n\nBeende sie unter „DM Spiel“ mit „Sitzung beenden und trennen“ '
             '(oder schliesse die App ganz) und verbinde dich dann erneut.')


def connection_error_kind(error):
    text = str(error).lower()
    if 'abgebrochen' in text or 'cancel' in text:
        return 'cancelled'
    if 'network manager is busy' in text or 'eigene dm-sitzung' in text:
        return 'busy'
    if 'version' in text or 'protocol' in text:
        return 'version'
    if 'authentication' in text or 'wrong code' in text or 'proof' in text:
        return 'code'
    if 'duplicate character' in text:
        return 'duplicate'
    if 'timed out' in text or 'timeout' in text or '10060' in text:
        return 'timeout'
    if 'refused' in text or '10061' in text:
        return 'refused'
    if 'unreachable' in text or '10051' in text or '10065' in text:
        return 'unreachable'
    return 'connection'


def connection_help(error):
    kind = connection_error_kind(error)
    specific = {
        'code': 'Der Beitrittscode passt nicht zu diesem Host. Bitte den aktuellen QR-Code des DM erneut scannen.',
        'version': 'Host und Smartphone verwenden unterschiedliche App-Versionen. Bitte beide aktualisieren.',
        'duplicate': 'Dieser Charakter ist bereits verbunden. Die alte Verbindung zuerst beenden oder einen anderen Charakter wählen.',
        'cancelled': 'Verbindungsaufbau abgebrochen.',
        'busy': BUSY_HELP,
    }
    if kind in specific:
        return specific[kind]
    lead = ('Der Laptop antwortet nicht rechtzeitig.' if kind == 'timeout' else
            'An dieser Adresse nimmt kein DM-Spiel Verbindungen an.' if kind == 'refused' else
            'Die Adresse des DM ist aus diesem Netzwerk nicht erreichbar.' if kind == 'unreachable' else
            'Die Verbindung zum DM konnte nicht aufgebaut werden.')
    return (lead + '\n\n1. DM-Sitzung geöffnet lassen und den aktuellen QR-Code neu scannen.'
            '\n2. Am Windows-DM unter „Verbindungshilfe“ die Windows-Freigabe einrichten.'
            '\n3. Beide Geräte ins normale WLAN verbinden. Gast-WLAN und manche Hotspots trennen Geräte voneinander.'
            '\n\nBei getrennter WLAN-Kommunikation hilft ein anderes gemeinsames Netzwerk. '
            'Diese Meldung allein beweist keine Firewall-Blockade.')
