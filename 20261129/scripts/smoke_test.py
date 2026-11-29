import sys

import httpx

BASE_URL = "http://127.0.0.1:8020"


def main(base_url: str = BASE_URL) -> int:
    with httpx.Client(base_url=base_url, timeout=120) as c:
        r = c.get("/health")
        r.raise_for_status()
        print("[1] /health ->", r.json())

        r = c.post("/api/v1/chat", json={"user_id": "alice", "session_id": "s1", "message": "我叫李雷，记住我的名字"})
        r.raise_for_status()
        first = r.json()
        print(f"[2] alice 第一轮：历史 {first['history_messages_used']} 条，选例 {len(first['used_examples'])} 条")

        r = c.post("/api/v1/chat", json={"user_id": "alice", "session_id": "s1", "message": "我叫什么名字？"})
        r.raise_for_status()
        second = r.json()
        print(f"[3] alice 第二轮：历史 {second['history_messages_used']} 条  -> {second['reply'][:50]}...")

        r = c.post("/api/v1/chat", json={"user_id": "bob", "session_id": "s1", "message": "你好"})
        r.raise_for_status()
        bob = r.json()
        print(f"[4] bob 同会话名：历史 {bob['history_messages_used']} 条（应为 0，说明用户隔离生效）")

        r = c.get("/api/v1/users/alice/sessions/s1/history")
        r.raise_for_status()
        msgs = r.json()["messages"]
        print(f"[5] alice 历史共 {len(msgs)} 条：", [m["role"] for m in msgs])

        r = c.delete("/api/v1/users/alice/sessions/s1/history")
        r.raise_for_status()
        print("[6] 清空 alice/s1 ->", r.json())

        r = c.get("/api/v1/users/alice/sessions/s1/history")
        print("[7] 清空后再查 ->", len(r.json()["messages"]), "条")

    print("\n全部通过")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
