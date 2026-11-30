import os

# onnxruntime 1.32 sends usage telemetry to Microsoft unless this is set before it loads. This package
# is imported before any module that imports onnxruntime, so it is set here. verbatim calls nothing at
# run time (README).
os.environ["ORT_DISABLE_TELEMETRY"] = "1"
