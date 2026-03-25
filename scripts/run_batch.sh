#!/bin/bash
# run_batch.sh — Run a batch of DSE experiments from a config list
# Usage: bash scripts/run_batch.sh configs_phase1.txt
# Config file format: one JSON config per line
# Results appended to results_sweep.tsv

set -euo pipefail
cd "$(dirname "$0")/.."

export PATH=/home/yian/oss-cad-suite/bin:$PATH

CONFIG_FILE="${1:?Usage: $0 <config_list_file>}"
TSV="results_sweep.tsv"

# Get next exp_id from TSV
LAST_ID=$(tail -1 "$TSV" 2>/dev/null | cut -f1)
if [[ "$LAST_ID" =~ ^[0-9]+$ ]]; then
    EXP_ID=$((LAST_ID + 1))
else
    EXP_ID=1
fi

TOTAL=$(wc -l < "$CONFIG_FILE")
COUNT=0
PASS_COUNT=0
FAIL_COUNT=0

echo "=== Starting batch: $TOTAL experiments ==="

while IFS= read -r config_line; do
    # Skip empty lines and comments
    [[ -z "$config_line" || "$config_line" == \#* ]] && continue

    COUNT=$((COUNT + 1))

    # Write config
    echo "$config_line" > config.json

    # Extract params for logging
    ARCH=$(echo "$config_line" | python3 -c "import json,sys; c=json.load(sys.stdin); print(c['arch'])")
    TAPS=$(echo "$config_line" | python3 -c "import json,sys; c=json.load(sys.stdin); print(c['taps'])")
    DW=$(echo "$config_line" | python3 -c "import json,sys; c=json.load(sys.stdin); print(c['dw'])")
    CW=$(echo "$config_line" | python3 -c "import json,sys; c=json.load(sys.stdin); print(c['cw'])")
    OW=$(echo "$config_line" | python3 -c "import json,sys; c=json.load(sys.stdin); print(c['ow'])")
    SYMM=$(echo "$config_line" | python3 -c "import json,sys; c=json.load(sys.stdin); print(c['symm'])")
    RI=$(echo "$config_line" | python3 -c "import json,sys; c=json.load(sys.stdin); print(c['reg_in'])")
    RO=$(echo "$config_line" | python3 -c "import json,sys; c=json.load(sys.stdin); print(c['reg_out'])")

    echo -n "[$COUNT/$TOTAL] exp-$EXP_ID: arch=$ARCH taps=$TAPS dw=$DW cw=$CW ow=$OW symm=$SYMM ri=$RI ro=$RO ... "

    # Run evaluation
    RESULT=$(make evaluate 2>&1) || true

    # Check pass
    PASSED=$(echo "$RESULT" | python3 -c "import json,sys; d=json.load(sys.stdin); print('yes' if d.get('pass') else 'no')" 2>/dev/null || echo "no")

    if [[ "$PASSED" == "yes" ]]; then
        CELLS=$(echo "$RESULT" | python3 -c "import json,sys; print(json.load(sys.stdin)['cells'])")
        LEVELS=$(echo "$RESULT" | python3 -c "import json,sys; print(json.load(sys.stdin)['levels'])")
        AREA=$(echo "$RESULT" | python3 -c "import json,sys; print(json.load(sys.stdin).get('area_um2',0))")
        POWER=$(echo "$RESULT" | python3 -c "import json,sys; print(json.load(sys.stdin).get('power_uw',0))")
        DFFS=$(echo "$RESULT" | python3 -c "import json,sys; print(json.load(sys.stdin)['dffs'])")

        echo "PASS cells=$CELLS levels=$LEVELS area=${AREA}um2 power=${POWER}uW"

        # Append to TSV
        echo -e "${EXP_ID}\t${ARCH}\t${TAPS}\t${DW}\t${CW}\t${OW}\t${SYMM}\t${RI}\t${RO}\t${CELLS}\t${LEVELS}\t${AREA}\t${POWER}\t${DFFS}\tpass" >> "$TSV"

        PASS_COUNT=$((PASS_COUNT + 1))
    else
        REASON=$(echo "$RESULT" | python3 -c "import json,sys; print(json.load(sys.stdin).get('reason','unknown'))" 2>/dev/null || echo "parse error")
        echo "FAIL: $REASON"
        FAIL_COUNT=$((FAIL_COUNT + 1))
    fi

    EXP_ID=$((EXP_ID + 1))
done < "$CONFIG_FILE"

echo ""
echo "=== Batch complete: $PASS_COUNT passed, $FAIL_COUNT failed out of $COUNT ==="
