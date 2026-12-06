FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
LABEL org.opencontainers.image.revision="2883179ac087d88d3664c2a9733d496e084d1e6d"
WORKDIR /app
ENV SOCIALMEI_RELEASE_SHA=2883179ac087d88d3664c2a9733d496e084d1e6d
COPY requirements-ci-linux-amd64.txt .
RUN python -m pip install --no-cache-dir --only-binary=:all: --no-deps --require-hashes -r requirements-ci-linux-amd64.txt && python -m pip check
COPY *.py ./
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]

