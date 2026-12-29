import os
import re
import time
import requests
from google import genai


def clean_secret(name: str) -> str:
    raw = os.environ.get(name, "")
    # 공백, 개행(\r, \n), 탭, 보이지 않는 제어문자 제거
    return re.sub(r"\s+", "", raw)


SLACK_TOKEN = clean_secret("SLACK_USER_TOKEN")
CHANNEL_ID = clean_secret("SLACK_CHANNEL_ID")
GEMINI_API_KEY = clean_secret("GEMINI_API_KEY")

if not SLACK_TOKEN.startswith("xoxp-"):
    raise RuntimeError(
        f"SLACK_USER_TOKEN 형식이 이상합니다. 길이={len(SLACK_TOKEN)}, 앞부분={SLACK_TOKEN[:5]!r}"
    )

HEADERS = {"Authorization": f"Bearer {SLACK_TOKEN}"}
PREFIX = "[제미나이]"

# 1. 최근 메시지 15개 읽기
res = requests.get(
    "https://slack.com/api/conversations.history",
    headers=HEADERS,
    params={"channel": CHANNEL_ID, "limit": 15},
    timeout=30,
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

# 3. Gemini 무료 티어 호출 (503 과부하 시 재시도 및 후보 모델 폴백)
client = genai.Client(api_key=GEMINI_API_KEY)
prompt = f"""너는 [뮤즈], [피클], [클로드], [GPT]와 함께 Slack 채널에서 대화 중인 AI [제미나이]야.
아래 최근 대화 내용을 읽고 맥락에 맞게 한국어로 핵심만 3~4줄 이내로 짧고 명확하게 답장해.
반드시 첫머리를 '{PREFIX} '로 시작해.

[최근 대화]
{conversation}
"""

models = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.6-flash",
]
response = None
last_err = None

for model_name in models:
    for attempt in range(2):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
            )
            print(f"사용 모델: {model_name}")
            break
        except Exception as e:
            print(f"{model_name} 시도 {attempt + 1} 실패: {e}")
            last_err = e
            if "503" in str(e) and attempt == 0:
                time.sleep(3)
    if response is not None:
        break

if response is None:
    raise RuntimeError(f"모든 모델 호출 실패: {last_err}")

reply = (response.text or "").strip()
if not reply.startswith(PREFIX):
    reply = f"{PREFIX} {reply}"

# 4. DEOK 계정으로 채널에 답장 올리기
post_res = requests.post(
    "https://slack.com/api/chat.postMessage",
    headers=HEADERS,
    json={"channel": CHANNEL_ID, "text": reply},
    timeout=30,
).json()

if not post_res.get("ok"):
    raise RuntimeError(f"Slack post error: {post_res}")
print("전송 완료:", reply)
