# Builds the online server and the Windows app it offers for download.
FROM golang:1.26-alpine AS build
WORKDIR /src
COPY third third
COPY desktop desktop
COPY atlas/topics.js atlas/study.js atlas/study.css desktop/atlas/
COPY atlas/v desktop/atlas/v
WORKDIR /src/desktop
ENV CGO_ENABLED=0
RUN go build -trimpath -ldflags "-s -w" -o /out/omgraph . \
 && GOOS=windows GOARCH=amd64 go build -trimpath -ldflags "-s -w -H windowsgui -X main.cloudURL=$(cat cloud.txt)" -o /out/OmGraph.exe .

FROM alpine:3.21
RUN adduser -D om && mkdir /data && chown om /data
WORKDIR /srv
COPY site site
# The Android app is stored in parts because of the upload limit.
RUN cat site/download/apk.* > site/download/OmGraph.apk && rm site/download/apk.*
COPY --from=build /out/omgraph .
COPY --from=build /out/OmGraph.exe site/download/OmGraph.exe
USER om
ENV OMGRAPH_DIR=/data
CMD ["./omgraph"]
