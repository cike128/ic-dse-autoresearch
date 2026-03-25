#!/bin/bash
#============================================================================
# IC DSE AutoResearch Loop — Baseline Random Search
#
# This script implements the Karpathy loop pattern for IC architecture DSE:
#   1. Randomly sample a configuration
#   2. Write config.json
#   3. Run evaluate (sim + synth)
#   4. If improved: git commit (keep)
#   5. If not: git reset (discard)
#   6. Log results and repeat
#
# Usage:
#   ./scripts/autoresearch.sh              # 100 experiments (default)
#   ./scripts/autoresearch.sh 50           # 50 experiments
#
# This is the BASELINE. The real autoresearch uses an LLM agent (Claude Code)
# to make intelligent architectural choices instead of random sampling.
# Compare agent results vs this baseline to demonstrate agent value.
#============================================================================

set -euo pipefail

MAX_EXPERIMENTS=${1:-100}
RESULTS_FILE="results.tsv"
BEST_CELLS=999999
BEST_LEVELS=999999
KEPT=0
FAILED=0

echo "=== IC DSE AutoResearch — Random Baseline ==="
echo "Max experiments: $MAX_EXPERIMENTS"
echo ""

# Initialize results file
echo -e "exp_id\tarch\ttaps\tdw\tcw\tow\tsymm\treg_in\treg_out\tcells\tlevels\tmults\tdffs\tstatus\tnotes" > "$RESULTS_FILE"

# Parameter spaces
ARCH_CHOICES=(0 1)
TAPS_CHOICES=(4 8 12 16)
DW_CHOICES=(8 12 16 24)
CW_CHOICES=(8 12 16)
SYMM_CHOICES=(0 1)
REG_CHOICES=(0 1)

random_choice() {
    local arr=("$@")
    echo "${arr[$((RANDOM % ${#arr[@]}))]}"
}

for ((i=1; i<=MAX_EXPERIMENTS; i++)); do
    echo "--- Experiment $i / $MAX_EXPERIMENTS ---"

    # Random configuration
    ARCH=$(random_choice "${ARCH_CHOICES[@]}")
    TAPS=$(random_choice "${TAPS_CHOICES[@]}")
    DW=$(random_choice "${DW_CHOICES[@]}")
    CW=$(random_choice "${CW_CHOICES[@]}")
    OW=$(( DW + CW + 4 ))  # Enough headroom
    SYMM=$(random_choice "${SYMM_CHOICES[@]}")
    REG_IN=$(random_choice "${REG_CHOICES[@]}")
    REG_OUT=$(random_choice "${REG_CHOICES[@]}")

    # Write config
    cat > config.json << EOF
{
    "arch":    $ARCH,
    "taps":    $TAPS,
    "dw":      $DW,
    "cw":      $CW,
    "ow":      $OW,
    "symm":    $SYMM,
    "reg_in":  $REG_IN,
    "reg_out": $REG_OUT
}
EOF

    echo "  Config: arch=$ARCH taps=$TAPS dw=$DW cw=$CW ow=$OW symm=$SYMM"

    # Commit before evaluation
    git add config.json
    git commit -q -m "exp-$i: arch=$ARCH taps=$TAPS dw=${DW}x${CW} symm=$SYMM reg=$REG_IN/$REG_OUT"

    # Run evaluation
    RESULT=$(python3 scripts/evaluate.py 2>/dev/null || echo '{"pass":false,"reason":"crash"}')
    PASS=$(echo "$RESULT" | python3 -c "import json,sys; print(json.load(sys.stdin).get('pass',False))")

    if [ "$PASS" = "True" ]; then
        CELLS=$(echo "$RESULT" | python3 -c "import json,sys; print(json.load(sys.stdin)['cells'])")
        LEVELS=$(echo "$RESULT" | python3 -c "import json,sys; print(json.load(sys.stdin)['levels'])")
        MULTS=$(echo "$RESULT" | python3 -c "import json,sys; print(json.load(sys.stdin)['mults'])")
        DFFS=$(echo "$RESULT" | python3 -c "import json,sys; print(json.load(sys.stdin)['dffs'])")

        echo "  Result: cells=$CELLS levels=$LEVELS mults=$MULTS dffs=$DFFS"

        # Check if Pareto-improving (better in at least one, not worse in other)
        IS_BETTER=0
        if [ "$CELLS" -lt "$BEST_CELLS" ] && [ "$LEVELS" -le "$BEST_LEVELS" ]; then
            IS_BETTER=1
        elif [ "$LEVELS" -lt "$BEST_LEVELS" ] && [ "$CELLS" -le "$BEST_CELLS" ]; then
            IS_BETTER=1
        fi

        if [ "$IS_BETTER" -eq 1 ]; then
            BEST_CELLS=$CELLS
            BEST_LEVELS=$LEVELS
            KEPT=$((KEPT + 1))
            STATUS="kept"
            echo "  >>> IMPROVED! (best: cells=$BEST_CELLS levels=$BEST_LEVELS)"
        else
            STATUS="pass"
            # Revert the commit (not an improvement)
            git reset --hard HEAD~1 > /dev/null 2>&1
        fi

        echo -e "$i\t$ARCH\t$TAPS\t$DW\t$CW\t$OW\t$SYMM\t$REG_IN\t$REG_OUT\t$CELLS\t$LEVELS\t$MULTS\t$DFFS\t$STATUS\t" >> "$RESULTS_FILE"
    else
        REASON=$(echo "$RESULT" | python3 -c "import json,sys; print(json.load(sys.stdin).get('reason','unknown')[:80])" 2>/dev/null || echo "crash")
        echo "  FAILED: $REASON"
        FAILED=$((FAILED + 1))
        git reset --hard HEAD~1 > /dev/null 2>&1
        echo -e "$i\t$ARCH\t$TAPS\t$DW\t$CW\t$OW\t$SYMM\t$REG_IN\t$REG_OUT\t\t\t\t\tfail\t$REASON" >> "$RESULTS_FILE"
    fi

    echo ""
done

echo "=========================================="
echo "AutoResearch Complete"
echo "  Total experiments: $MAX_EXPERIMENTS"
echo "  Kept (improved):   $KEPT"
echo "  Failed:            $FAILED"
echo "  Best cells:        $BEST_CELLS"
echo "  Best levels:       $BEST_LEVELS"
echo "=========================================="
echo ""
echo "Results saved to: $RESULTS_FILE"
echo "Git log: git log --oneline --graph --all"
