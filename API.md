# Cloudflare CDN 本地网络优选 API 接口使用指南

本项目运行在本地环境，基于物理网卡直连（自动绕过本机代理/TUN），真实测算中国联通宽带直连 Cloudflare 全球 CDN 节点的延迟、丢包率与下行带宽，并通过后台守护任务**每 24 小时（每日）自动重新拉取并测试**，保持节点数据始终最优。

---

## 一、服务访问地址 (双栈支持)

服务同时监听 IPv4 与 IPv6，端口为 `8989`：

| 网络环境 | 访问基准 URL (Base URL) | 说明 |
| :--- | :--- | :--- |
| **Tunnel 全球双栈** | `https://speedtest.ccccharlies.online` | **推荐** 全球免端口直达 (IPv4 + IPv6 + 正规 HTTPS) |
| **公网 IPv6 直连** | `http://[2408:820c:8f5f:4a0::a9d]:8989` | 支持外部 VPS、远程设备、手机公网直接请求 |
| **局域网 IPv4** | `http://192.168.31.131:8989` | 同一 Wi-Fi / 路由器内所有电脑、手机可用 |
| **本地环回** | `http://127.0.0.1:8989` | 本机脚本、Crontab 定时任务使用 |

---

## 二、API 接口完整说明

### 1. 极速纯文本 IP 接口（脚本推荐）

直接返回当前最优节点的纯 IP 地址（以换行符结尾），无需解析 JSON，极度适合在 Shell 脚本中直接赋值给变量。

- **请求路径**：`GET /best` 或 `GET /api/best`
- **请求方法**：`GET`
- **调用示例**：
  ```bash
  # 获取当前第 1 名最优 IP:
  curl -s "http://127.0.0.1:8989/best"
  ```
- **返回内容**：
  ```text
  104.17.69.244
  ```

---

### 2. 获取前 N 个最优 IP 列表

返回多行 IP 地址，一行一个。

- **请求路径**：`GET /api/best?top=N`
- **请求参数**：
  - `top`（或 `limit`）：整数，返回的节点数量（例如 `3`、`5`、`10`）。
- **调用示例**：
  ```bash
  curl -s "http://192.168.31.131:8989/api/best?top=3"
  ```
- **返回内容**：
  ```text
  104.17.69.244
  162.159.128.253
  162.159.136.89
  ```

---

### 3. 完整 JSON 结构接口（带机房与测速元数据）

返回包含节点延迟、丢包率、实测下载速度、Cloudflare 机房代号（Colo）以及上次测速时间与下次预计自动刷新时间的完整数据。

- **请求路径**：`GET /api/best?format=json`
- **可选参数**：
  - `top`：返回节点数量，默认为 `5`。
  - `type`：协议筛选（`ipv4` 或 `ipv6`，默认 `all`）。
  - `colo`：按机房筛选（例如 `LAX`、`HKG`、`NRT`、`SJC`）。
- **调用示例**：
  ```bash
  curl -s "http://127.0.0.1:8989/api/best?format=json&top=2"
  ```
- **返回内容**：
  ```json
  {
    "success": true,
    "updated_at": "2026-09-03 22:51:20",
    "next_refresh_at": "2026-09-04 22:51:20",
    "auto_refresh_hours": 24,
    "count": 2,
    "best": {
      "ip": "104.17.69.244",
      "type": "ipv4",
      "tag": "Uouin 优选节点库",
      "port": 443,
      "loss": 0.0,
      "min_latency": 190.6,
      "avg_latency": 194.8,
      "max_latency": 199.1,
      "jitter": 8.6,
      "colo": "LAX",
      "colo_city": "洛杉矶",
      "colo_flag": "🇺🇸",
      "colo_country": "美国",
      "tls_time": 238.4,
      "speed_mBps": 0.29,
      "speed_mbps": 2.44,
      "tested_at": 1788447080
    },
    "nodes": [
      {
        "ip": "104.17.69.244",
        "type": "ipv4",
        "colo": "LAX",
        "colo_city": "洛杉矶",
        "avg_latency": 194.8,
        "loss": 0.0,
        "speed_mBps": 0.29,
        "speed_mbps": 2.44
      },
      {
        "ip": "162.159.128.253",
        "type": "ipv4",
        "colo": "HKG",
        "colo_city": "香港",
        "avg_latency": 192.0,
        "loss": 0.0,
        "speed_mBps": 0.27,
        "speed_mbps": 2.3
      }
    ]
  }
  ```

