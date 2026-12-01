# verbatim, alone and with the streaming model beside it, under ONE 3-core limit; 1 talker x3 each, 2 talkers x1 each.
set -u; cd ~/grey; mkdir -p p2; chmod 777 p2; K=greygreygreygreygrey
sudo systemctl set-property --runtime grey.slice CPUQuota=300% 2>/dev/null || { printf '[Slice]\nCPUQuota=300%%\n' | sudo tee /run/systemd/system/grey.slice >/dev/null; sudo systemctl daemon-reload; }
docker network create grey-net >/dev/null 2>&1; M=/models/sherpa-onnx-nemotron-speech-streaming-en-0.6b-560ms-int8-2026-04-25
V() { docker rm -f grey-v >/dev/null 2>&1; docker run -d --name grey-v --network grey-net --cgroup-parent grey.slice --memory 3g -e VERBATIM_API_KEY=$K coralstack/verbatim >/dev/null; for i in $(seq 40); do [ "$(docker inspect -f '{{.State.Health.Status}}' grey-v)" = healthy ] && break; sleep 2; done; }
L() { docker run --rm --network grey-net --cgroup-parent grey.slice -v $PWD:/d:ro -v $PWD/p2:/out grey-client python /d/live2.py ws://grey-v:8000 $K /d/live.wav /out/$1.json --offset $2; }
G() { docker run -d --rm --name grey-g$1 --network none --cgroup-parent grey.slice --memory 3g -v grey-models:/models:ro -v $PWD:/d:ro -v $PWD/p2:/out grey-spike python /grey.py $M /d/live.wav /out/$2.json --threads 1 --talkers $3 >/dev/null; }
c() { awk '/usage_usec/{print $2}' /sys/fs/cgroup/grey.slice/cpu.stat; }
run() { # name talkers withgrey
  n=$1; tk=$2; gr=$3; V; [ $gr = 1 ] && { G a grey-$n $tk; sleep 12; }  # the model has loaded before speech starts
  b=$(c); t=$(date +%s%N); L $n-a 0 & [ $tk = 2 ] && { sleep 0.05; L $n-b 47 & }; wait; e=$(c); d=$(( $(date +%s%N) - t )); echo "$n cores $(python3 -c "print(round(($e-$b)*1000/$d,2))")"
  [ $gr = 1 ] && for i in $(seq 60); do docker ps --format '{{.Names}}' | grep -q grey-ga || break; sleep 2; done; docker rm -f grey-v grey-ga >/dev/null 2>&1; }
for r in 1 2 3; do run base1-$r 1 0; run with1-$r 1 1; done; run base2 2 0; run with2 2 1
docker network rm grey-net >/dev/null 2>&1; echo PHASE2-DONE
