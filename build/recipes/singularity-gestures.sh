# The hand tracking library and the program that moves the pointer with it.
bash scripts/bootstrap-runtime.sh x86_64
rm -rf "$WORK/build/gestures"
meson setup "$WORK/build/gestures" . --prefix=/usr --libdir=lib --buildtype=release \
    -Dstrip=true -Dlab=false
meson compile -C "$WORK/build/gestures"
DESTDIR="$STAGE" meson install -C "$WORK/build/gestures" --no-rebuild
mkdir -p "$STAGE$PRIVATE"
mv "$STAGE"/usr/lib/libsingularity-gesture.so* "$STAGE$PRIVATE/"
rm -rf "$STAGE/usr/include" "$STAGE/usr/lib/pkgconfig"
patchelf --set-rpath "$PRIVATE" "$STAGE/usr/bin/singularity-hand-control"
