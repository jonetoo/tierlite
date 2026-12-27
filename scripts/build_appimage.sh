#!/usr/bin/env bash
# Gera o AppImage do ZeroTier GUI.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd -- "$ROOT"

APP_NAME="zerotier-gui"
ARCH="${ARCH:-x86_64}"
VENV="${VENV:-$ROOT/.venv}"
BUILD_DIR="$ROOT/build"
PYI_WORK="$BUILD_DIR/pyinstaller-work"
PYI_DIST="$BUILD_DIR/pyinstaller-dist"
TOOLS_DIR="$BUILD_DIR/tools"
APPDIR="$BUILD_DIR/AppDir"
DIST_DIR="$ROOT/dist"
OUTPUT="$DIST_DIR/$APP_NAME-$ARCH.AppImage"
RESOURCES_DIR="$ROOT/src/zerotier_gui/resources"
ICON_SVG="$RESOURCES_DIR/icon.svg"
ICON_PNG="$RESOURCES_DIR/icon.png"

log() { printf '==> %s\n' "$*"; }
die() { printf 'erro: %s\n' "$*" >&2; exit 1; }

download() {
    local url="$1" dest="$2"
    if command -v curl >/dev/null 2>&1; then
        curl -fL --retry 3 --connect-timeout 15 -o "$dest" "$url"
    elif command -v wget >/dev/null 2>&1; then
        wget -O "$dest" "$url"
    else
        die "curl ou wget é necessário para baixar o appimagetool"
    fi
}

command -v python3 >/dev/null 2>&1 || die "python3 não encontrado"
[ -f "$ICON_SVG" ] && [ -f "$ICON_PNG" ] || die "ícones não encontrados em $RESOURCES_DIR"

# 1. Ambiente de build
if [ ! -x "$VENV/bin/python" ]; then
    log "Criando ambiente virtual em $VENV"
    python3 -m venv "$VENV" || die "falha ao criar o venv (instale python-pip/python-venv?)"
fi
if ! "$VENV/bin/python" -c 'import PySide6, PyInstaller' >/dev/null 2>&1; then
    log "Instalando PySide6 e PyInstaller no ambiente virtual…"
    "$VENV/bin/python" -m pip install --disable-pip-version-check \
        -r "$ROOT/requirements.txt" -r "$ROOT/requirements-build.txt" \
        || die "falha ao instalar as dependências de build (é necessário python-pip e acesso à rede)"
fi

# 2. Executável com PyInstaller (onedir)
log "Compilando o aplicativo com PyInstaller…"
rm -rf "$PYI_WORK" "$PYI_DIST" "$APPDIR"
mkdir -p "$PYI_WORK" "$PYI_DIST" "$DIST_DIR"
PYINSTALLER_CONFIG_DIR="$BUILD_DIR/pyinstaller-cache" \
    "$VENV/bin/python" -m PyInstaller \
    --noconfirm --clean --log-level WARN \
    --workpath "$PYI_WORK" --distpath "$PYI_DIST" \
    "$ROOT/packaging/zerotier_gui.spec"
[ -x "$PYI_DIST/$APP_NAME/$APP_NAME" ] || die "o PyInstaller não gerou $PYI_DIST/$APP_NAME/$APP_NAME"

# 3. AppDir
log "Montando o AppDir…"
install -d \
    "$APPDIR/usr/lib" \
    "$APPDIR/usr/bin" \
    "$APPDIR/usr/share/applications" \
    "$APPDIR/usr/share/icons/hicolor/256x256/apps" \
    "$APPDIR/usr/share/icons/hicolor/scalable/apps" \
    "$APPDIR/usr/share/metainfo"
cp -a "$PYI_DIST/$APP_NAME" "$APPDIR/usr/lib/$APP_NAME"
install -m 0755 "$ROOT/packaging/AppRun" "$APPDIR/AppRun"
install -m 0644 "$ROOT/packaging/$APP_NAME.desktop" "$APPDIR/$APP_NAME.desktop"
install -m 0644 "$ROOT/packaging/$APP_NAME.desktop" "$APPDIR/usr/share/applications/$APP_NAME.desktop"
install -m 0644 "$ROOT/packaging/$APP_NAME.metainfo.xml" "$APPDIR/usr/share/metainfo/$APP_NAME.metainfo.xml"
install -m 0644 "$ICON_PNG" "$APPDIR/$APP_NAME.png"
install -m 0644 "$ICON_PNG" "$APPDIR/.DirIcon"
install -m 0644 "$ICON_PNG" "$APPDIR/usr/share/icons/hicolor/256x256/apps/$APP_NAME.png"
install -m 0644 "$ICON_SVG" "$APPDIR/$APP_NAME.svg"
install -m 0644 "$ICON_SVG" "$APPDIR/usr/share/icons/hicolor/scalable/apps/$APP_NAME.svg"
ln -sf "../lib/$APP_NAME/$APP_NAME" "$APPDIR/usr/bin/$APP_NAME"

# 4. appimagetool
if [ -n "${APPIMAGETOOL:-}" ]; then
    [ -x "$APPIMAGETOOL" ] || die "APPIMAGETOOL não é executável: $APPIMAGETOOL"
elif [ -x "$TOOLS_DIR/appimagetool-$ARCH.AppImage" ]; then
    APPIMAGETOOL="$TOOLS_DIR/appimagetool-$ARCH.AppImage"
elif command -v appimagetool >/dev/null 2>&1; then
    APPIMAGETOOL="$(command -v appimagetool)"
else
    mkdir -p "$TOOLS_DIR"
    APPIMAGETOOL="$TOOLS_DIR/appimagetool-$ARCH.AppImage"
    log "Baixando o appimagetool…"
    download "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$ARCH.AppImage" "$APPIMAGETOOL" \
        || die "falha ao baixar o appimagetool"
    chmod +x "$APPIMAGETOOL"
fi

log "Gerando $OUTPUT…"
rm -f "$OUTPUT"
APPIMAGE_EXTRACT_AND_RUN=1 ARCH="$ARCH" "$APPIMAGETOOL" --no-appstream "$APPDIR" "$OUTPUT" \
    || die "o appimagetool falhou"
chmod +x "$OUTPUT"

# 5. Verificação básica
EXPECTED_VERSION="$(PYTHONPATH="$ROOT/src" "$VENV/bin/python" -c 'import zerotier_gui; print(zerotier_gui.__version__)')"
ACTUAL_VERSION="$(APPIMAGE_EXTRACT_AND_RUN=1 "$OUTPUT" --version 2>/dev/null | tr -d '[:space:]')" \
    || die "o AppImage gerado não pôde ser executado"
[ "$ACTUAL_VERSION" = "$EXPECTED_VERSION" ] \
    || die "versão inesperada do AppImage: '$ACTUAL_VERSION' (esperado '$EXPECTED_VERSION')"

SIZE="$(du -h "$OUTPUT" | cut -f1)"
log "Pronto: $OUTPUT ($SIZE, versão $ACTUAL_VERSION)"
