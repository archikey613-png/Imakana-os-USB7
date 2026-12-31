#!/bin/bash
# Debian 13 で実行: sudo bash build.sh （GitHubでは自動実行。ビルド時だけネット接続が必要）
set -e
SRC="$(cd "$(dirname "$0")" && pwd)"
apt-get update && apt-get install -y live-build
rm -rf /root/imakana-build && mkdir -p /root/imakana-build && cd /root/imakana-build
lb config --distribution trixie --binary-images iso-hybrid --debian-installer none \
  --archive-areas "main contrib non-free-firmware" \
  --bootappend-live "boot=live components persistence locales=ja_JP.UTF-8 keyboard-layouts=jp timezone=Asia/Tokyo"
I=config/includes.chroot_after_packages
mkdir -p config/package-lists $I/opt/imakana/music $I/etc/profile.d $I/etc/skel/.config/fcitx5
echo "xserver-xorg xinit openbox chromium python3 fonts-noto-cjk pipewire-audio polkitd fcitx5 fcitx5-mozc locales firmware-linux firmware-sof-signed firmware-iwlwifi edict kanjidic x11-xserver-utils" | tr " " "\n" > config/package-lists/imakana.list.chroot
cp "$SRC/index.html" "$SRC/server.py" $I/opt/imakana/
cp "$SRC"/music/*.mp3 $I/opt/imakana/music/ 2>/dev/null || echo "注意: music/ に mp3 がありません"
cat > $I/opt/imakana/session.sh <<'S'
#!/bin/sh
export GTK_IM_MODULE=fcitx XMODIFIERS=@im=fcitx
setxkbmap jp
xset s off -dpms
openbox &
fcitx5 -d
python3 /opt/imakana/server.py &
sleep 2
while true; do
  chromium --kiosk --no-first-run --password-store=basic --disable-translate http://127.0.0.1:8765
  sleep 1
done
S
cat > $I/etc/profile.d/zz-imakana.sh <<'S'
if [ "$(tty)" = /dev/tty1 ]; then startx /bin/sh /opt/imakana/session.sh; echo "IMAKANA: screen failed to start. Please take a photo of this screen."; fi
S
printf '[Groups/0]\nName=Default\nDefault Layout=jp\nDefaultIM=mozc\n[Groups/0/Items/0]\nName=keyboard-jp\n[Groups/0/Items/1]\nName=mozc\n[GroupOrder]\n0=Default\n' > $I/etc/skel/.config/fcitx5/profile
lb build
cp ./*.iso "$SRC/imakana-os.iso"
echo "完成: $SRC/imakana-os.iso"
