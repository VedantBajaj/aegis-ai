# Community MinIO is source-only. Compile the pinned upstream security release
# inside Docker, keeping Go and build caches out of the runtime image.
FROM golang:1.26-alpine AS builder
RUN apk add --no-cache git ca-certificates
ENV CGO_ENABLED=0 GOMAXPROCS=2 GOMEMLIMIT=1550MiB
RUN go install -trimpath -ldflags="-s -w" github.com/minio/minio@RELEASE.2025-10-15T17-29-55Z

FROM alpine:3.23
COPY --from=builder /go/bin/minio /usr/local/bin/minio
RUN mkdir /data && chown 10001:10001 /data
USER 10001:10001
ENV HOME=/tmp MINIO_BROWSER=off MINIO_UPDATE=off
ENTRYPOINT ["minio"]
CMD ["server", "/data"]
