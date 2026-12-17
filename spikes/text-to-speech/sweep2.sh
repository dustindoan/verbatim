#!/usr/bin/env bash
# THROWAWAY SPIKE: the leading setups again, from a quiet box, and the idle cost.
cd ~/tts-spike
for i in $(seq 20); do l=$(cut -d' ' -f1 /proc/loadavg); awk "BEGIN{exit !($l<0.8)}" && break; sleep 15; done; echo "load before: $l"
p() { bash pocket.sh "$2" "$3" "$4" ${5:-} && python3 bench.py pocket 18881 alba "$1" 3 tts-spike-pocket; }
idle() { a=$(docker exec tts-spike-pocket awk 'NR==1{print $2}' /sys/fs/cgroup/cpu.stat); sleep 10; b=$(docker exec tts-spike-pocket awk 'NR==1{print $2}' /sys/fs/cgroup/cpu.stat); echo "   idle: $(( (b-a)/100000 ))% of one core"; }
p pocket-100m-int8-1t english 1 2 --quantize; idle
p pocket-100m-int8-2t english 2 2 --quantize; idle
p pocket-100m-int8-1t-1cpu english 1 1 --quantize
p pocket-18m-int8-1t english_18m_refl_2026-10 1 2 --quantize
docker rm -f tts-spike-pocket >/dev/null; echo SWEEP2-DONE
