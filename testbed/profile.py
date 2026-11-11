"""CS 740 minimal single-bottleneck testbed (3 nodes).

send0 (10.10.1.10) -- router (10.10.1.1 | 10.10.2.1) -- recv0 (10.10.2.10)
The router's egress toward recv0 is the shaped bottleneck.
"""

import geni.portal as portal
import geni.rspec.pg as pg

pc = portal.Context()
pc.defineParameter("hwtype", "Hardware type (blank = any available)",
                   portal.ParameterType.NODETYPE, "")
params = pc.bindParameters()
request = pc.makeRequestRSpec()

IMAGE = "urn:publicid:IDN+emulab.net+image+emulab-ops//UBUNTU22-64-STD"
MASK = "255.255.255.0"


def add_node(name):
    node = request.RawPC(name)
    node.disk_image = IMAGE
    if params.hwtype:
        node.hardware_type = params.hwtype
    return node


def add_link(name, a, a_ip, b, b_ip):
    link = request.Link(name)
    link.best_effort = True
    link.vlan_tagging = True
    link.link_multiplexing = True
    for node, ip in ((a, a_ip), (b, b_ip)):
        iface = node.addInterface("if-" + name)
        iface.addAddress(pg.IPv4Address(ip, MASK))
        link.addInterface(iface)


send0 = add_node("send0")
router = add_node("router")
recv0 = add_node("recv0")

add_link("linkA", send0, "10.10.1.10", router, "10.10.1.1")
add_link("linkB", router, "10.10.2.1", recv0, "10.10.2.10")

pc.printRequestRSpec(request)
