# The speech service, with eSpeak NG as the voice that is always there.
GOTOOLCHAIN=auto CGO_ENABLED=0 GOCACHE="$WORK/build/go" GOPATH="$WORK/build/gopath" \
    make DESTDIR="$STAGE" PREFIX=/usr install
