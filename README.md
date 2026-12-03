# 后端服务

三个服务（FastAPI:8000 / MCP:8001 / Chroma:8002）现已支持一键启停。

## 一键启停（推荐）

```bash
uv run python run_all.py start     # 启动全部（后台运行，日志写入 logs/）
uv run python run_all.py stop      # 停止全部
uv run python run_all.py status    # 查看运行状态
uv run python run_all.py restart   # 重启全部
uv run python run_all.py logs      # 实时跟踪全部日志（Ctrl+C 退出不影响服务）
```

Windows 下也可直接双击 `start.bat` / `stop.bat`。

## 手动单独启动

```bash
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
uv run python -m app.mcp_server
uv run --no-sync chroma run --host 127.0.0.1 --port 8002 --path ./data/chroma
```
