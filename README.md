# Cloudflare 本地网络优选与测速中心 (CF-Speedtest-Web)

基于本地真实宽带网络（自动底层绑定物理网卡，绕过 Mihomo/Clash TUN 代理）的 Cloudflare CDN 优选测速平台。支持双栈部署（IPv4 + IPv6）、公网 IPv6 访问、Web 可视化控制台、自动化 REST API 以及每日定时自动重测。

## 目录索引
- [接口调用详细文档 (API.md)](./API.md)
- [Web 前端控制台](#web-前端控制台)
- [服务管理命令](#服务管理命令)

---

## 快速访问入口

服务默认监听端口：`8989` (双栈 `[::]:8989`)

- **公网 IPv6**：[`http://[2408:820c:8f5f:4a0::a9d]:8989`](http://[2408:820c:8f5f:4a0::a9d]:8989)
- **局域网 IPv4**：[`http://192.168.31.131:8989`](http://192.168.31.131:8989)
- **本机环回**：[`http://127.0.0.1:8989`](http://127.0.0.1:8989)

---

## 极速 API 示例

- **获取当前最优单个 IP**：
  ```bash
  curl -s "http://127.0.0.1:8989/best"
  ```
- **获取前 5 个最优 IP**：
  ```bash
  curl -s "http://127.0.0.1:8989/api/best?top=5"
  ```
- **获取完整 JSON 元数据**：
  ```bash
  curl -s "http://127.0.0.1:8989/api/best?format=json&top=5"
  ```
- **获取最优 IPv6 节点**：
  ```bash
  curl -s "http://127.0.0.1:8989/api/best?type=ipv6&top=3"
  ```
- **获取 Clash 节点订阅 YAML**：
  ```bash
  curl -s "http://127.0.0.1:8989/api/best?format=clash&top=5"
  ```

更多参数与高级调用细节请查阅 [API.md](./API.md)。

---

## 服务管理命令

本项目已接入 systemd 用户守护（已启用 `Linger=yes`），支持开机自启和异常崩溃 3 秒内自动拉起（保活）。

```bash
# 查看状态（包含当前 PID、监听端口及公网访问地址）
./ctl.sh status

# 查看服务实时日志
./ctl.sh log

# 重启服务
./ctl.sh restart

# 停止服务
./ctl.sh stop

# 启动服务
./ctl.sh start
```
