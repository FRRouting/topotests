#!/usr/bin/env python

#
# test_bgp_vrf_netns_topo1.py
# Part of NetDEF Topology Tests
#
# Copyright (c) 2018 by 6WIND
#
# Permission to use, copy, modify, and/or distribute this software
# for any purpose with or without fee is hereby granted, provided
# that the above copyright notice and this permission notice appear
# in all copies.
#
# THE SOFTWARE IS PROVIDED "AS IS" AND NETDEF DISCLAIMS ALL WARRANTIES
# WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
# MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL NETDEF BE LIABLE FOR
# ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY
# DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS,
# WHETHER IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS
# ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR PERFORMANCE
# OF THIS SOFTWARE.
#

"""
test_bgp_vrf_netns_topo1.py: Test BGP topology with EBGP on NETNS VRF
"""

import json
import os
import sys
import pytest

# Save the Current Working Directory to find configuration files.
CWD = os.path.dirname(os.path.realpath(__file__))
sys.path.append(os.path.join(CWD, '../'))

# pylint: disable=C0413
# Import topogen and topotest helpers
from lib import topotest
from lib.topogen import Topogen, TopoRouter, get_topogen
from lib.topolog import logger

# Required to instantiate the topology builder class.
from mininet.topo import Topo

total_ebgp_peers = 1

#####################################################
##
##   Network Topology Definition
##
#####################################################

class BGPVRFNETNSTopo1(Topo):
    "BGP EBGP VRF NETNS Topology 1"

    def build(self, **_opts):
        tgen = get_topogen(self)

        # Setup Routers
        tgen.add_router('r1')

        # Setup Switches
        switch = tgen.add_switch('s1')
        switch.add_link(tgen.gears['r1'])

        # Add eBGP ExaBGP neighbors
        peer_ip = '10.0.1.101'
        peer_route = 'via 10.0.1.1'
        peer = tgen.add_exabgp_peer('peer1',
                                    ip=peer_ip, defaultRoute=peer_route)
        switch = tgen.gears['s1']
        switch.add_link(peer)


#####################################################
##
##   Tests starting
##
#####################################################

def setup_module(module):
    tgen = Topogen(BGPVRFNETNSTopo1, module.__name__)
    tgen.start_topology()

    # Starting Routers
    router_list = tgen.routers()
    for rname, router in router_list.iteritems():
        router.load_config(
            TopoRouter.RD_ZEBRA,
            os.path.join(CWD, '{}/zebra.conf'.format(rname)),
            '-n'
        )
        router.load_config(
            TopoRouter.RD_BGP,
            os.path.join(CWD, '{}/bgpd.conf'.format(rname))
        )
        topotest.sleep(1, 'S1 : Linking VRF Interface s1-vrf-test1 to S1')
        tgen.gears['s1'].run('ovs-vsctl add-port s1 s1-vrf-test1')

        topotest.sleep(1, 'Launching BGP and ZEBRA')
        # BGP and ZEBRA start without underlying VRF
        router.start()

        # sleep 4 seconds.


# Starting Hosts and init ExaBGP on each of them
    topotest.sleep(10, 'starting BGP on peer')
    peer_list = tgen.exabgp_peers()
    for pname, peer in peer_list.iteritems():
        peer_dir = os.path.join(CWD, pname)
        env_file = os.path.join(CWD, 'exabgp.env')
        topotest.sleep(1, 'Running ExaBGP peer')
        peer.start(peer_dir, env_file)
        logger.info(pname)

def teardown_module(module):
    tgen = get_topogen()
    # TODO : move back r1-eth0 interface to initial VRF
    tgen.gears['r1'].run('ip netns del vrf-test')
    tgen.stop_topology()

def test_bgp_vrf_learn():
    "Test daemon learnt VRF context"
    tgen = get_topogen()

    # Skip if previous fatal error condition is raised
    if tgen.routers_have_failure():
        pytest.skip(tgen.errors)

    # Expected result
    output = tgen.gears['r1'].vtysh_cmd("show vrf", isjson=False)
    print 'output is: {}'.format(output)

    output = tgen.gears['r1'].vtysh_cmd("show bgp vrfs", isjson=False)
    print 'output is: {}'.format(output)


def test_bgp_convergence():
    "Test for BGP topology convergence"
    tgen = get_topogen()

    # uncomment if you want to troubleshoot
    # tgen.mininet_cli()
    # Skip if previous fatal error condition is raised
    if tgen.routers_have_failure():
        pytest.skip(tgen.errors)

    topotest.sleep(20, 'waiting for bgp convergence')

    # Expected result
    router = tgen.gears['r1']
    if router.has_version('<', '3.0'):
        reffile = os.path.join(CWD, 'r1/summary20.txt')
    else:
        reffile = os.path.join(CWD, 'r1/summary.txt')

    expected = json.loads(open(reffile).read())

    # Define test function and call it
    def _convergence_test():
        output = router.vtysh_cmd('show bgp vrf vrf-test summary json', isjson=True)
        return topotest.json_cmp(output, expected)

    _, res = topotest.run_and_expect(_convergence_test, None, count=10, wait=1)
    assertmsg = 'BGP router network did not converge'
    assert res is None, assertmsg

def test_bgp_vrf_netns():
    tgen = get_topogen()

    # Skip if previous fatal error condition is raised
    if tgen.routers_have_failure():
        pytest.skip(tgen.errors)

    expect = {
        'routerId': '10.0.1.1',
        'routes': {
        },
    }

    for subnet in range(0, 10):
        netkey = '10.201.{}.0/24'.format(subnet)
        expect['routes'][netkey] = []
        peer = {'valid': True}
        expect['routes'][netkey].append(peer)

    def _output_cmp():
        output = tgen.gears['r1'].vtysh_cmd('show ip bgp vrf vrf-test ipv4 json', isjson=True)
        return topotest.json_cmp(output, expect)

    _, res = topotest.run_and_expect(_output_cmp, None, count=1, wait=3)
    assertmsg = 'expected routes in "show ip bgp vrf vrf-test ipv4" output'
    assert res is None, assertmsg

if __name__ == '__main__':
    args = ["-s"] + sys.argv[1:]
    print 'Before Test Launch. Creating new NETNS vrf-test'
    os.system("ip netns add vrf-test")
    # a new VRF context is created before mininet is launched
    # creating VRF context after nodes are created seems to create issues:
    #    as illustration: the NETNS are not reachable in every node context
    print 'Creating new VRF Link interface between switch Switch and R1'
    os.system("ip link add r1-vrf-test1 type veth peer name s1-vrf-test1")
    os.system("ip link set r1-vrf-test1 netns vrf-test")
    os.system("ip netns exec vrf-test ifconfig r1-vrf-test1 up")
    os.system("ifconfig s1-vrf-test1 up")

    ret = pytest.main(args)

    os.system("ip link delete s1-vrf-test1")
    os.system("ip netns del vrf-test")

    sys.exit(ret)
