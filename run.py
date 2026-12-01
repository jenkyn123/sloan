"""启动入口。

    python run.py            # 默认 http://127.0.0.1:8000
    python run.py --port 9000 --host 0.0.0.0   # 局域网内手机可访问
"""
from __future__ import annotations

import argparse
import socket
import sys


def local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def main() -> None:
    parser = argparse.ArgumentParser(description="课拍智记 本地服务")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true", help="改代码自动重启（开发用）")
    args = parser.parse_args()

    try:
        import uvicorn
    except ImportError:
        print("[x] 缺少依赖。请先执行：\n    pip install -r requirements.txt")
        sys.exit(1)

    print("=" * 56)
    print("  课拍智记 · 课堂拍照一体化笔记与日程管理")
    print("=" * 56)
    print(f"  本机访问： http://127.0.0.1:{args.port}")
    if args.host == "0.0.0.0":
        print(f"  手机访问： http://{local_ip()}:{args.port}   （需同一 Wi-Fi）")
    print("  数据位置： ./data/app.db 与 ./data/uploads/（全部留在本机）")
    print("  停止服务： Ctrl + C")
    print("=" * 56)

    uvicorn.run(
        "app.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level="info",
    )


if __name__ == "__main__":
    main()
