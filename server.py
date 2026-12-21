#!/usr/bin/env python3
"""
Cloudflare CDN Preferred Node Tester & Web UI
Dual-Stack (IPv4 + IPv6) Server with Direct Interface Binding
Daily Auto-Refresh Worker & Optimal Node REST API
"""

import os
import sys
import time
import json
import socket
import ssl
import re
import ipaddress
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
WEB_DIR = os.path.join(BASE_DIR, "web")
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
RESULTS_FILE = os.path.join(DATA_DIR, "results.json")
CANDIDATES_FILE = os.path.join(DATA_DIR, "candidates.json")
PID_FILE = os.path.join(BASE_DIR, "server.pid")
LOG_FILE = os.path.join(BASE_DIR, "server.log")

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(WEB_DIR, exist_ok=True)

# Datacenter mapping: CF-RAY colo code to City, Flag, Country
COLO_MAP = {
    "HKG": {"city": "香港", "flag": "🇭🇰", "country": "中国香港"},
    "TPE": {"city": "台北", "flag": "🇹🇼", "country": "中国台湾"},
    "NRT": {"city": "东京", "flag": "🇯🇵", "country": "日本"},
    "KIX": {"city": "大阪", "flag": "🇯🇵", "country": "日本"},
    "ICN": {"city": "首尔", "flag": "🇰🇷", "country": "韩国"},
    "SIN": {"city": "新加坡", "flag": "🇸🇬", "country": "新加坡"},
    "BKK": {"city": "曼谷", "flag": "🇹🇭", "country": "泰国"},
    "KUL": {"city": "吉隆坡", "flag": "🇲🇾", "country": "马来西亚"},
    "MNL": {"city": "马尼拉", "flag": "🇵🇭", "country": "菲律宾"},
    "SJC": {"city": "圣何塞", "flag": "🇺🇸", "country": "美国"},
    "LAX": {"city": "洛杉矶", "flag": "🇺🇸", "country": "美国"},
    "SFO": {"city": "旧金山", "flag": "🇺🇸", "country": "美国"},
    "SEA": {"city": "西雅图", "flag": "🇺🇸", "country": "美国"},
    "ORD": {"city": "芝加哥", "flag": "🇺🇸", "country": "美国"},
    "DFW": {"city": "达拉斯", "flag": "🇺🇸", "country": "美国"},
    "IAD": {"city": "杜勒斯", "flag": "🇺🇸", "country": "美国"},
    "JFK": {"city": "纽约", "flag": "🇺🇸", "country": "美国"},
    "EWR": {"city": "纽瓦克", "flag": "🇺🇸", "country": "美国"},
    "FRA": {"city": "法兰克福", "flag": "🇩🇪", "country": "德国"},
    "LHR": {"city": "伦敦", "flag": "🇬🇧", "country": "英国"},
    "CDG": {"city": "巴黎", "flag": "🇫🇷", "country": "法国"},
    "AMS": {"city": "阿姆斯特丹", "flag": "🇳🇱", "country": "荷兰"},
    "SYD": {"city": "悉尼", "flag": "🇦🇺", "country": "澳大利亚"},
    "MEL": {"city": "墨尔本", "flag": "🇦🇺", "country": "澳大利亚"}
}

DEFAULT_CONFIG = {
    "port": 8989,
    "interface": "wlan0",
    "test_port": 443,
    "sni": "speed.cloudflare.com",
    "ping_count": 3,
    "concurrency": 20,
    "speedtest_enabled": True,
    "speedtest_top_n": 10,
    "speedtest_bytes": 5000000,   # 5MB
    "speedtest_timeout": 5,        # 5 seconds max per node
    "auto_test_hours": 24,         # 24 = daily auto-refresh
    "sources": [
        {
            "id": "uouin",
            "name": "Uouin 优选节点库",
            "url": "https://api.uouin.com/cloudflare.html",
            "enabled": True,
            "type": "html"
        },
        {
            "id": "090227",
            "name": "090227 优选节点 (电信/联通/移动)",
            "url": "https://addressesapi.090227.xyz/CloudFlareYes",
            "enabled": True,
            "type": "text"
        },
        {
            "id": "ymyuuu",
            "name": "GitHub BestCF 推荐节点",
            "url": "https://raw.githubusercontent.com/ymyuuu/IPDB/main/bestcf.txt",
            "enabled": True,
            "type": "text"
        },
        {
            "id": "164746",
            "name": "164746 高速推荐节点",
            "url": "https://ip.164746.xyz/ipTop.html",
            "enabled": True,
            "type": "text"
        },
        {
            "id": "cf_ipv6",
            "name": "Cloudflare 官方优选 IPv6 节点",
            "url": "builtin_ipv6",
            "enabled": True,
            "type": "builtin"
        },
        {
            "id": "custom_vps",
            "name": "用户自定义 VPS 接口",
            "url": "",
            "enabled": False,
            "type": "text"
        }
    ],
    "vless_template": {
        "uuid": "beb52ada-27f1-4052-8990-5b80de94fd7a",
        "port": 2053,
        "servername": "proxy.ccccharlies.online",
        "path": "/3k49q28cq5wx"
    }
}

