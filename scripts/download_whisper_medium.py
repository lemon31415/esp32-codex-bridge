# -*- coding: utf-8 -*-
import os, time, sys
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
from huggingface_hub import snapshot_download

dst = r"D:\CodexWorkspace\esp32-codex-bridge\data\models\faster-whisper-medium"
t0 = time.time()
p = snapshot_download(
    repo_id="Systran/faster-whisper-medium",
    local_dir=dst,
    allow_patterns=["config.json", "model.bin", "tokenizer.json", "vocabulary.txt", "preprocessor_config.json"],
    max_workers=4,
)
print("done:", p, "耗时 %.1f 秒" % (time.time() - t0))
