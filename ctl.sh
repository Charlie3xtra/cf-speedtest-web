#!/bin/sh
DIR="$(cd "$(dirname "$0")" && pwd)"

case "$1" in
    start)
        systemctl --user start cf-speedtest.service
        echo "[+] cf-speedtest 服务已启动 (systemd)"
        systemctl --user status cf-speedtest.service --no-pager
        ;;
    stop)
        systemctl --user stop cf-speedtest.service
        echo "[+] cf-speedtest 服务已停止"
        ;;
    restart)
        systemctl --user restart cf-speedtest.service
        echo "[+] cf-speedtest 服务已重启"
        systemctl --user status cf-speedtest.service --no-pager
        ;;
    status)
        systemctl --user status cf-speedtest.service --no-pager
        echo ""
        echo "======================================================"
        echo " 🌐 本地访问:     http://127.0.0.1:8989"
        LAN_IP=$(ip -4 addr show wlan0 2>/dev/null | grep -oE 'inet [0-9.]+' | awk '{print $2}')
        if [ -n "$LAN_IP" ]; then
            echo " 🏠 局域网 IPv4:   http://$LAN_IP:8989"
        fi
        PUB_V6=$(ip -6 addr show wlan0 2>/dev/null | grep -oE 'inet6 [0-9a-f:]+' | awk '{print $2}' | grep -v '^fe80' | head -n 1)
        if [ -n "$PUB_V6" ]; then
            echo " 🌍 公网 IPv6:     http://[$PUB_V6]:8989"
        fi
        echo " 📡 极速 API:      http://127.0.0.1:8989/best"
        echo "======================================================"
        ;;
    log)
        journalctl --user -u cf-speedtest.service -f
        ;;
    *)
        python3 "$DIR/server.py" "$@"
        ;;
esac
