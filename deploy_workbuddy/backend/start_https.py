"""呀呀法语 HTTPS 入口（手机录音专用）：自签证书 + uvicorn TLS，默认端口 8443。

背景：手机用 http://局域网IP:8000 访问时浏览器不开放麦克风（非安全上下文）。
HTTPS 让 origin 变成安全上下文，getUserMedia / MediaRecorder 恢复可用。
证书 SAN 含当前局域网 IP，手机首次访问点「高级 → 继续前往」信任即可。
音频链路不变：手机 → 本机 8443 → 127.0.0.1:8011 Whisper，数据不出机器。

启动：在 backend 目录运行  python start_https.py
（双击仓库根目录 start_https.bat 更省事，它会自动 cd 到这里）
"""
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
CERT_DIR = ROOT / "certs"
CRT = CERT_DIR / "yaya.crt"
KEY = CERT_DIR / "yaya.key"
IP_FILE = CERT_DIR / "lan_ip.txt"
PORT = int(os.getenv("YAYA_HTTPS_PORT", "8443"))


def lan_ip():
    """取本机局域网 IP：UDP connect 只选路不发包；无网卡时回退 127.0.0.1。"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("223.5.5.5", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def openssl_bin():
    exe = shutil.which("openssl")
    if exe:
        return exe
    for p in (
        r"C:\Program Files\Git\usr\bin\openssl.exe",
        r"C:\Program Files (x86)\Git\usr\bin\openssl.exe",
        r"G:\WorkBuddy\resources\vendor\PortableGit\usr\bin\openssl.exe",
    ):
        if Path(p).is_file():
            return p
    return None


def ensure_cert(ip):
    """证书存在且 SAN 里的 IP 没变就复用，避免手机重复信任；IP 变了才重签。"""
    cached = IP_FILE.read_text(encoding="utf-8").strip() if IP_FILE.exists() else ""
    if CRT.is_file() and KEY.is_file() and cached == ip:
        return
    exe = openssl_bin()
    if not exe:
        raise SystemExit("[FAIL] 没找到 openssl，请安装 Git for Windows 或把它加进 PATH。")
    CERT_DIR.mkdir(exist_ok=True)
    cmd = [exe, "req", "-x509", "-newkey", "rsa:2048", "-nodes",
           "-keyout", str(KEY), "-out", str(CRT), "-days", "3650",
           "-subj", "/CN=YaYa French Local",
           "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1,IP:" + ip]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("[FAIL] 证书生成失败：" + (r.stderr or "").strip())
    IP_FILE.write_text(ip, encoding="utf-8")
    print("[OK] 自签证书已生成（SAN 含 %s，有效期 10 年）" % ip)


def main():
    ip = lan_ip()
    ensure_cert(ip)
    sys.path.insert(0, str(BACKEND))
    print("=" * 56)
    print("  手机打开:  https://%s:%d/" % (ip, PORT))
    print("  电脑打开:  https://localhost:%d/" % PORT)
    print("  手机首次访问提示证书不安全 → 点「高级 → 继续前往」即可。")
    print("  音频仍走本机 Whisper，不出这台电脑。")
    print("=" * 56)
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=PORT,
                ssl_certfile=str(CRT), ssl_keyfile=str(KEY), log_level="info")


if __name__ == "__main__":
    main()
