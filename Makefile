IMAGE ?= yubi-bond-engine
PY ?= python3

.PHONY: run local test bench data
run:            ## build container and run end-to-end demo (<1 min)
	docker build -t $(IMAGE) . && docker run --rm $(IMAGE)
local:          ## same demo without docker
	PYTHONPATH=src $(PY) -m bondengine demo
test:
	PYTHONPATH=src $(PY) -m pytest -q
bench:
	PYTHONPATH=src $(PY) -m bondengine bench --n 2000
data:
	PYTHONPATH=src $(PY) -m bondengine gen-data --n 2000
