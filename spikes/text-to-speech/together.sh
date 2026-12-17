#!/usr/bin/env bash
# THROWAWAY SPIKE: dictation and speech at the same time, with a second verbatim (test key), never the live one.
cd ~/tts-spike; K=spike-test-key-not-a-secret
docker network create tts-spike-net >/dev/null 2>&1
docker rm -f tts-spike-verbatim >/dev/null 2>&1
docker run -d --name tts-spike-verbatim --network tts-spike-net --cpus 3 --memory 3g --read-only -e VERBATIM_API_KEY=$K coralstack/verbatim >/dev/null
for i in $(seq 60); do [ "$(docker inspect -f '{{.State.Health.Status}}' tts-spike-verbatim)" = healthy ] && break; sleep 2; done
docker inspect -f 'verbatim: {{.State.Health.Status}}' tts-spike-verbatim
bash pocket.sh english 1 2 --quantize; python3 nonstop.py "warm" 5 >/dev/null
hear() { docker run --rm --network tts-spike-net -v "$PWD:/s:ro" coralstack/verbatim python /s/load.py ws://tts-spike-verbatim:8000 $K /s/live.wav --talkers 1 --seconds 60 | python3 -c "
import sys,json
for l in sys.stdin:
    d=json.loads(l); print('$1 HEARING:', {k:d[k] for k in ('finals','final_p50_s','final_p95_s','interim_every_p50_s','words','busy')})"; }
echo "PHASE idle $(date +%T)"; sleep 62
echo "PHASE dictation alone $(date +%T)"; hear alone
echo "PHASE speech alone $(date +%T)"; python3 nonstop.py "alone SPEAKING" 60
echo "PHASE both $(date +%T)"; python3 nonstop.py "both SPEAKING" 60 & hear both; wait
echo "PHASE both again $(date +%T)"; python3 nonstop.py "both2 SPEAKING" 60 & hear both2; wait
echo "PHASE end $(date +%T)"
docker rm -f tts-spike-verbatim tts-spike-pocket >/dev/null; docker network rm tts-spike-net >/dev/null; echo TOGETHER-DONE
