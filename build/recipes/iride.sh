# The icon compiler, its library and the image loader.
# The compiler stays in the build: only the library and the loader ship.
iride() {
    PKG_CONFIG_PATH=/opt/gtk/lib/pkgconfig LDFLAGS=-Wl,--disable-new-dtags,-rpath,/opt/gtk/lib \
        make BUILD_DIR="$WORK/build/iride" DESTDIR="$1" PREFIX=/usr \
        FOUNDATION_STAGE0=foundationc CC=cc AR=ar CFLAGS=-O2 \
        PIXBUF_DIR="lib/$(dpkg-architecture -qDEB_HOST_MULTIARCH)/gdk-pixbuf-2.0/2.10.0/loaders" "$2"
}
iride "$STAGE" install-lib
iride "$STAGE" install-pixbuf
iride "$WORK/prefix" install-cli
mkdir -p "$STAGE$PRIVATE"
mv "$STAGE/usr/lib/libiride.so" "$STAGE$PRIVATE/"
