"""이 맥에서 쓸 테스트폰 지정(아이폰·안드로이드가 여러 대 연결돼 있을 때). 개인 폰을 건드리지 않게 한 번 정해 둔다.

  ~/Library/Application Support/phone-test/config.json  {"iphone": "<devicectl id>", "iphone_name": "...", "android": "<serial>"}
"""
import json, os

APP_NAME = "DadoendaUniversal" if os.environ.get("PHONE_UNIVERSAL_SETUP") == "1" else "phone-test"
PATH = os.path.expanduser(f"~/Library/Application Support/{APP_NAME}/config.json")


def load():
    try:
        return json.load(open(PATH, encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def save(**kw):
    c = load()
    c.update({k: v for k, v in kw.items() if v is not None})
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    json.dump(c, open(PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return c
