# The icon compiler, its library and the image loader.
# The compiler stays in the build: only the library and the loader ship.
PKG_CONFIG_PATH=/opt/gtk/lib/pkgconfig LDFLAGS=-Wl,-rpath,/opt/gtk/lib \
    make BUILD_DIR="$WORK/build/iride" DESTDIR="$STAGE" PREFIX=/usr \
    FOUNDATION_STAGE0=foundationc CC=cc AR=ar CFLAGS=-O2 \
    PIXBUF_DIR="lib/$(dpkg-architecture -qDEB_HOST_MULTIARCH)/gdk-pixbuf-2.0/2.10.0/loaders" \
    install-lib install-pixbuf install-cli
