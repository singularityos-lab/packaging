# The compositor carries its own wlroots and scenefx.
if [ -n "${COMPOSITOR_PREFIX:-}" ]; then
    export PKG_CONFIG_PATH=$COMPOSITOR_PREFIX/lib/pkgconfig:$COMPOSITOR_PREFIX/share/pkgconfig
fi
build=$WORK/build/sinty-compositor
rm -rf "$build"
meson setup "$build" . --prefix=/usr --libdir=lib --sysconfdir=/etc \
    --buildtype=release -Dstrip=true --default-library=static \
    --force-fallback-for=wlroots,wlroots-0.20,scenefx,scenefx-0.5,libsfdo \
    -Dxwayland=enabled -Dman-pages=disabled -Dicon=disabled \
    -Dwlroots:examples=false -Dwlroots:xcb-errors=disabled \
    -Dwlroots:backends=libinput,drm -Dwlroots:renderers=gles2
meson compile -C "$build"
DESTDIR=$STAGE meson install -C "$build" --no-rebuild --skip-subprojects
