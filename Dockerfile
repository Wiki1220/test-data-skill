FROM python:3.11-slim

ARG PYTHON_PROFILE=base
ARG INSTALL_SEM=0

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential curl ca-certificates \
    && if [ "$INSTALL_SEM" = "1" ]; then apt-get install -y --no-install-recommends r-base; fi \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-base.txt requirements-tabular.txt /app/

RUN python -m pip install --upgrade pip \
    && if [ "$PYTHON_PROFILE" = "tabular" ]; then pip install -r requirements-tabular.txt; fi

COPY . /app

RUN if [ "$INSTALL_SEM" = "1" ]; then Rscript /app/scripts/install_sem.R; fi

CMD ["python3", "scripts/orchestrate_request.py", "assets/spec.template.json"]