BUILTIN_IPV6_SAMPLES = [
    {"ip": "2606:4700::6810:84e5", "tag": "CF-IPv6-Anycast", "type": "ipv6"},
    {"ip": "2606:4700:d0::1", "tag": "CF-IPv6-Direct", "type": "ipv6"},
    {"ip": "2606:4700:10::6814:1", "tag": "CF-IPv6-Edge1", "type": "ipv6"},
    {"ip": "2606:4700:3000::1", "tag": "CF-IPv6-Edge2", "type": "ipv6"},
    {"ip": "2606:4700:3030::1", "tag": "CF-IPv6-Edge3", "type": "ipv6"},
    {"ip": "2606:4700:3037::1", "tag": "CF-IPv6-Edge4", "type": "ipv6"},
    {"ip": "2400:cb00:2049:1::c629:8264", "tag": "CF-IPv6-AP", "type": "ipv6"},
    {"ip": "2400:cb00:f00e::1", "tag": "CF-IPv6-AP2", "type": "ipv6"},
    {"ip": "2405:b500::1", "tag": "CF-IPv6-AP3", "type": "ipv6"},
    {"ip": "2a06:98c0:3600::1", "tag": "CF-IPv6-EU", "type": "ipv6"},
    {"ip": "2c0f:f248::1", "tag": "CF-IPv6-AF", "type": "ipv6"}
]

