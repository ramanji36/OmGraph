#!/bin/bash
# Builds out/OmGraph.exe and out/OmGraph.apk from one shared UI.
set -euo pipefail
cd "$(dirname "$0")"
CLOUD="${CLOUD-$(cat desktop/cloud.txt)}"; export CLOUD
python3 - <<'P'
import base64,glob
fam={"instrument-sans":"Instrument Sans","newsreader":"Newsreader","jetbrains-mono":"JetBrains Mono","nunito":"Nunito","caveat":"Caveat"}
css=""
for k,n in fam.items():
    f=f"art/fonts/{k}-latin-wght-normal.woff2"
    css+=f'@font-face{{font-family:"{n} Variable";font-weight:100 900;src:url(data:font/woff2;base64,{base64.b64encode(open(f,"rb").read()).decode()}) format("woff2")}}\n'
import os
h=open("ui/index.src.html").read().replace("/*CLOUD*/",os.environ.get("CLOUD","")).replace("/*FONTS*/",css)
for o in("desktop/ui/index.html","android/assets/index.html"): open(o,"w").write(h)
P
# CP Atlas files, shared by all three versions
for d in desktop/atlas android/assets/atlas; do rm -rf $d; mkdir -p $d; cp -r atlas/v atlas/topics.js atlas/study.js atlas/study.css $d/; done
# icons
python3 - <<'P'
s=open("art/icon.svg").read(); i=s.index(">")+1
def w(f,body,vb="0 0 108 108"): open(f,"w").write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}">{body}</svg>')
g=s[i:].replace("</svg>","")
w("art/fg.svg",g); w("art/full.svg",'<rect x="18" y="18" width="72" height="72" rx="17" fill="#1F6F54"/>'+g,"18 18 72 72")
P
rsvg-convert -w 432 art/fg.svg -o android/res/mipmap-xxxhdpi/ic_fg.png
for p in 192:xxxhdpi 144:xxhdpi 96:xhdpi; do rsvg-convert -w ${p%%:*} art/full.svg -o android/res/mipmap-${p##*:}/ic_launcher.png; done
for s in 16 24 32 48 64 256; do rsvg-convert -w $s art/full.svg -o art/i$s.png; done
convert art/i16.png art/i24.png art/i32.png art/i48.png art/i64.png art/i256.png art/icon.ico
cat > android/res/mipmap-anydpi-v26/ic_launcher.xml <<'X'
<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android"><background android:drawable="@color/icon_bg"/><foreground android:drawable="@mipmap/ic_fg"/></adaptive-icon>
X
grep -q icon_bg android/res/values/r.xml || sed -i 's|<color name="paper">|<color name="icon_bg">#1F6F54</color>\n    <color name="paper">|' android/res/values/r.xml
# Windows
cat > art/app.rc <<'R'
1 ICON "art/icon.ico"
1 24 "art/app.manifest"
1 VERSIONINFO
FILEVERSION 1,0,0,0
PRODUCTVERSION 1,0,0,0
BEGIN
 BLOCK "StringFileInfo" BEGIN BLOCK "040904b0" BEGIN
  VALUE "FileDescription","OmGraph"
  VALUE "ProductName","OmGraph"
  VALUE "FileVersion","1.0"
  VALUE "ProductVersion","1.0"
 END END
 BLOCK "VarFileInfo" BEGIN VALUE "Translation",0x409,1200 END
END
R
cat > art/app.manifest <<'M'
<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0"><trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges><requestedExecutionLevel level="asInvoker" uiAccess="false"/></requestedPrivileges></security></trustInfo><compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application><supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/></application></compatibility></assembly>
M
x86_64-w64-mingw32-windres --preprocessor=gcc --preprocessor-arg=-E --preprocessor-arg=-xc --preprocessor-arg=-DRC_INVOKED art/app.rc -O coff -o desktop/app_windows_amd64.syso
export GOFLAGS=-mod=mod GOPROXY=off GONOSUMDB=* GONOSUMCHECK=1 GOTOOLCHAIN=local
(cd desktop && go vet . && GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build -trimpath -ldflags "-s -w -H windowsgui -X main.cloudURL=${CLOUD:-}" -o ../out/OmGraph.exe . && go build -ldflags "-X main.cloudURL=${CLOUD:-}" -o ../out/omgraph-test .)
# Android
unset JAVA_TOOL_OPTIONS; SDK=/usr/lib/android-sdk/platforms/android-23/android.jar; W=$(mktemp -d); A=android
mkdir -p $W/gen $W/cls
aapt package -f -m -J $W/gen -M $A/AndroidManifest.xml -S $A/res -A $A/assets -I $SDK -0 arsc -F $W/a.apk
javac -nowarn -Xlint:-options -source 8 -target 8 -bootclasspath $SDK -d $W/cls $(find $A/src $W/gen -name '*.java')
dalvik-exchange --dex --min-sdk-version=26 --output=$W/classes.dex $W/cls
(cd $W && aapt add a.apk classes.dex >/dev/null)
zipalign -f -p 4 $W/a.apk $W/b.apk
# Keep android/omgraph.jks: updates only install over the app when signed with the same key.
[ -f $A/omgraph.jks ] || keytool -genkeypair -keystore $A/omgraph.jks -storepass omgraph1 -alias om -keyalg RSA -keysize 3072 -validity 20000 -dname "CN=OmGraph" 2>/dev/null
apksigner sign --ks $A/omgraph.jks --ks-pass pass:omgraph1 --out out/OmGraph.apk $W/b.apk
cp out/OmGraph.apk site/download/OmGraph.apk
rm -f out/*.idsig; rm -r $W
apksigner verify -v out/OmGraph.apk | head -5; aapt dump badging out/OmGraph.apk | head -8; ls -la out
