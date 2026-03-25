# IC DSE AutoResearch — Makefile
# Usage:
#   make evaluate   — run simulation + synthesis, output JSON metrics
#   make sim        — run simulation only
#   make synth      — run synthesis only
#   make clean      — remove build artifacts
#   make setup      — check tool availability

SHELL := /bin/bash
PROJECT_ROOT := $(shell pwd)

.PHONY: evaluate sim synth clean setup help

help:
	@echo "IC DSE AutoResearch Targets:"
	@echo "  make evaluate  — run sim + synth, output JSON metrics"
	@echo "  make sim       — simulation only (functional check)"
	@echo "  make synth     — synthesis only (PPA metrics)"
	@echo "  make clean     — remove build artifacts"
	@echo "  make setup     — verify tool installation"
	@echo ""
	@echo "For autoresearch: edit config.json, then 'make evaluate'"

# ---------- Main target ----------
evaluate:
	@python3 scripts/evaluate.py

# ---------- Simulation only ----------
sim:
	@mkdir -p build
	@CONFIG=$$(cat config.json); \
	ARCH=$$(echo $$CONFIG | python3 -c "import json,sys; print(json.load(sys.stdin)['arch'])"); \
	TAPS=$$(echo $$CONFIG | python3 -c "import json,sys; print(json.load(sys.stdin)['taps'])"); \
	DW=$$(echo $$CONFIG | python3 -c "import json,sys; print(json.load(sys.stdin)['dw'])"); \
	CW=$$(echo $$CONFIG | python3 -c "import json,sys; print(json.load(sys.stdin)['cw'])"); \
	OW=$$(echo $$CONFIG | python3 -c "import json,sys; print(json.load(sys.stdin)['ow'])"); \
	SYMM=$$(echo $$CONFIG | python3 -c "import json,sys; print(json.load(sys.stdin)['symm'])"); \
	RI=$$(echo $$CONFIG | python3 -c "import json,sys; print(json.load(sys.stdin)['reg_in'])"); \
	RO=$$(echo $$CONFIG | python3 -c "import json,sys; print(json.load(sys.stdin)['reg_out'])"); \
	iverilog -g2005 -Wall \
		-P tb_fir.ARCH=$$ARCH -P tb_fir.TAPS=$$TAPS \
		-P tb_fir.DW=$$DW -P tb_fir.CW=$$CW -P tb_fir.OW=$$OW \
		-P tb_fir.SYMM=$$SYMM -P tb_fir.REG_IN=$$RI -P tb_fir.REG_OUT=$$RO \
		-o build/sim rtl/fir_filter.v tb/tb_fir.v && \
	vvp build/sim

# ---------- Synthesis only ----------
synth:
	@mkdir -p build reports
	@CONFIG=$$(cat config.json); \
	python3 -c " \
import json; \
c = json.load(open('config.json')); \
params = ' '.join(f'-set {k.upper()} {c[k]}' for k in ['arch','taps','dw','cw','ow','symm','reg_in','reg_out']); \
script = f'''read_verilog rtl/fir_filter.v\nchparam {params} fir_filter\nsynth -top fir_filter -flatten\nstat\nabc -g gates\nstat\n'''; \
open('build/synth.ys','w').write(script)" && \
	yosys -Q -s build/synth.ys 2>&1 | tee reports/synth_latest.log

# ---------- Utilities ----------
clean:
	rm -rf build/*
	rm -rf reports/*

setup:
	@echo "Checking tools..."
	@which iverilog  > /dev/null 2>&1 && echo "  ✓ iverilog"  || echo "  ✗ iverilog  — install: sudo apt install iverilog"
	@which vvp       > /dev/null 2>&1 && echo "  ✓ vvp"       || echo "  ✗ vvp       — comes with iverilog"
	@which yosys     > /dev/null 2>&1 && echo "  ✓ yosys"     || echo "  ✗ yosys     — install: sudo apt install yosys"
	@which python3   > /dev/null 2>&1 && echo "  ✓ python3"   || echo "  ✗ python3   — install: sudo apt install python3"
	@which git       > /dev/null 2>&1 && echo "  ✓ git"       || echo "  ✗ git       — install: sudo apt install git"
	@echo ""
	@echo "All checks complete."
