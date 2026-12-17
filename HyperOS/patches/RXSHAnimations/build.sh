#!/usr/bin/env bash
# Builds RXSHAnimations.apk and the Magisk module zip without Gradle,
# using the SDK tools that ship in the LineageOS source tree.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
: "${LOS:?Set LOS to the LineageOS checkout containing the Android SDK prebuilts}"
ANDROID_JAR="$LOS/prebuilts/sdk/36/public/android.jar"
AAPT2="$LOS/prebuilts/sdk/tools/linux/bin/aapt2"
D8_JAR="$LOS/prebuilts/r8/r8.jar"
ZIPALIGN="$LOS/prebuilts/build-tools/linux-x86/bin/zipalign"
APKSIGNER_JAR="$LOS/prebuilts/sdk/tools/linux/lib/apksigner.jar"
KEY_PK8="$LOS/build/make/target/product/security/testkey.pk8"
KEY_PEM="$LOS/build/make/target/product/security/testkey.x509.pem"

SRC="$HERE/src"
OUT="$HERE/build"
rm -rf "$OUT"; mkdir -p "$OUT/gen" "$OUT/classes" "$OUT/dex"

echo "[1/6] Compiling resources..."
"$AAPT2" compile --dir "$SRC/res" -o "$OUT/res.zip"

echo "[2/6] Linking manifest + resources..."
"$AAPT2" link -I "$ANDROID_JAR" --manifest "$SRC/AndroidManifest.xml" \
    --java "$OUT/gen" -o "$OUT/base.apk" "$OUT/res.zip"

echo "[3/6] Compiling Java..."
# argument files keep paths with spaces intact
find "$SRC/java" "$OUT/gen" -name '*.java' | sed 's/.*/"&"/' > "$OUT/sources.txt"
javac -source 11 -target 11 -Xlint:-options -encoding UTF-8 \
    -classpath "$ANDROID_JAR" -d "$OUT/classes" @"$OUT/sources.txt"

echo "[4/6] Dexing..."
(cd "$OUT/classes" && zip -q -r "$OUT/classes.zip" .)
java -cp "$D8_JAR" com.android.tools.r8.D8 --release --min-api 30 \
    --lib "$ANDROID_JAR" --output "$OUT/dex" "$OUT/classes.zip"

echo "[5/6] Packaging + aligning + signing..."
cp "$OUT/base.apk" "$OUT/unsigned.apk"
(cd "$OUT/dex" && zip -q -j "$OUT/unsigned.apk" classes.dex)
"$ZIPALIGN" -f -p 4 "$OUT/unsigned.apk" "$OUT/aligned.apk"
java -jar "$APKSIGNER_JAR" sign --key "$KEY_PK8" --cert "$KEY_PEM" \
    --out "$HERE/RXSHAnimations.apk" "$OUT/aligned.apk"
java -jar "$APKSIGNER_JAR" verify "$HERE/RXSHAnimations.apk"

echo "[6/6] Building Magisk module (installs the app as a privileged system app)..."
MOD="$OUT/module"
mkdir -p "$MOD/system/priv-app/RXSHSettings" "$MOD/system/etc/permissions" "$MOD/META-INF/com/google/android"
cp "$HERE/RXSHAnimations.apk" "$MOD/system/priv-app/RXSHSettings/RXSHSettings.apk"
# Whitelist the privileged permissions so they are granted (required when privapp enforcement is on)
cat > "$MOD/system/etc/permissions/privapp-permissions-com.rxsh.animations.xml" <<'EOF2'
<?xml version="1.0" encoding="utf-8"?>
<permissions>
    <privapp-permissions package="com.rxsh.animations">
        <permission name="android.permission.WRITE_SECURE_SETTINGS"/>
        <permission name="android.permission.FORCE_STOP_PACKAGES"/>
    </privapp-permissions>
</permissions>
EOF2
cat > "$MOD/module.prop" <<'EOF'
id=rxsh_animations
name=RXSH Settings
version=1.5
versionCode=6
author=Rishi
description=iPadOS-style RXSH Settings: animations, Hyper Island, status bar, home screen, assistant, visual effects.
EOF
cat > "$MOD/service.sh" <<'EOF'
#!/system/bin/sh
# Grant the permission needed to change animation settings (idempotent)
until [ "$(getprop sys.boot_completed)" = "1" ]; do sleep 2; done
pm grant com.rxsh.animations android.permission.WRITE_SECURE_SETTINGS 2>/dev/null
EOF
cat > "$MOD/customize.sh" <<'EOF'
SKIPUNZIP=0
ui_print "- RXSH Settings: installs as a privileged system app; reboot to finish"
EOF
printf '#!/sbin/sh\n#MAGISK\n' > "$MOD/META-INF/com/google/android/updater-script"
cat > "$MOD/META-INF/com/google/android/update-binary" <<'EOF'
#!/sbin/sh
umask 022
ui_print() { echo "$1"; }
OUTFD=$2
ZIPFILE=$3
. /data/adb/magisk/util_functions.sh
install_module
exit 0
EOF
rm -f "$HERE/RXSHAnimations_Module.zip"
(cd "$MOD" && zip -q -r "$HERE/RXSHAnimations_Module.zip" .)

echo "Done:"
ls -l "$HERE/RXSHAnimations.apk" "$HERE/RXSHAnimations_Module.zip"
