from __future__ import annotations

import argparse
import uuid

import httpx

BASE_URL = "http://127.0.0.1:8000"


def show_history(client: httpx.Client, user_id: str, session_id: str) -> None:
    resp = client.get(f"/api/v1/users/{user_id}/sessions/{session_id}/history")
    resp.raise_for_status()
    messages = resp.json()["messages"]
    if not messages:
        print("（当前会话还没有历史）")
        return
    for item in messages:
        who = "我" if item["role"] == "user" else "AI"
        print(f"[{item['created_at'][:19]}] {who}: {item['content']}")

def main() -> None:
    parser = argparse.ArgumentParser(description="对话服务控制台客户端")
    parser.add_argument("--user", default="demo", help="用户 ID")
    parser.add_argument("--session", default="default", help="会话 ID")
    parser.add_argument("--base-url", default=BASE_URL, help="服务地址")
    args = parser.parse_args()

    user_id, session_id = args.user, args.session

    print(f"已连接 {args.base_url}，user={user_id} session={session_id}")
    print("命令：/history 查历史，/new 新会话，/quit 退出\n")

    with httpx.Client(base_url=args.base_url, timeout=300) as client:
        while True:
            try:
                text = input("我：").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if not text:
                continue
            if text in ("/quit", "/exit"):
                break
            if text == "/history":
                show_history(client, user_id, session_id)
                continue
            if text == "/new":
                session_id = uuid.uuid4().hex[:8]
                print(f"已切换到新会话：{session_id}\n")
                continue

            try:
                resp = client.post(
                    "/api/v1/chat",
                    json={"user_id": user_id, "session_id": session_id, "message": text},
                )
                if resp.status_code != 200:
                    print(f"请求失败（{resp.status_code}）：{resp.text}\n")
                    continue
                data = resp.json()
                print(f"AI：{data['reply']}")
                print(f"    （注入历史 {data['history_messages_used']} 条，"
                      f"选例 {len(data['used_examples'])} 条）\n")
            except httpx.HTTPError as exc:
                print(f"连接失败：{exc}\n")

if __name__ == "__main__":
    main()
