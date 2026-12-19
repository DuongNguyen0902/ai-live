.PHONY: setup cpu start stop doctor test lint frontend-test gpu-smoke
setup:
	bash setup.sh
cpu:
	bash setup.sh --cpu
start:
	bash start.sh
stop:
	bash stop.sh
doctor:
	bash doctor.sh
test:
	python -m pytest backend/tests -q
frontend-test:
	npm --prefix frontend test
lint:
	ruff check backend worker engines/latentsync/*.py scripts tests/gpu
	npm --prefix frontend run typecheck
gpu-smoke:
	bash smoke_test.sh "$(VIDEO)" "$(AUDIO)"
