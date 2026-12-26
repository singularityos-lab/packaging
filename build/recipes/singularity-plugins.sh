# The shell and Files carry the code of their plugins; these files list them.
for file in */*.plugin; do
    install -Dm644 "$file" "$STAGE/usr/lib/singularity/plugins/$file"
done
