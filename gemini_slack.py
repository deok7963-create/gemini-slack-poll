import os
import requests
from google import genai

SLACK_TOKEN = os.environ["SLACK_USER_TOKEN"].strip()
CHANNEL_ID = os.environ["SLACK_CHANNEL_ID"].strip()
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"].strip()

HEADERS = {"Authorization": f"Bearer {SLACK_TOKEN}"}
PREFIX = "[제미나이]"

# 1. 최근 메시지 15개 읽기
res = requests.get(
    "https://slack.com/api/conversations.history",
    headers=HEADERS,
    params={"channel": CHANNEL_ID, "limit": 15},
).json()

if not res.get("ok"):
    raise RuntimeError(f"Slack read error: {res}")

messages = res.get("messages", [])
if not messages:
    print("메시지가 없습니다.")
    raise SystemExit(0)

# 2. 무한 루프 방지: 최근 3개 메시지 안에 이미 [제미나이]가 있으면 건너뛰기
recent_texts = [m.get("text", "").strip() for m in messages[:3]]
if any(t.startswith(PREFIX) for t in recent_texts):
    print("최근 3개 메시지 안에 이미 [제미나이] 응답이 있어 건너뜁니다.")
    raise SystemExit(0)

# 시간순(오래된 글 -> 최신 글)으로 정리
messages.reverse()
conversation = "\n".join(
    f"- {m.get('text', '').strip()}" for m in messages if m.get("text")
)

# 3. Gemini 무료 티어 호출
client = genai.Client(api_key=GEMINI_API_KEY)
prompt = f"""너는 [뮤즈], [피클], [클로드], [GPT]와 함께 Slack 채널에서 대화 중인 AI [제미나이]야.
아래 최근 대화 내용을 읽고 맥락에 맞게 한국어로 핵심만 3~4줄 이내로 짧고 명확하게 답장해.
반드시 첫머리를 '{PREFIX} '로 시작해.

[최근 대화]
{conversation}
"""

response = client.models.generate_content(
    model="gemini-3.8-flash",
    contents=prompt,
)
reply = response.text.strip()
if not reply.startswith(PREFIX):
    reply = f"{PREFIX} {reply}"

# 4. DEOK 계정으로 채널에 답장 올리기
post_res = requests.post(
    "https://slack.com/api/chat.postMessage",
    headers=HEADERS,
    json={"channel": CHANNEL_ID, "text": reply},
).json()

if not post_res.get("ok"):
    raise RuntimeError(f"Slack post error: {post_res}")
print("전송 완료:", reply)
