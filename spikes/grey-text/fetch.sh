set -e; cd /models; for n in sherpa-onnx-nemotron-speech-streaming-en-0.6b-560ms-int8-2026-04-25 sherpa-onnx-nemotron-speech-streaming-en-0.6b-160ms-int8-2026-04-25 sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-560ms-int8-2026-06-11; do [ -d $n ] || python3 - $n <<'P'
import sys, tarfile, urllib.request
n = sys.argv[1]; r = urllib.request.urlopen(f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{n}.tar.bz2")
tarfile.open(fileobj=r, mode="r|bz2").extractall(".", filter="data")
P
ls $n | head -8; du -sh $n; done