class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.config = self.load_config()
        self.candidates = self.load_candidates()
        self.results = self.load_results()
        self.is_testing = False
        self.is_fetching = False
        self.stop_requested = False
        self.progress = {
            "phase": "idle",
            "total": 0,
            "current": 0,
            "current_ip": "",
            "message": "就绪",
            "percent": 0
        }
        self.live_results = []
        self.sys_info_cache = {}
        self.sys_info_time = 0

    def load_config(self):
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                    for k, v in DEFAULT_CONFIG.items():
                        if k not in cfg:
                            cfg[k] = v
                    return cfg
            except Exception as e:
                print(f"[Warn] Failed to load config: {e}")
        return dict(DEFAULT_CONFIG)

    def save_config(self):
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(self.config, f, ensure_ascii=False, indent=2)

    def load_candidates(self):
        if os.path.exists(CANDIDATES_FILE):
            try:
                with open(CANDIDATES_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return []

    def save_candidates(self):
        with open(CANDIDATES_FILE, "w", encoding="utf-8") as f:
            json.dump(self.candidates, f, ensure_ascii=False, indent=2)

    def load_results(self):
        if os.path.exists(RESULTS_FILE):
            try:
                with open(RESULTS_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return []

    def save_results(self):
        with open(RESULTS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.results, f, ensure_ascii=False, indent=2)

state = State()

def get_network_info():
    """Retrieve local and public IPv4/IPv6 network information."""
    now = time.time()
    if state.sys_info_cache and (now - state.sys_info_time < 30):
        return state.sys_info_cache

    info = {
        "local_ipv4": [],
        "local_ipv6": [],
        "public_ipv4": "",
        "public_ipv6": "",
        "isp": "中国联通 (China Unicom)",
        "default_iface": "wlan0"
    }

    try:
        p = subprocess.run(['ip', '-json', 'addr'], capture_output=True, text=True, timeout=2)
        if p.returncode == 0:
            data = json.loads(p.stdout)
            for iface in data:
                ifname = iface.get('ifname', '')
                if ifname in ['lo', 'Meta', 'usb0']:
                    continue
                for a in iface.get('addr_info', []):
                    ip = a.get('local', '')
                    fam = a.get('family', '')
                    if fam == 'inet':
                        info["local_ipv4"].append({"iface": ifname, "ip": ip})
                    elif fam == 'inet6' and not ip.startswith('fe80:'):
                        info["local_ipv6"].append({"iface": ifname, "ip": ip})
    except Exception as e:
        print("[Warn] ip addr query failed:", e)

    try:
        p = subprocess.run([
            'curl', '--interface', 'wlan0', '-s', '--connect-timeout', '3', '-m', '5',
            'https://speed.cloudflare.com/cdn-cgi/trace'
        ], capture_output=True, text=True)
        if p.returncode == 0:
            for line in p.stdout.splitlines():
                if line.startswith('ip='):
                    info["public_ipv4"] = line.split('=')[1].strip()
    except Exception:
        pass

    try:
        p = subprocess.run([
            'curl', '--interface', 'wlan0', '-6', '-s', '--connect-timeout', '3', '-m', '5',
            '--resolve', 'speed.cloudflare.com:443:[2606:4700::6810:84e5]',
            'https://speed.cloudflare.com/cdn-cgi/trace'
        ], capture_output=True, text=True)
        if p.returncode == 0:
            for line in p.stdout.splitlines():
                if line.startswith('ip='):
                    info["public_ipv6"] = line.split('=')[1].strip()
    except Exception:
        pass

    if not info["public_ipv6"]:
        for item in info["local_ipv6"]:
            if item["iface"] == "wlan0":
                info["public_ipv6"] = item["ip"]
                break

    state.sys_info_cache = info
    state.sys_info_time = now
    return info

def fetch_url_content(url):
    """Fetch URL content with fallback to local socks5 proxy."""
    try:
        p = subprocess.run(['curl', '-s', '--connect-timeout', '5', '-m', '8', url],
                           capture_output=True, text=True)
        if p.returncode == 0 and len(p.stdout) > 20:
            return p.stdout
    except Exception:
        pass

    try:
        p = subprocess.run(['curl', '-s', '-x', 'socks5h://127.0.0.1:7891',
                            '--connect-timeout', '5', '-m', '10', url],
                           capture_output=True, text=True)
        if p.returncode == 0:
            return p.stdout
    except Exception:
        pass

    return ""

def parse_ips_from_text(text, source_name=""):
    """Extract candidate IPv4 and IPv6 addresses from various formats."""
    results = []
    seen = set()

    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue

        tag = source_name
        ip_part = line

        if '#' in line:
            parts = line.split('#', 1)
            ip_part = parts[0].strip()
            tag = parts[1].strip() or source_name

        if ip_part.startswith('[') and ']' in ip_part:
            ip_str = ip_part[1:ip_part.index(']')]
        elif ':' in ip_part and ip_part.count(':') == 1:
            ip_str = ip_part.split(':')[0].strip()
        else:
            ip_str = ip_part.strip()

        try:
            addr = ipaddress.ip_address(ip_str)
            if addr.is_private or addr.is_loopback or addr.is_link_local:
                continue
            if ip_str not in seen:
                seen.add(ip_str)
                results.append({
                    "ip": ip_str,
                    "tag": tag,
                    "type": "ipv6" if addr.version == 6 else "ipv4"
                })
        except ValueError:
            continue

    if not results:
        found = re.findall(r'[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}', text)
        for ip_str in found:
            try:
                addr = ipaddress.ip_address(ip_str)
                if addr.is_private or addr.is_loopback or addr.is_link_local:
                    continue
                if ip_str not in seen:
                    seen.add(ip_str)
                    results.append({
                        "ip": ip_str,
                        "tag": source_name,
                        "type": "ipv4"
                    })
            except ValueError:
                continue

    return results

def fetch_all_candidate_nodes():
    """Fetch candidate nodes from enabled sources."""
    state.is_fetching = True
    state.progress = {
        "phase": "fetching",
        "total": 0,
        "current": 0,
        "current_ip": "",
        "message": "正在获取公开优选节点...",
        "percent": 10
    }

    all_nodes = []
    seen_ips = set()

    for item in BUILTIN_IPV6_SAMPLES:
        if item["ip"] not in seen_ips:
            seen_ips.add(item["ip"])
            all_nodes.append(item)

    sources = state.config.get("sources", [])
    for src in sources:
        if not src.get("enabled"):
            continue

        src_id = src.get("id")
        src_url = src.get("url", "").strip()
        src_name = src.get("name", src_id)

        if src_id == "cf_ipv6":
            continue

        if not src_url:
            continue

        state.progress["message"] = f"正在从 {src_name} 获取..."
        content = fetch_url_content(src_url)
        if not content:
            continue

        nodes = parse_ips_from_text(content, source_name=src_name)
        for n in nodes:
            if n["ip"] not in seen_ips:
                seen_ips.add(n["ip"])
                all_nodes.append(n)

    with state.lock:
        state.candidates = all_nodes
        state.save_candidates()
        state.is_fetching = False
        state.progress = {
            "phase": "idle",
            "total": len(all_nodes),
            "current": len(all_nodes),
            "current_ip": "",
            "message": f"节点获取完成，共 {len(all_nodes)} 个可用节点",
            "percent": 100
        }

    return all_nodes

def ping_tcp_node(ip, port=443, ping_count=3, timeout=2.0, iface="wlan0"):
    """Perform direct TCP ping from local network interface."""
    is_ipv6 = ':' in ip
    fam = socket.AF_INET6 if is_ipv6 else socket.AF_INET
    latencies = []

    for _ in range(ping_count):
        if state.stop_requested:
            break
        s = socket.socket(fam, socket.SOCK_STREAM)
        s.settimeout(timeout)

        if iface:
            try:
                s.setsockopt(socket.SOL_SOCKET, 25, iface.encode())
            except Exception:
                pass

        t0 = time.perf_counter()
        try:
            s.connect((ip, port))
            t1 = time.perf_counter()
            latencies.append((t1 - t0) * 1000.0)
        except Exception:
            pass
        finally:
            try:
                s.close()
            except Exception:
                pass

    if not latencies:
        return {
            "loss": 100.0,
            "min_latency": None,
            "avg_latency": None,
            "max_latency": None,
            "jitter": None
        }

    loss = ((ping_count - len(latencies)) / ping_count) * 100.0
    min_lat = min(latencies)
    max_lat = max(latencies)
    avg_lat = sum(latencies) / len(latencies)
    jitter = max_lat - min_lat

    return {
        "loss": round(loss, 1),
        "min_latency": round(min_lat, 1),
        "avg_latency": round(avg_lat, 1),
        "max_latency": round(max_lat, 1),
        "jitter": round(jitter, 1)
    }

def detect_colo_and_tls(ip, port=443, servername="speed.cloudflare.com", timeout=3.0, iface="wlan0"):
    """Perform TLS Handshake with SNI and retrieve Cloudflare Datacenter (Colo) code."""
    is_ipv6 = ':' in ip
    fam = socket.AF_INET6 if is_ipv6 else socket.AF_INET
    s = socket.socket(fam, socket.SOCK_STREAM)
    s.settimeout(timeout)

    if iface:
        try:
            s.setsockopt(socket.SOL_SOCKET, 25, iface.encode())
        except Exception:
            pass

    colo = "-"
    tls_time = None

    try:
        s.connect((ip, port))
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

        t1 = time.perf_counter()
        ss = ctx.wrap_socket(s, server_hostname=servername)
        tls_time = round((time.perf_counter() - t1) * 1000.0, 1)

        req = f"GET /cdn-cgi/trace HTTP/1.1\r\nHost: {servername}\r\nUser-Agent: Mozilla/5.0\r\nConnection: close\r\n\r\n"
        ss.sendall(req.encode())
        res = ss.recv(2048).decode(errors='ignore')
        ss.close()

        for line in res.splitlines():
            if line.startswith("colo="):
                colo = line.split("=")[1].strip()
                break
    except Exception:
        try:
            s.close()
        except Exception:
            pass

    colo_info = COLO_MAP.get(colo, {"city": colo, "flag": "🌐", "country": ""})
    return {
        "colo": colo,
        "colo_city": colo_info["city"],
        "colo_flag": colo_info["flag"],
        "colo_country": colo_info["country"],
        "tls_time": tls_time
    }

def test_download_speed(ip, port=443, servername="speed.cloudflare.com",
                        bytes_to_download=5000000, duration_limit=4.0, iface="wlan0"):
    """Measure actual download bandwidth through Cloudflare edge."""
    is_ipv6 = ':' in ip
    fam = socket.AF_INET6 if is_ipv6 else socket.AF_INET
    s = socket.socket(fam, socket.SOCK_STREAM)
    s.settimeout(4.0)

    if iface:
        try:
            s.setsockopt(socket.SOL_SOCKET, 25, iface.encode())
        except Exception:
            pass

    try:
        s.connect((ip, port))
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        ss = ctx.wrap_socket(s, server_hostname=servername)

        req = f"GET /__down?bytes={bytes_to_download} HTTP/1.1\r\nHost: {servername}\r\nUser-Agent: CF-Tester/1.0\r\nConnection: close\r\n\r\n"
        ss.sendall(req.encode())

        header_data = b""
        while b"\r\n\r\n" not in header_data:
            chunk = ss.recv(512)
            if not chunk:
                break
            header_data += chunk

        total_bytes = 0
        t_start = time.perf_counter()
        while True:
            chunk = ss.recv(65536)
            if not chunk:
                break
            total_bytes += len(chunk)
            now = time.perf_counter()
            if (now - t_start) >= duration_limit:
                break
        t_end = time.perf_counter()
        ss.close()

        elapsed = t_end - t_start
        if elapsed <= 0 or total_bytes == 0:
            return {"speed_mBps": 0.0, "speed_mbps": 0.0, "bytes_downloaded": total_bytes}

        speed_mBps = round(total_bytes / (elapsed * 1024 * 1024), 2)
        speed_mbps = round((total_bytes * 8) / (elapsed * 1000 * 1000), 2)
        return {
            "speed_mBps": speed_mBps,
            "speed_mbps": speed_mbps,
            "bytes_downloaded": total_bytes,
            "download_time": round(elapsed, 2)
        }
    except Exception as e:
        try:
            s.close()
        except Exception:
            pass
        return {"speed_mBps": 0.0, "speed_mbps": 0.0, "bytes_downloaded": 0, "error": str(e)}

def run_test_pipeline():
    """Main testing pipeline executing TCP Ping, TLS Colo check, and Download Speedtest."""
    state.is_testing = True
    state.stop_requested = False
    state.live_results = []

    candidates = list(state.candidates)
    if not candidates:
        candidates = fetch_all_candidate_nodes()

    if not candidates:
        state.is_testing = False
        state.progress = {
            "phase": "idle",
            "total": 0,
            "current": 0,
            "current_ip": "",
            "message": "候选节点列表为空，请先获取或添加节点",
            "percent": 0
        }
        return

    total = len(candidates)
    cfg = state.config
    test_port = cfg.get("test_port", 443)
    ping_count = cfg.get("ping_count", 3)
    concurrency = min(cfg.get("concurrency", 20), 50)
    iface = cfg.get("interface", "wlan0")
    sni = cfg.get("sni", "speed.cloudflare.com")
    speedtest_enabled = cfg.get("speedtest_enabled", True)
    speedtest_top_n = cfg.get("speedtest_top_n", 10)
    speedtest_bytes = cfg.get("speedtest_bytes", 5000000)
    speedtest_timeout = cfg.get("speedtest_timeout", 5)

    state.progress = {
        "phase": "pinging",
        "total": total,
        "current": 0,
        "current_ip": "",
        "message": f"正在进行延迟与丢包测试 (并发: {concurrency})...",
        "percent": 0
    }

    results_map = {}
    completed_count = 0

    def test_single_ping(node):
        nonlocal completed_count
        if state.stop_requested:
            return None

        ip = node["ip"]
        state.progress["current_ip"] = ip
        ping_res = ping_tcp_node(ip, port=test_port, ping_count=ping_count, timeout=2.0, iface=iface)
        
        colo_res = {
            "colo": "-",
            "colo_city": "-",
            "colo_flag": "",
            "colo_country": "",
            "tls_time": None
        }

        if ping_res["loss"] < 100.0 and not state.stop_requested:
            colo_res = detect_colo_and_tls(ip, port=test_port, servername=sni, timeout=2.5, iface=iface)

        completed_count += 1
        pct = int((completed_count / total) * (70 if speedtest_enabled else 95))
        state.progress["current"] = completed_count
        state.progress["percent"] = pct
        state.progress["message"] = f"已测试 {completed_count}/{total} 个节点..."

        item = {
            "ip": ip,
            "type": node.get("type", "ipv6" if ':' in ip else "ipv4"),
            "tag": node.get("tag", ""),
            "port": test_port,
            "loss": ping_res["loss"],
            "min_latency": ping_res["min_latency"],
            "avg_latency": ping_res["avg_latency"],
            "max_latency": ping_res["max_latency"],
            "jitter": ping_res["jitter"],
            "colo": colo_res["colo"],
            "colo_city": colo_res["colo_city"],
            "colo_flag": colo_res["colo_flag"],
            "colo_country": colo_res["colo_country"],
            "tls_time": colo_res["tls_time"],
            "speed_mBps": 0.0,
            "speed_mbps": 0.0,
            "tested_at": int(time.time())
        }

        with state.lock:
            state.live_results.append(item)
        return item

    with ThreadPoolExecutor(max_workers=concurrency) as executor:
        futures = [executor.submit(test_single_ping, node) for node in candidates]
        for f in as_completed(futures):
            if state.stop_requested:
                break
            res = f.result()
            if res:
                results_map[res["ip"]] = res

    alive_nodes = [r for r in results_map.values() if r["loss"] < 100.0 and r["avg_latency"] is not None]
    alive_nodes.sort(key=lambda x: (x["loss"], x["avg_latency"]))

    if speedtest_enabled and alive_nodes and not state.stop_requested:
        nodes_to_speedtest = alive_nodes[:speedtest_top_n]
        st_total = len(nodes_to_speedtest)
        state.progress["phase"] = "speedtesting"
        state.progress["total"] = st_total
        state.progress["current"] = 0

        for idx, node in enumerate(nodes_to_speedtest):
            if state.stop_requested:
                break
            ip = node["ip"]
            state.progress["current"] = idx + 1
            state.progress["current_ip"] = ip
            state.progress["message"] = f"正在测速前 {idx + 1}/{st_total} 优选节点 ({ip})..."
            pct = 70 + int(((idx + 1) / st_total) * 28)
            state.progress["percent"] = min(pct, 98)

            sp_res = test_download_speed(
                ip, port=test_port, servername="speed.cloudflare.com",
                bytes_to_download=speedtest_bytes,
                duration_limit=speedtest_timeout,
                iface=iface
            )
            node["speed_mBps"] = sp_res.get("speed_mBps", 0.0)
            node["speed_mbps"] = sp_res.get("speed_mbps", 0.0)

            with state.lock:
                for r in state.live_results:
                    if r["ip"] == ip:
                        r["speed_mBps"] = node["speed_mBps"]
                        r["speed_mbps"] = node["speed_mbps"]
                        break

    def sort_key(item):
        if item["loss"] >= 100.0 or item["avg_latency"] is None:
            return (3, 9999, 0)
        if item["speed_mBps"] > 0:
            return (0, -item["speed_mBps"], item["avg_latency"])
        return (1, item["loss"], item["avg_latency"])

    final_results = sorted(list(results_map.values()), key=sort_key)

    with state.lock:
        state.results = final_results
        state.live_results = final_results
        state.save_results()
        state.is_testing = False
        msg = "测试完成！" if not state.stop_requested else "测试已终止"
        state.progress = {
            "phase": "done" if not state.stop_requested else "stopped",
            "total": total,
            "current": total,
            "current_ip": "",
            "message": f"{msg} 共有 {len(alive_nodes)} 个节点可用",
            "percent": 100
        }

class DualStackHTTPServer(HTTPServer):
    """Dual-stack (IPv4 + IPv6) HTTP Server."""
    address_family = socket.AF_INET6

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()

class AppRequestHandler(BaseHTTPRequestHandler):
    def end_cors_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, HEAD, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_cors_headers()
        self.end_headers()

    def do_HEAD(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/" or path == "/index.html":
            index_path = os.path.join(WEB_DIR, "index.html")
            if os.path.exists(index_path):
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(os.path.getsize(index_path)))
                self.end_headers()
                return
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain')
        self.end_headers()

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/" or path == "/index.html":
            index_path = os.path.join(WEB_DIR, "index.html")
            if os.path.exists(index_path):
                with open(index_path, "rb") as f:
                    content = f.read()
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Content-Length', str(len(content)))
                self.end_headers()
                self.wfile.write(content)
                return
            else:
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b"index.html not found")
                return

        # Optimal Nodes API Endpoint (/api/best, /best, /ip)
        if path in ["/api/best", "/best", "/ip"]:
            qs = parse_qs(parsed.query)
            fmt = qs.get("format", qs.get("fmt", ["text"]))[0].lower()
            ip_type = qs.get("type", ["all"])[0].lower()
            colo_filter = qs.get("colo", [""])[0].upper().strip()
            
            default_top = 1 if fmt in ["text", "plain", "ip"] else 5
            top_str = qs.get("top", qs.get("limit", [str(default_top)]))[0]
            try:
                top_n = int(top_str)
            except ValueError:
                top_n = default_top

            valid = [r for r in state.results if r.get("loss", 100) < 100 and r.get("avg_latency") is not None]
            if ip_type == "ipv4":
                valid = [r for r in valid if r.get("type") == "ipv4"]
            elif ip_type == "ipv6":
                valid = [r for r in valid if r.get("type") == "ipv6"]

            if colo_filter:
                valid = [r for r in valid if r.get("colo", "").upper() == colo_filter]

            targets = valid[:top_n] if top_n > 0 else valid

            last_tested = state.results[0].get("tested_at", 0) if state.results else 0
            last_updated_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(last_tested)) if last_tested else "未测试"
            next_refresh = last_tested + (state.config.get("auto_test_hours", 24) * 3600)
            next_refresh_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(next_refresh)) if last_tested else "待定时"

            if fmt in ["text", "plain", "ip"]:
                if top_n == 1 and targets:
                    body = (targets[0]["ip"] + "\n").encode("utf-8")
                else:
                    body = ("\n".join([r["ip"] for r in targets]) + "\n").encode("utf-8")
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.end_cors_headers()
                self.end_headers()
                self.wfile.write(body)
                return

            elif fmt in ["clash", "mihomo", "yaml"]:
                tmpl = state.config.get("vless_template", {})
                yaml_lines = []
                for i, r in enumerate(targets):
                    node_name = f"CF优选-{r.get('colo_city', '节点')}-{i+1:02d}"
                    yaml_lines.append(f"- name: {node_name}")
                    yaml_lines.append(f"  type: vless")
                    yaml_lines.append(f"  server: {r['ip']}")
                    yaml_lines.append(f"  port: {tmpl.get('port', 2053)}")
                    yaml_lines.append(f"  uuid: {tmpl.get('uuid', '')}")
                    yaml_lines.append(f"  network: ws")
                    yaml_lines.append(f"  tls: true")
                    yaml_lines.append(f"  udp: false")
                    yaml_lines.append(f"  servername: {tmpl.get('servername', 'proxy.ccccharlies.online')}")
                    yaml_lines.append(f"  ws-opts:")
                    yaml_lines.append(f"    path: {tmpl.get('path', '/3k49q28cq5wx')}")
                    yaml_lines.append(f"    headers:")
                    yaml_lines.append(f"      Host: {tmpl.get('servername', 'proxy.ccccharlies.online')}")
                body = ("\n".join(yaml_lines) + "\n").encode("utf-8")
                self.send_response(200)
                self.send_header('Content-Type', 'text/yaml; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.end_cors_headers()
                self.end_headers()
                self.wfile.write(body)
                return

            elif fmt == "csv":
                lines = ["IP,Type,Colo,City,Loss(%),Latency(ms),Speed(MB/s),Speed(Mbps),Tag"]
                for r in targets:
                    lines.append(f"{r['ip']},{r['type']},{r['colo']},{r['colo_city']},{r['loss']},{r['avg_latency']},{r['speed_mBps']},{r['speed_mbps']},{r['tag']}")
                body = ("\n".join(lines) + "\n").encode("utf-8")
                self.send_response(200)
                self.send_header('Content-Type', 'text/csv; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.end_cors_headers()
                self.end_headers()
                self.wfile.write(body)
                return

            else:
                resp = {
                    "success": True,
                    "updated_at": last_updated_str,
                    "next_refresh_at": next_refresh_str,
                    "auto_refresh_hours": state.config.get("auto_test_hours", 24),
                    "count": len(targets),
                    "best": targets[0] if targets else None,
                    "nodes": targets
                }
                self.send_json(resp)
                return

        if path == "/api/refresh":
            if state.is_testing or state.is_fetching:
                self.send_json({"error": "测试正在进行中"}, status=400)
                return
            def do_refresh():
                fetch_all_candidate_nodes()
                run_test_pipeline()
            t = threading.Thread(target=do_refresh, daemon=True)
            t.start()
            self.send_json({"success": True, "message": "已触发全量节点刷新与本地重新测速"})
            return

        if path == "/api/status":
            net_info = get_network_info()
            last_tested = state.results[0].get("tested_at", 0) if state.results else 0
            last_updated_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(last_tested)) if last_tested else "未测试"
            next_refresh = last_tested + (state.config.get("auto_test_hours", 24) * 3600)
            next_refresh_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(next_refresh)) if last_tested else "待定时"

            resp = {
                "testing": state.is_testing,
                "fetching": state.is_fetching,
                "progress": state.progress,
                "candidates_count": len(state.candidates),
                "results_count": len(state.results),
                "last_tested_at": last_tested,
                "last_updated_str": last_updated_str,
                "next_refresh_str": next_refresh_str,
                "auto_refresh_hours": state.config.get("auto_test_hours", 24),
                "network": net_info,
                "server_port": state.config.get("port", 8989),
                "config": state.config
            }
            self.send_json(resp)
            return

        if path == "/api/candidates":
            self.send_json({"candidates": state.candidates})
            return

        if path == "/api/results":
            data = state.live_results if state.is_testing else state.results
            self.send_json({
                "testing": state.is_testing,
                "progress": state.progress,
                "results": data
            })
            return

        if path == "/api/progress":
            self.send_json({
                "testing": state.is_testing,
                "progress": state.progress,
                "live_count": len(state.live_results)
            })
            return

        if path == "/api/config":
            self.send_json(state.config)
            return

        asset_path = os.path.join(WEB_DIR, path.lstrip("/"))
        if os.path.exists(asset_path) and os.path.isfile(asset_path):
            ctype = 'text/plain'
            if path.endswith('.css'): ctype = 'text/css'
            elif path.endswith('.js'): ctype = 'application/javascript'
            elif path.endswith('.svg'): ctype = 'image/svg+xml'
            elif path.endswith('.png'): ctype = 'image/png'

            with open(asset_path, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(content)))
            self.end_headers()
            self.wfile.write(content)
            return

        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        content_len = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_len).decode('utf-8', errors='ignore') if content_len > 0 else "{}"
        try:
            payload = json.loads(body) if body else {}
        except Exception:
            payload = {}

        if path == "/api/refresh":
            if state.is_testing or state.is_fetching:
                self.send_json({"error": "测试正在进行中"}, status=400)
                return
            def do_refresh():
                fetch_all_candidate_nodes()
                run_test_pipeline()
            t = threading.Thread(target=do_refresh, daemon=True)
            t.start()
            self.send_json({"success": True, "message": "已触发全量节点刷新与本地重新测速"})
            return

        if path == "/api/fetch":
            if state.is_fetching or state.is_testing:
                self.send_json({"error": "Task currently running"}, status=400)
                return
            t = threading.Thread(target=fetch_all_candidate_nodes, daemon=True)
            t.start()
            self.send_json({"success": True, "message": "节点获取已启动"})
            return

        if path == "/api/test/start":
            if state.is_testing:
                self.send_json({"error": "Test is already running"}, status=400)
                return

            with state.lock:
                for key in ["test_port", "concurrency", "ping_count", "sni", "speedtest_enabled", "speedtest_top_n"]:
                    if key in payload:
                        state.config[key] = payload[key]
                state.save_config()

            t = threading.Thread(target=run_test_pipeline, daemon=True)
            t.start()
            self.send_json({"success": True, "message": "测试已开始"})
            return

        if path == "/api/test/stop":
            state.stop_requested = True
            self.send_json({"success": True, "message": "已请求停止测试"})
            return

        if path == "/api/test/single_speed":
            ip = payload.get("ip")
            port = payload.get("port", state.config.get("test_port", 443))
            if not ip:
                self.send_json({"error": "Missing IP"}, status=400)
                return

            res = test_download_speed(
                ip, port=port,
                bytes_to_download=state.config.get("speedtest_bytes", 5000000),
                duration_limit=state.config.get("speedtest_timeout", 5),
                iface=state.config.get("interface", "wlan0")
            )
            with state.lock:
                for r in state.results:
                    if r["ip"] == ip:
                        r["speed_mBps"] = res.get("speed_mBps", 0.0)
                        r["speed_mbps"] = res.get("speed_mbps", 0.0)
                        break
                state.save_results()

            self.send_json({"success": True, "result": res})
            return

        if path == "/api/candidates/add":
            text = payload.get("text", "")
            tag = payload.get("tag", "自定义添加")
            parsed = parse_ips_from_text(text, source_name=tag)
            seen = {c["ip"] for c in state.candidates}
            added = 0
            for item in parsed:
                if item["ip"] not in seen:
                    state.candidates.append(item)
                    seen.add(item["ip"])
                    added += 1
            state.save_candidates()
            self.send_json({"success": True, "added": added, "total": len(state.candidates)})
            return

        if path == "/api/candidates/clear":
            with state.lock:
                state.candidates = []
                state.save_candidates()
            self.send_json({"success": True, "message": "已清空候选列表"})
            return

        if path == "/api/config/save":
            with state.lock:
                state.config.update(payload)
                state.save_config()
            self.send_json({"success": True, "config": state.config})
            return

        if path == "/api/export":
            fmt = payload.get("format", "text")
            top_n = payload.get("top_n", 10)
            valid_results = [r for r in state.results if r["loss"] < 100.0]
            targets = valid_results[:top_n] if top_n > 0 else valid_results

            if fmt == "ips":
                out = "\n".join([r["ip"] for r in targets])
            elif fmt == "clash":
                tmpl = state.config.get("vless_template", {})
                yaml_lines = []
                for i, r in enumerate(targets):
                    node_name = f"CF优选-{r.get('colo_city', '节点')}-{i+1:02d}"
                    yaml_lines.append(f"- name: {node_name}")
                    yaml_lines.append(f"  type: vless")
                    yaml_lines.append(f"  server: {r['ip']}")
                    yaml_lines.append(f"  port: {tmpl.get('port', 2053)}")
                    yaml_lines.append(f"  uuid: {tmpl.get('uuid', '')}")
                    yaml_lines.append(f"  network: ws")
                    yaml_lines.append(f"  tls: true")
                    yaml_lines.append(f"  udp: false")
                    yaml_lines.append(f"  servername: {tmpl.get('servername', 'proxy.ccccharlies.online')}")
                    yaml_lines.append(f"  ws-opts:")
                    yaml_lines.append(f"    path: {tmpl.get('path', '/3k49q28cq5wx')}")
                    yaml_lines.append(f"    headers:")
                    yaml_lines.append(f"      Host: {tmpl.get('servername', 'proxy.ccccharlies.online')}")
                out = "\n".join(yaml_lines)
            elif fmt == "csv":
                lines = ["IP,Type,Colo,City,Loss(%),Latency(ms),Speed(MB/s),Speed(Mbps),Tag"]
                for r in targets:
                    lines.append(f"{r['ip']},{r['type']},{r['colo']},{r['colo_city']},{r['loss']},{r['avg_latency']},{r['speed_mBps']},{r['speed_mbps']},{r['tag']}")
                out = "\n".join(lines)
            else:
                out = json.dumps(targets, indent=2, ensure_ascii=False)

            self.send_json({"success": True, "data": out})
            return

        self.send_response(404)
        self.end_headers()

    def log_message(self, format, *args):
        return

