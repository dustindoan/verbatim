cd ~/tts-spike
docker run -d --name tts-spike-verbatim --cpus 3 --memory 3g --read-only -e VERBATIM_API_KEY=spike-test-key-not-a-secret -p 127.0.0.1:18883:8000 coralstack/verbatim >/dev/null
docker run -d --name tts-spike-kokoro --cpus 3 --memory 3g -p 127.0.0.1:18882:8880 ghcr.io/remsky/kokoro-fastapi-cpu:v0.10.0 >/dev/null
bash pocket.sh "${1:-english}" 1 2 --quantize
for i in $(seq 90); do [ "$(docker inspect -f '{{.State.Health.Status}}' tts-spike-verbatim)" = healthy ] && curl -fsS -m 2 http://127.0.0.1:18882/health >/dev/null 2>&1 && break; sleep 2; done
python3 numbers.py; docker rm -f tts-spike-verbatim tts-spike-kokoro tts-spike-pocket >/dev/null; echo NUMBERS-DONE
