.PHONY: test demo
OUT ?= runs/demo-001

test:
	python3 -m unittest discover -s tests -v

demo:
	python3 autoresearch.py --config config.demo.json --out $(OUT)
