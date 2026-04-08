PYTHON ?= python3

.PHONY: test check demo stress docker-build

test:
	$(PYTHON) -m unittest discover -s tests

check:
	env PYTHONPYCACHEPREFIX=/tmp/pycache $(PYTHON) -m py_compile scripts/*.py tests/*.py

demo:
	$(PYTHON) scripts/orchestrate_request.py assets/fit.sem.json

stress:
	$(PYTHON) scripts/orchestrate_request.py assets/fit.sem.stress.json

docker-build:
	docker build --build-arg PYTHON_PROFILE=tabular --build-arg INSTALL_SEM=1 -t test-data-skill:latest .
