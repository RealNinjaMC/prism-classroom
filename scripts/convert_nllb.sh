#!/usr/bin/env bash
# Converts NLLB-200 (distilled, 600M) to an int8 CTranslate2 model for offline
# English -> Kannada/Hindi translation. Needs about 5 GB free while converting;
# the finished model is about 600 MB.
set -euo pipefail

output_dir="${PRISM_NLLB_DIR:-${PRISM_DATA_DIR:-$HOME/.prism}/models/nllb-600m-int8}"

if [[ -f "$output_dir/model.bin" ]]; then
  echo "NLLB is already converted at $output_dir"
  exit 0
fi

mkdir -p "$(dirname "$output_dir")"
uvx --python 3.12 \
  --with transformers --with torch --with sentencepiece \
  --from ctranslate2 ct2-transformers-converter \
  --model facebook/nllb-200-distilled-600M \
  --quantization int8 \
  --copy_files sentencepiece.bpe.model \
  --output_dir "$output_dir"

echo "Saved to $output_dir"
echo "Install the runtime with: uv sync --extra translation"
