FROM alpine:3.24
RUN apk add --no-cache pmbootstrap uv git sudo openssh-client heimdall
WORKDIR /workspace
ENTRYPOINT ["uv", "run", "--no-project", "/workspace/pmbootstrap-legacy/pmbootstrap.py", "--as-root", "-c", "/workspace/pmbootstrap.cfg"]
