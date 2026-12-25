# The C library that reads processes, sensors, power and displays.
library=libsinty-system-core.so.1
mkdir -p "$STAGE$PRIVATE" "$STAGE/usr/lib/pkgconfig" "$STAGE/usr/include/sinty-system"
zig build-lib -dynamic -O ReleaseSafe -fstrip -fPIC -lc \
    -target x86_64-linux-gnu.2.41 -mcpu baseline \
    --cache-dir "$WORK/build/zig" --global-cache-dir "$WORK/build/zig-global" \
    -fsoname=$library -femit-bin="$STAGE$PRIVATE/$library" -fno-emit-h \
    src/system/core/src/core.zig
ln -s $library "$STAGE$PRIVATE/libsinty-system-core.so"
cp src/system/core/include/sinty-system/v1.h "$STAGE/usr/include/sinty-system/"
cat > "$STAGE/usr/lib/pkgconfig/sinty-system-1.pc" <<PC
prefix=/usr
libdir=\${prefix}/lib/singularity/lib
includedir=\${prefix}/include

Name: sinty-system
Description: Processes, sensors, power, displays and devices through a C interface
Version: 1.0
Libs: -L\${libdir} -lsinty-system-core
Cflags: -I\${includedir}
PC
