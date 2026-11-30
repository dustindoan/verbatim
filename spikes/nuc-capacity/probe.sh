#!/bin/bash
# SPIKE neighbour probe: a Caddy-served page through the switchboard (from this Mac), and
# Atoll's ping from the Proxmox host, side by side. Usage: probe.sh <label> <seconds>
label=$1; n=$2
ssh -o BatchMode=yes coralstack-nuc "ping -c $((n*2)) -i 0.5 -q 192.168.4.40 | tail -1" > /tmp/probe-ping.$$ &
for i in $(seq $n); do curl -s -o /dev/null -w '%{time_total}\n' https://status.campbellriver.coralstack.org/; sleep 1; done > /tmp/probe-curl.$$
wait
python3 -c "
import sys, statistics as s
x = sorted(float(v) for v in open('/tmp/probe-curl.$$'))
print('$label', 'curl n=%d p50=%.3fs p95=%.3fs max=%.3fs' % (len(x), x[len(x)//2], x[int(len(x)*.95)-1], x[-1]), '| atoll ping', open('/tmp/probe-ping.$$').read().strip())
"
rm -f /tmp/probe-*.$$
