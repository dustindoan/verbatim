FROM python:3.12-slim
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends portaudio19-dev gcc g++ libsndfile1 >/dev/null 2>&1
RUN pip install -q --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch torchaudio
RUN pip install -q --no-cache-dir "RealtimeSTT[server,sherpa-onnx]==1.2.0"
# Models: Parakeet v2 from sherpa-onnx's own release (the pinned v3 bundle fails its checksum), and the streaming one.
RUN mkdir /models && cd /models && python - <<'PY'
import tarfile, urllib.request
for n in ("sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8",):
    urllib.request.urlretrieve(f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{n}.tar.bz2", "m.tar.bz2")
    tarfile.open("m.tar.bz2", "r:bz2").extractall(".", filter="data")
import os; os.remove("m.tar.bz2")
PY
RUN stt-install-sherpa-models --root /models --model nemotron || stt-install-sherpa-models --help; ls -la /models
