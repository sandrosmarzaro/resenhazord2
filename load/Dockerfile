# k6 with an AMQP 0-9-1 extension, for the load tests (docs/load-testing.md).
# xk6-k9-amqp replaced the archived grafana/xk6-amqp; its CI builds against k6 v2.3.0.
FROM grafana/xk6:1.5.3@sha256:b2bd5cc79adfd1c3327987ef8f27d2d5c96522ec68bdb1ebb3b94214e6aa1c6c AS builder
RUN xk6 build v2.3.0 --with github.com/mvolejnik/xk6-k9-amqp@v0.1.5 --output /tmp/k6

FROM alpine:3.25@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e
COPY --from=builder /tmp/k6 /usr/local/bin/k6
RUN adduser -D nonroot
USER nonroot
WORKDIR /load
COPY run.sh command_path.js mixes.js scenarios.js ./
ENTRYPOINT ["sh", "run.sh"]