---

### 4. 协议过滤：仅获取 IPv6 或 IPv4 最优节点

- **仅获取 IPv6 节点**：
  ```bash
  curl -s "http://[2408:820c:8f5f:4a0::a9d]:8989/api/best?type=ipv6&top=2"
  ```
  *返回示例*：
  ```text
  2a06:98c1:3121:0:ef18:6ab0:b648:d756
  2606:4700:3030::1
  ```
- **仅获取 IPv4 节点**：
  ```bash
  curl -s "http://127.0.0.1:8989/api/best?type=ipv4&top=2"
  ```

---

### 5. 导出 Mihomo / Clash 节点 YAML 配置

自动将最新测出的优选 IP 填入预置的 VLESS/WS/TLS 节点模板中，直接生成可粘贴进 Clash/Mihomo 的配置片段。

- **请求路径**：`GET /api/best?format=clash&top=N`
- **调用示例**：
  ```bash
  curl -s "http://127.0.0.1:8989/api/best?format=clash&top=2"
  ```
- **返回内容**：
  ```yaml
  - name: CF优选-洛杉矶-01
    type: vless
    server: 104.17.69.244
    port: 2053
    uuid: beb52ada-27f1-4052-8990-5b80de94fd7a
    network: ws
    tls: true
    udp: false
    servername: proxy.ccccharlies.online
    ws-opts:
      path: /3k49q28cq5wx
      headers:
        Host: proxy.ccccharlies.online
  - name: CF优选-香港-02
    type: vless
    server: 162.159.128.253
    port: 2053
    uuid: beb52ada-27f1-4052-8990-5b80de94fd7a
    network: ws
    tls: true
    udp: false
    servername: proxy.ccccharlies.online
    ws-opts:
      path: /3k49q28cq5wx
      headers:
        Host: proxy.ccccharlies.online
  ```

---

### 6. 主动触发全量刷新与重新测速接口

如果不想等待 24 小时定时任务，可以随时通过该接口命令后台立即拉取新节点并开始本地测速。

- **请求路径**：`GET /api/refresh` 或 `POST /api/refresh`
- **调用示例**：
  ```bash
  curl -s "http://127.0.0.1:8989/api/refresh"
  ```
- **返回内容**：
  ```json
  {"success": true, "message": "已触发全量节点刷新与本地重新测速"}
  ```

---

## 三、常用实战脚本示例

### 场景 1：Shell 脚本获取最优 IP 并打印
```bash
#!/bin/bash
CF_IP=$(curl -s --connect-timeout 3 "http://127.0.0.1:8989/best")
if [ -n "$CF_IP" ]; then
    echo "[$(date)] 成功获取今日最优 CF IP: $CF_IP"
else
    echo "获取优选 IP 失败"
fi
```

### 场景 2：外部 VPS 跨公网拉取（通过公网 IPv6）
在您的远程 VPS 服务器上执行：
```bash
# 从本地手机/设备拉取今日最优 IP:
curl -6 -s "http://[2408:820c:8f5f:4a0::a9d]:8989/best"
```

### 场景 3：Python 自动化调用
```python
import urllib.request
import json

url = "http://127.0.0.1:8989/api/best?format=json&top=3"
with urllib.request.urlopen(url, timeout=5) as resp:
    data = json.loads(resp.read().decode())
    print("更新时间:", data["updated_at"])
    print("最优节点 IP:", data["best"]["ip"], "延迟:", data["best"]["avg_latency"], "ms")
```

---

## 四、服务守护与开机自启动管理

该服务已由 systemd 用户管理器接管并开启了 `Linger=yes` 常驻，拥有**开机自启动**和**异常崩溃 3 秒内自动拉起（保活）**特性。

常用管理命令：

```bash
# 查看服务运行状态与访问链接
/home/user/Projects/cf-speedtest-web/ctl.sh status

# 查看实时运行日志
/home/user/Projects/cf-speedtest-web/ctl.sh log
# 或者使用 journalctl:
journalctl --user -u cf-speedtest.service -f

# 重启服务
/home/user/Projects/cf-speedtest-web/ctl.sh restart

# 停止服务
/home/user/Projects/cf-speedtest-web/ctl.sh stop

# 启动服务
/home/user/Projects/cf-speedtest-web/ctl.sh start
```
