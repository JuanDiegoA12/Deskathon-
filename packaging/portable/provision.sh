#!/usr/bin/env bash
# Runs as root exclusively inside the dedicated Fedora guest.
set -euo pipefail
[[ "$(getenforce)" == Enforcing && "$(hostname -s)" == timba && -f /mnt/timba/sandbox.tar ]]
status() {
    printf '%s\n' "$1"
    printf '\nTimba · %s\n' "$1" > /dev/tty1 || true
}
trap 'status "La preparación se interrumpió. Comprueba Internet. Timba reintentará automáticamente."' ERR
status "Preparando Fedora. Mantén la ventana abierta durante las descargas."
dnf -y install dnf5-plugins openssl python3.12 python-pip-wheel shadow-utils slirp4netns fuse-overlayfs dbus-daemon \
    zstd xorg-x11-server-Xorg lightdm lightdm-gtk openbox firefox xterm zenity
if [[ ! -e /etc/yum.repos.d/docker-ce.repo ]]; then
    dnf config-manager addrepo --from-repofile=https://download.docker.com/linux/fedora/docker-ce.repo
fi
dnf -y install docker-ce-rootless-extras docker-ce-cli docker-ce
systemctl disable --now docker.socket docker.service
install -d /etc/systemd/system/user@.service.d
printf '[Service]\nDelegate=cpu cpuset io memory pids\n' >/etc/systemd/system/user@.service.d/timba.conf
systemctl daemon-reload
loginctl enable-linger timba
uid=$(id -u timba)
systemctl restart "user@${uid}.service"
as_user() { runuser -u timba -- env HOME=/home/timba XDG_RUNTIME_DIR="/run/user/$uid" DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$uid/bus" "$@"; }
if ! as_user systemctl --user is-active --quiet docker; then
    as_user dockerd-rootless-setuptool.sh install
    as_user systemctl --user enable --now docker
fi
docker_user() { as_user docker --context rootless "$@"; }
status "Verificando el entorno aislado de ejecución."
docker_user load -i /mnt/timba/sandbox.tar
image_id=$(docker_user image inspect --format '{{.Id}}' timba-sandbox:local)
# Both pins identify Juan's export: the OCI index and its Linux/amd64 config.
case "$image_id" in
    sha256:7850b38084b48cb12c0b2cadba251662462e93d1f36ea8024319a7841fba7390|sha256:01e57b85c2f0f3ac1bb9101c6b2be3f37432c71c53bfe313c04ea73627bedc7c) ;;
    *) echo "Docker informó una imagen de validación desconocida." >&2; exit 1 ;;
esac
install -d /opt/timba
printf '%s\n' "$image_id" >/opt/timba/sandbox-id
tar -xzf /mnt/timba/timba.tar.gz -C /opt/timba
python3.12 -m venv /opt/timba/.venv
/opt/timba/.venv/bin/pip install --no-index --require-hashes --find-links=/mnt/timba/wheels -r /mnt/timba/runtime.lock
status "Preparando el motor local de modelos."
if [[ ! -f /opt/timba/.ollama-installed ]]; then
    bundle=$(mktemp)
    trap 'rm -f -- "$bundle"' EXIT
    curl --fail --location --retry 3 -o "$bundle" https://github.com/ollama/ollama/releases/download/v0.40.22/ollama-linux-amd64.tar.zst
    printf '%s  %s\n' 6145ff43ff5238ad5ff4ddec271f45ab87e6f068dd6be8c288b95417e78c4bc2 "$bundle" | sha256sum -c -
    tar --zstd -xf "$bundle" -C /usr/local
    restorecon -R /usr/local/bin /usr/local/lib/ollama
    touch /opt/timba/.ollama-installed
fi
cat >/etc/systemd/system/timba-ollama.service <<'UNIT'
[Unit]
Description=Ollama local para Timba
[Service]
DynamicUser=yes
StateDirectory=timba-ollama
Environment=HOME=/var/lib/timba-ollama
Environment=OLLAMA_NO_CLOUD=1
ExecStart=/usr/local/bin/ollama serve
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now timba-ollama
curl --retry 30 --retry-connrefused -fsS http://127.0.0.1:11434/api/tags >/dev/null
status "Descargando los dos modelos. Esta etapa puede tardar varios minutos."
for model in qwen3:1.7b qwen2.5-coder:3b; do /usr/local/bin/ollama pull "$model"; done
status "Preparando búsqueda local y escritorio."
install -d -o timba -g timba /home/timba/searxng-config
cat >/home/timba/searxng-config/settings.yml <<'SETTINGS'
use_default_settings: true
search:
  formats: [html, json]
server:
  limiter: false
  public_instance: false
SETTINGS
chown timba:timba /home/timba/searxng-config/settings.yml
if ! docker_user inspect timba-searxng >/dev/null 2>&1; then
    docker_user run -d --name timba-searxng --restart unless-stopped \
        -p 127.0.0.1:8888:8080 -v /home/timba/searxng-config:/etc/searxng:Z \
        -v timba-searxng-cache:/var/cache/searxng -e SEARXNG_SECRET="$(openssl rand -hex 32)" \
        searxng/searxng@sha256:90a1434f9681b174675c183054238a37c55da9dac86bd4b0cec14045093eac4b
fi
docker_user start timba-searxng >/dev/null
install -m 755 /mnt/timba/desktop.sh /usr/local/bin/timba-desktop
cat >/usr/share/xsessions/timba.desktop <<'DESKTOP'
[Desktop Entry]
Name=Timba
Type=Application
Exec=/usr/local/bin/timba-desktop
DESKTOP
install -d /etc/lightdm/lightdm.conf.d
printf '[Seat:*]\nautologin-user=timba\nautologin-user-timeout=0\nuser-session=timba\nautologin-session=timba\n' >/etc/lightdm/lightdm.conf.d/60-timba.conf
systemctl enable lightdm
systemctl set-default graphical.target
systemctl start lightdm
touch /var/lib/timba-prepared
