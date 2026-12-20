from ipaddress import IPv4Address, IPv4Network

from routeproof.routing import Entry, select


def test_specific_before_cheaper_and_default():
    table = [
        Entry(IPv4Network("0.0.0.0/0"), "default"),
        Entry(IPv4Network("10.0.0.0/8"), "core"),
        Entry(IPv4Network("10.1.0.0/16"), "backup", metric=100),
        Entry(IPv4Network("10.1.0.0/16"), "local", metric=10),
    ]
    assert select(table, IPv4Address("10.1.2.3")).port == "local"
    assert select(table, IPv4Address("192.0.2.1")).port == "default"
    assert select(table[1:], IPv4Address("192.0.2.1")) is None
