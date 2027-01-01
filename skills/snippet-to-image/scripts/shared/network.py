"""Display fields common to network topology snapshots."""
import ipaddress


def entries(data, key, limit, *, app):
    items = data.get(key, [])
    if not isinstance(items, list) or len(items) > limit or not all(isinstance(item, dict) for item in items):
        raise ValueError(f'{app} {key} requires an array of at most {limit} objects')
    return items


def split_cidr(network):
    """Expand CIDR on a prepared copy, leaving separately supplied address fields alone."""
    for key, parse in [('ip', ipaddress.IPv4Interface), ('ipv6', ipaddress.IPv6Interface)]:
        value = network.get(key)
        if isinstance(value, str) and '/' in value:
            address = parse(value)
            network[key] = str(address.ip)
            if key == 'ip':
                network['mask'] = str(address.netmask)
            else:
                network['prefix'] = str(address.network.prefixlen)
    return network