def auto_test_worker():
    """Daily background worker: automatically re-fetches nodes and tests every 24 hours."""
    print("[AutoTest] Daily background auto-refresh worker started.")
    while True:
        time.sleep(60)
        hours = state.config.get("auto_test_hours", 24)
        if hours > 0 and not state.is_testing and not state.is_fetching:
            last_tested = 0
            if state.results:
                last_tested = state.results[0].get("tested_at", 0)
            now = time.time()
            if (now - last_tested) >= (hours * 3600):
                print(f"[AutoTest] Triggering daily scheduled refresh & re-test (interval: {hours}h)...")
                try:
                    fetch_all_candidate_nodes()
                    run_test_pipeline()
                    print("[AutoTest] Daily refresh completed successfully.")
                except Exception as e:
                    print(f"[AutoTest] Error during scheduled test: {e}")

def daemonize():
    if os.path.exists(PID_FILE):
        try:
            with open(PID_FILE) as f:
                pid = int(f.read().strip())
            os.kill(pid, 0)
            print(f"[!] 服务已在运行中 (PID: {pid})")
            sys.exit(0)
        except (OSError, ValueError):
            if os.path.exists(PID_FILE):
                os.remove(PID_FILE)

    if os.fork() > 0:
        sys.exit(0)
    os.setsid()
    if os.fork() > 0:
        sys.exit(0)

    with open(PID_FILE, "w") as f:
        f.write(str(os.getpid()))

    sys.stdout.flush()
    sys.stderr.flush()
    with open(os.devnull, "r") as si:
        os.dup2(si.fileno(), sys.stdin.fileno())
    with open(LOG_FILE, "a+", buffering=1) as so:
        os.dup2(so.fileno(), sys.stdout.fileno())
        os.dup2(so.fileno(), sys.stderr.fileno())

