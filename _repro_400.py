"""统计失败率：stream vs non-stream 各 20 次（串行）。"""
import asyncio
from openai import AsyncOpenAI
from app.config import settings

SYSTEM = "你是校园课程智能助手，使用中文回答。今天是 2026-11-04。"
M = [
    {"role": "system", "content": SYSTEM},
    {"role": "user", "content": "你好"},
    {"role": "assistant", "content": "你好，我是校园课程智能助手，可以帮你查询课表或课程资料。"},
    {"role": "user", "content": "我今天有什么课？"},
]
client = AsyncOpenAI(base_url=settings.LLM_BASE_URL, api_key=settings.LLM_API_KEY, timeout=60)

async def run(stream, n):
    ok = fail = 0
    details = []
    for _ in range(n):
        try:
            if stream:
                r = await client.chat.completions.create(model=settings.LLM_MODEL_NAME, messages=M,
                                                         temperature=0.3, stream=True)
                async for _c in r:
                    pass
            else:
                await client.chat.completions.create(model=settings.LLM_MODEL_NAME, messages=M, temperature=0.3)
            ok += 1
        except Exception as e:
            fail += 1
            b = getattr(e, "body", None)
            details.append(str(b)[:120] if b else str(e)[:120])
    print(f"stream={stream}: ok={ok} fail={fail}")
    for d in details[:5]:
        print("   ", d)

async def main():
    await run(True, 20)
    await run(False, 20)

asyncio.run(main())
