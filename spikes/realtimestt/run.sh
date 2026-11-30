#!/usr/bin/env bash
# Usage: run.sh verbatim|rtstt|rtstt-default CLIPDIR OUTPREFIX RUNS CLIP...
# One server at a time, same caps, throwaway network. Prints one line per run.
set -uo pipefail
svc=$1 clipdir=$2 out=$3 runs=$4; shift 4
docker network create vbcmp >/dev/null 2>&1
docker rm -f vbcmp-srv >/dev/null 2>&1
case $svc in
  verbatim) docker run -d --name vbcmp-srv --network vbcmp --cpus 3 --memory 6g -e VERBATIM_API_KEY=cmp-cmp-cmp-cmp-cmp vb-cmp-verbatim >/dev/null; kind=verbatim; url=ws://vbcmp-srv:8000; ready=http://vbcmp-srv:8000/healthz;;
  rtstt|rtstt-silero)
    p=0.4; img=vb-cmp-rtstt; [ $svc = rtstt-silero ] && img=vb-cmp-rtstt-silero
    docker run -d --name vbcmp-srv --network vbcmp --cpus 3 --memory 6g $img \
      python -m example_fastapi_server.server --host 0.0.0.0 --port 8010 --device cpu --language en \
      --engine sherpa_onnx_parakeet --model /models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8 \
      --engine-options '{"num_threads":2,"provider":"cpu","verify_model_files":false}' \
      --realtime-engine sherpa_onnx_nemotron --realtime-model "$(docker run --rm vb-cmp-rtstt sh -c 'ls -d /models/sherpa-onnx-nemotron*')" \
      --realtime-engine-options '{"num_threads":1,"provider":"cpu"}' \
      --post-speech-silence-duration $p >/dev/null; kind=rtstt; url=ws://vbcmp-srv:8010; ready=http://vbcmp-srv:8010/health;;
esac
for i in $(seq 120); do docker run --rm --network vbcmp vb-cmp-client python -c "import urllib.request,sys,json;r=urllib.request.urlopen('$ready',timeout=2);b=json.loads(r.read());sys.exit(0 if b.get('ok',True) and b.get('ready',True) else 1)" 2>/dev/null && break; sleep 2; done
id=$(docker inspect -f '{{.Id}}' vbcmp-srv)
cgd=""; for d in /sys/fs/cgroup/system.slice/docker-$id.scope /sys/fs/cgroup/docker/$id; do [ -d $d ] && cgd=$d; done
echo "$svc ready after ~$((i*2))s, cgroup ${cgd:-none}"
for c in "$@"; do for r in $(seq $runs); do
  docker run --rm --user $(id -u) --network vbcmp -v "$clipdir":/clips:ro -v "$PWD/out":/out ${cgd:+-v $cgd:/cg:ro} vb-cmp-client \
    python /client.py $kind $url cmp-cmp-cmp-cmp-cmp /clips/$c /out/$out-${c%.wav}-$r.json ${cgd:+--cgroup /cg}
done; done
docker logs vbcmp-srv 2>&1 | grep -i -E "error|traceback|warn" | tail -5
docker stats --no-stream --format '{{.MemUsage}}' vbcmp-srv
docker rm -f vbcmp-srv >/dev/null