def stop_server():
    if os.path.exists(PID_FILE):
        try:
            with open(PID_FILE) as f:
                pid = int(f.read().strip())
            os.kill(pid, 15)
            time.sleep(0.5)
            try:
                os.kill(pid, 9)
            except OSError:
                pass
            print(f"[+] 服务已停止 (PID: {pid})")
        except Exception as e:
            print(f"停止失败或未运行: {e}")
        finally:
            if os.path.exists(PID_FILE):
                os.remove(PID_FILE)
    else:
        print("[!] PID 文件不存在，服务可能未在后台运行")

def print_status():
    if os.path.exists(PID_FILE):
        try:
            with open(PID_FILE) as f:
                pid = int(f.read().strip())
            os.kill(pid, 0)
            port = state.config.get("port", 8989)
            print(f"======================================================")
            print(f" [●] Cloudflare 优选测速 Web 服务运行中 (PID: {pid})")
            print(f"======================================================")
            print(f" 🌐 本地访问:     http://127.0.0.1:{port}")
            net_info = get_network_info()
            for v4 in net_info.get("local_ipv4", []):
                print(f" 🏠 局域网 IPv4:   http://{v4['ip']}:{port}")
            for v6 in net_info.get("local_ipv6", []):
                print(f" 🌍 公网 IPv6:     http://[{v6['ip']}]:{port}")
            print(f"======================================================")
            print(f" 📡 极速 API 接口: http://127.0.0.1:{port}/best")
            print(f" 📡 JSON 节点 API: http://127.0.0.1:{port}/api/best?format=json")
            print(f"======================================================")
            return True
        except OSError:
            pass
    print("[-] 服务未运行")
    return False

def main():
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "stop":
        stop_server()
        sys.exit(0)
    elif action == "status":
        print_status()
        sys.exit(0)
    elif action == "restart":
        stop_server()
        time.sleep(1)
        daemonize()
    elif action == "start" or action == "--daemon" or action == "-d":
        daemonize()

    port = state.config.get("port", 8989)
    t_auto = threading.Thread(target=auto_test_worker, daemon=True)
    t_auto.start()

    server = DualStackHTTPServer(('::', port), AppRequestHandler)
    print(f"======================================================")
    print(f" Cloudflare Preferred CDN Speedtest Web Server")
    print(f" Listening on Dual-Stack [::]:{port}")
    print(f" Local IPv4: http://127.0.0.1:{port}")
    
    net_info = get_network_info()
    for v4 in net_info.get("local_ipv4", []):
        print(f" LAN IPv4:   http://{v4['ip']}:{port}")
    for v6 in net_info.get("local_ipv6", []):
        print(f" Public IPv6: http://[{v6['ip']}]:{port}")
    print(f"======================================================")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.server_close()
        if os.path.exists(PID_FILE):
            os.remove(PID_FILE)

if __name__ == "__main__":
    main()
