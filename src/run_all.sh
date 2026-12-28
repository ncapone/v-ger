#!/bin/sh
# Build OS 4.0 from the stock 3.6 files in orig/, run every test, rebuild the patcher page.
set -e
cd "$(dirname "$0")"
python3 -I patch/build.py orig build
for t in tests/test_arp.py tests/test_menu.py tests/test_boot.py tests/test_env.py tests/test_v12.py \
         tests/test_para.py tests/test_seq.py tests/test_swing.py tests/test_gate.py tests/test_midicc.py tests/test_stepedit.py tests/test_wave.py; do
  printf '%s: ' "$t"; python3 "$t" | tail -1
done
SEEDS=${SEEDS:-4} python3 tests/soak_seq.py | tail -1
python3 tools/deadcode.py
python3 patcher/make_patcher.py
python3 patcher/test_patcher.py | tail -1
