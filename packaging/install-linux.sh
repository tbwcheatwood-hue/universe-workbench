#!/bin/sh
# User-level Linux install.  No root, no system packages.
set -eu
SRC=$(cd "$(dirname "$0")/.." && pwd)
PREFIX=${PREFIX:-$HOME/.local}
DEST="$PREFIX/share/universe-workbench"
mkdir -p "$DEST" "$PREFIX/bin" "$PREFIX/share/applications" \
    "$PREFIX/share/icons/hicolor/scalable/apps"
echo "Installing to $DEST"
# Copy the source without the local environment or caches.
(cd "$SRC" && tar --exclude=.git --exclude=.venv --exclude=__pycache__ --exclude=dist --exclude='*.pyc' -cf - .) \
    | (cd "$DEST" && tar -xf -)
chmod +x "$DEST/setup.sh" "$DEST/run.sh" "$DEST/run.py" "$DEST/packaging/"*.sh
cp "$DEST/packaging/icon.svg" "$PREFIX/share/icons/hicolor/scalable/apps/universe-workbench.svg"
"$DEST/setup.sh" >/dev/null
cat > "$PREFIX/bin/universe-workbench" <<EOF
#!/bin/sh
exec "$DEST/run.sh" "\$@"
EOF
chmod +x "$PREFIX/bin/universe-workbench"
sed "s|@DEST@|$DEST|g" "$SRC/packaging/universe-workbench.desktop" \
    > "$PREFIX/share/applications/universe-workbench.desktop"
echo "Launcher: $PREFIX/bin/universe-workbench"
echo "Menu entry: $PREFIX/share/applications/universe-workbench.desktop"
