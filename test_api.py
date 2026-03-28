import requests
import json

# 配置
API_KEY = "sk-a318601a247c4798abefa3b661678c83"
APP_ID = "72007d97c0bd49499e85a0581d2f7e80"  # 聊天应用
API_BASE_URL = "https://dashscope.aliyuncs.com/api/v1/apps"

# 构建请求
url = f"{API_BASE_URL}/{APP_ID}/completion"

headers = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json"
}

payload = {
    "input": {
        "prompt": "你好，请介绍一下你自己"
    },
    "parameters": {}
}

print("=" * 60)
print("测试阿里云百炼API调用")
print("=" * 60)
print(f"\nAPI URL: {url}")
print(f"\n请求内容:")
print(json.dumps(payload, ensure_ascii=False, indent=2))

try:
    response = requests.post(url, headers=headers, json=payload, timeout=30)

    print(f"\n响应状态码: {response.status_code}")
    print(f"\n响应头:")
    for key, value in response.headers.items():
        print(f"  {key}: {value}")

    print(f"\n响应内容:")
    print(json.dumps(response.json(), ensure_ascii=False, indent=2))

except Exception as e:
    print(f"\n错误: {str(e)}")
    if hasattr(e, 'response') and e.response is not None:
        print(f"响应内容: {e.response.text}")
