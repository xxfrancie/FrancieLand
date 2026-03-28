"""
AI 多模式个人助手 - 主应用
基于 Minimax 2.5 CN + 本地 RAG
"""
from flask import Flask, render_template, request, jsonify, Response, stream_with_context
import requests
import json
import os
from datetime import datetime
import time
from werkzeug.utils import secure_filename
import fitz  # PyMuPDF
from docx import Document
import config
import knowledge
from notes_sync import sync_notes_to_knowledge, read_mac_notes
from apscheduler.schedulers.background import BackgroundScheduler
from ddgs import DDGS

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = config.MAX_FILE_SIZE
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(__file__), 'data', 'uploads')
app.config['HISTORY_FOLDER'] = os.path.join(os.path.dirname(__file__), 'data', 'history')

# ==================== 工具函数 ====================

def allowed_file(filename):
    """检查文件扩展名是否允许"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in config.ALLOWED_EXTENSIONS


def extract_text_from_pdf(file_path):
    """从PDF文件提取文本（使用 PyMuPDF）"""
    try:
        doc = fitz.open(file_path)
        text = ""
        for page in doc:
            text += page.get_text() + "\n"
        doc.close()
        return text
    except Exception as e:
        return f"PDF解析错误: {str(e)}"


def extract_text_from_docx(file_path):
    """从Word文档提取文本"""
    try:
        doc = Document(file_path)
        text = "\n".join([p.text for p in doc.paragraphs])
        return text
    except Exception as e:
        return f"Word文档解析错误: {str(e)}"


def extract_text_from_txt(file_path):
    """从文本文件读取内容"""
    for encoding in ['utf-8', 'gbk', 'gb2312', 'latin-1']:
        try:
            with open(file_path, 'r', encoding=encoding) as f:
                return f.read()
        except:
            continue
    return "文件编码不支持"


def load_personalities():
    """加载 AI 性格设定"""
    if os.path.exists(config.PERSONALITIES_FILE):
        try:
            with open(config.PERSONALITIES_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    return config.DEFAULT_PERSONALITIES


def save_personalities(personalities):
    """保存 AI 性格设定"""
    os.makedirs(os.path.dirname(config.PERSONALITIES_FILE), exist_ok=True)
    with open(config.PERSONALITIES_FILE, 'w', encoding='utf-8') as f:
        json.dump(personalities, f, ensure_ascii=False, indent=2)


# ==================== Todos Helpers ====================
TODOS_FILE = os.path.join(os.path.dirname(__file__), 'data', 'todos.json')

def load_todos():
    """读取待办事项"""
    if not os.path.exists(TODOS_FILE):
        return []
    try:
        with open(TODOS_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return []

def save_todos(todos):
    """保存待办事项"""
    os.makedirs(os.path.dirname(TODOS_FILE), exist_ok=True)
    with open(TODOS_FILE, 'w', encoding='utf-8') as f:
        json.dump(todos, f, ensure_ascii=False, indent=2)


# ==================== Minimax API ====================

def call_minimax_api(messages, stream=False, model=None):
    """
    调用 Minimax 2.5 CN API (或视觉大模型)
    messages: OpenAI 格式的消息列表 [{role, content}]
    stream: 是否使用流式响应
    model: 可选的模型名称，默认使用 config.MODEL_NAME
    """
    headers = {
        "Authorization": f"Bearer {config.API_KEY}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": model or config.MODEL_NAME,
        "messages": messages,
        "stream": stream,
        "temperature": 0.7,
        "max_tokens": 4096,
    }
    
    try:
        response = requests.post(
            config.API_BASE_URL,
            headers=headers,
            json=payload,
            timeout=120,
            stream=stream
        )
        response.raise_for_status()
        
        if stream:
            return response
        else:
            return response.json()
    except requests.exceptions.RequestException as e:
        print(f"[ERROR] Minimax API 调用失败: {e}")
        return {"error": f"API调用失败: {str(e)}"}


def build_study_prompt(query, retrieved_chunks):
    """构建学习模式的 prompt"""
    context = "\n\n".join([
        f"[来源: {chunk['metadata'].get('filename', '未知')}]\n{chunk['document']}"
        for chunk in retrieved_chunks
    ])
    
    system_msg = """你是一个专业的学习助手，负责帮助学生理解课程内容。
请根据提供的参考资料来回答问题。
- 如果参考资料中有相关信息，请基于资料回答，并指出信息来源。
- 如果参考资料中没有直接相关的信息，请如实告知，但可以基于你的知识提供补充。
- 回答时请使用清晰的结构，适当使用标题、列表等格式。
- 对于数学公式和符号，请使用 LaTeX 格式。"""
    
    user_msg = f"""以下是相关的课程参考资料：

{context}

---

学生的问题：{query}"""
    
    return [
        {"role": "system", "content": system_msg},
        {"role": "user", "content": user_msg}
    ]


_WEATHER_CITY_MAP = {
    "北京": "Beijing", "上海": "Shanghai", "广州": "Guangzhou", "深圳": "Shenzhen",
    "成都": "Chengdu", "杭州": "Hangzhou", "南京": "Nanjing", "武汉": "Wuhan",
    "西安": "Xian", "重庆": "Chongqing", "天津": "Tianjin", "苏州": "Suzhou",
    "香港": "Hong Kong", "澳门": "Macau", "台北": "Taipei",
}

_WEATHER_KEYWORDS = ["天气", "气温", "温度", "下雨", "下雪", "晴天", "阴天", "穿什么"]
_GENERAL_KEYWORDS = ["今天", "现在", "最新", "新闻", "股价", "谁是", "搜一下", "搜索", "最近", "热点"]


def search_web_for_context(query):
    """用 DDGS 搜索，为 AI 提供实时网页上下文"""
    import re

    is_weather = any(k in query for k in _WEATHER_KEYWORDS)
    is_general = any(k in query for k in _GENERAL_KEYWORDS)

    if not is_weather and not is_general:
        return ""

    try:
        if is_weather:
            # 天气查询：先从字典匹配城市，用英文搜索结果更精准
            city_en = None
            for zh, en in _WEATHER_CITY_MAP.items():
                if zh in query:
                    city_en = en
                    break
            if not city_en:
                # 字典未收录，尝试提取城市名（保留汉字，去除功能词）
                city_en = re.sub(
                    r"帮我|查一下|一下|告诉我|今天|明天|后天|现在|的|怎么样|如何|好不好|"
                    r"穿什么衣服|多少|几度|" + "|".join(_WEATHER_KEYWORDS),
                    "", query
                ).strip()
            search_q = f"weather {city_en} China now"
        else:
            search_q = query

        print(f"[Web Search] 搜索: {search_q}")
        results = list(DDGS().text(search_q, max_results=4))
        if not results:
            print("[Web Search] 无结果")
            return ""
        context = "【实时网页搜索结果】\n"
        for i, r in enumerate(results):
            context += f"{i+1}. {r.get('title', '')}: {r.get('body', '')}\n"
        print(f"[Web Search] 获取到 {len(results)} 条结果")
        return context
    except Exception as e:
        print(f"[Web Search] 搜索失败: {e}")
        return ""


def summarize_history(history_messages):
    """如果历史太长，使用 LLM 总结旧对话"""
    if not history_messages or len(history_messages) <= 6:
        return ""
        
    # 只抽取前面的旧消息进行摘要，保留最新的 4 条
    old_messages = history_messages[:-4]
    prompt = "请用不超过100字的长度，简要总结以下对话的历史记录，保留用户提到的关键事实、偏好和讨论核心：\n\n"
    for msg in old_messages:
        role = "用户" if msg.get('role') == 'user' else "AI"
        prompt += f"{role}: {msg.get('content', '')[:100]}...\n"
        
    messages = [
        {"role": "system", "content": "你是一个对话摘要提取助手。"},
        {"role": "user", "content": prompt}
    ]
    
    result = call_minimax_api(messages, stream=False, model=config.MODEL_NAME)
    if 'error' not in result:
        choices = result.get('choices', [])
        if choices:
            summary = choices[0].get('message', {}).get('content', '')
            if summary:
                print(f"[Memory] 生成了历史摘要: {summary[:30]}...")
                return summary
    return ""


def build_chat_prompt(query, personality_prompt, memory_chunks, chat_history=None):
    """构建聊天模式的 prompt"""
    system_msg = personality_prompt
    
    if memory_chunks:
        memory_context = "\n".join([
            f"- {chunk['document'][:200]}"
            for chunk in memory_chunks
        ])
        system_msg += f"\n\n以下是关于用户最近动态的一些信息，你可以自然地参考它们，但不要刻意提起：\n{memory_context}"
        
    # 添加网页搜索结果
    web_context = search_web_for_context(query)
    if web_context:
        system_msg += f"\n\n{web_context}\n请结合上述最新信息回答用户。"
    
    
    # 历史摘要
    summary = summarize_history(chat_history) if chat_history else ""
    if summary:
        system_msg += f"\n\n【之前的对话摘要】：{summary}"
        
    system_msg += '\n\n【系统级指令：日程管理，必须严格执行】\n当用户要求添加日程、待办、提醒、打卡时，你必须同时做两件事：\n① 用自然语言回应用户（告知已添加）\n② 在回复的最后一行单独输出以下 JSON 标记，不加任何多余字符：\n[TODO: {“action”: “add_todo”, “title”: “待办标题”}]\n\n示例：\n用户说”帮我把明天开会加入日程” -> 最后一行必须是：[TODO: {“action”: “add_todo”, “title”: “明天开会”}]\n用户说”提醒我去健身” -> 最后一行必须是：[TODO: {“action”: “add_todo”, “title”: “去健身”}]\n用户说”把投简历加入打卡” -> 最后一行必须是：[TODO: {“action”: “add_todo”, “title”: “投简历”}]\n\n只有用户明确要求添加日程/待办/打卡时才输出此标记，闲聊不要输出。'
        
    messages = [{"role": "system", "content": system_msg}]
    
    # 添加历史对话
    if chat_history:
        if summary:
            # 只有摘要时，保留最后 4 条原话
            recent = chat_history[-4:]
        else:
            # 没有摘要时，最多保留最近 6 条
            recent = chat_history[-6:]
            
        for msg in recent:
            messages.append({
                "role": msg.get("role", "user"),
                "content": msg.get("content", "")
            })
    
    messages.append({"role": "user", "content": query})
    
    return messages


# ==================== 路由 ====================

@app.route('/')
def index():
    """主页"""
    return render_template('index.html')


@app.route('/api/chat', methods=['POST'])
def chat():
    """聊天 API（支持学习模式和聊天模式）"""
    data = request.json
    mode = data.get('mode', 'study')
    prompt = data.get('prompt', '')
    stream = data.get('stream', True)
    personality_id = data.get('personality_id', 'default')
    chat_history = data.get('history', [])
    image_url = data.get('image_url')
    
    if not prompt:
        return jsonify({"error": "请输入消息"}), 400
    
    if mode == 'study':
        # 学习模式：检索课程资料
        retrieved = knowledge.retrieve(config.STUDY_COLLECTION, prompt, top_k=5)
        messages = build_study_prompt(prompt, retrieved)
        sources = [
            {"filename": chunk['metadata'].get('filename', ''), "score": round(1 - chunk['distance'], 3)}
            for chunk in retrieved
        ] if retrieved else []
    else:
        # 聊天模式：加载性格 + 检索记忆
        personalities = load_personalities()
        personality = personalities.get(personality_id, personalities.get('default', {}))
        personality_prompt = personality.get('prompt', '你是一个友好的AI助手。')
        
        # 检索相关记忆
        memory_chunks = knowledge.retrieve(config.MEMORY_COLLECTION, prompt, top_k=3)
        
        messages = build_chat_prompt(prompt, personality_prompt, memory_chunks, chat_history)
        sources = []
        
    # 多模态视觉消息构造
    if image_url:
        last_msg = messages[-1]
        last_msg["content"] = [
            {"type": "text", "text": last_msg["content"]},
            {"type": "image_url", "image_url": {"url": image_url}}
        ]
        
    model_to_use = "abab6.5s-vision" if image_url else config.MODEL_NAME
    
    if stream:
        # 流式响应
        def generate():
            if sources:
                yield f"data: {json.dumps({'type': 'sources', 'sources': sources}, ensure_ascii=False)}\n\n"

            def stream_api_response(api_messages, model):
                """流式调用 API，自动处理 minimax:tool_call 信号"""
                resp = call_minimax_api(api_messages, stream=True, model=model)
                if isinstance(resp, dict) and 'error' in resp:
                    yield f"data: {json.dumps({'type': 'error', 'content': resp['error']}, ensure_ascii=False)}\n\n"
                    return

                tool_call_buf = []
                is_tool_call = None

                for line in resp.iter_lines():
                    if not line:
                        continue
                    line_text = line.decode('utf-8')
                    if not line_text.startswith('data: '):
                        continue
                    json_str = line_text[6:]
                    if json_str.strip() == '[DONE]':
                        break
                    try:
                        chunk_data = json.loads(json_str)
                        choices = chunk_data.get('choices', [])
                        if not choices:
                            continue
                        delta = choices[0].get('delta', {})
                        content = delta.get('content', '')
                        if not content:
                            continue
                        # 第一个 chunk 判断是否是 tool_call
                        if is_tool_call is None:
                            is_tool_call = content.startswith('minimax:tool_call') or content.strip() == 'minimax'
                        if is_tool_call:
                            tool_call_buf.append(content)
                        else:
                            yield f"data: {json.dumps({'type': 'content', 'content': content}, ensure_ascii=False)}\n\n"
                    except json.JSONDecodeError:
                        continue

                # 处理 tool_call：搜索后二次调用
                if tool_call_buf:
                    raw = ''.join(tool_call_buf)
                    search_query = raw.replace('minimax:tool_call', '').strip()
                    print(f"[Tool Call] 模型请求搜索: {search_query}")
                    yield f"data: {json.dumps({'type': 'content', 'content': '🔍 搜索中...\n\n'}, ensure_ascii=False)}\n\n"

                    try:
                        results = list(DDGS().text(search_query, max_results=4))
                        search_context = "\n".join(
                            f"{i+1}. {r.get('title','')}: {r.get('body','')}"
                            for i, r in enumerate(results)
                        ) if results else "搜索无结果"
                    except Exception as e:
                        search_context = f"搜索失败: {e}"
                        print(f"[Tool Call] {e}")

                    # 把搜索结果拼入最后一条 user 消息，重新请求
                    new_msgs = list(api_messages[:-1])
                    last = api_messages[-1]
                    last_content = last.get('content', '')
                    if isinstance(last_content, list):
                        new_msgs.append(last)   # 多模态消息不修改
                    else:
                        new_msgs.append({
                            "role": "user",
                            "content": f"{last_content}\n\n【网页搜索结果】\n{search_context}"
                        })

                    resp2 = call_minimax_api(new_msgs, stream=True, model=model)
                    if isinstance(resp2, dict) and 'error' in resp2:
                        yield f"data: {json.dumps({'type': 'error', 'content': resp2['error']}, ensure_ascii=False)}\n\n"
                        return
                    for line in resp2.iter_lines():
                        if not line:
                            continue
                        line_text = line.decode('utf-8')
                        if not line_text.startswith('data: '):
                            continue
                        json_str = line_text[6:]
                        if json_str.strip() == '[DONE]':
                            break
                        try:
                            chunk_data = json.loads(json_str)
                            choices = chunk_data.get('choices', [])
                            if choices:
                                content = choices[0].get('delta', {}).get('content', '')
                                if content:
                                    yield f"data: {json.dumps({'type': 'content', 'content': content}, ensure_ascii=False)}\n\n"
                        except json.JSONDecodeError:
                            continue

            yield from stream_api_response(messages, model_to_use)
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
        
        return Response(
            stream_with_context(generate()),
            mimetype='text/event-stream',
            headers={
                'Cache-Control': 'no-cache',
                'X-Accel-Buffering': 'no',
                'Connection': 'keep-alive',
            }
        )
    else:
        # 非流式响应
        result = call_minimax_api(messages, stream=False, model=model_to_use)
        
        if 'error' in result:
            return jsonify(result), 500
        
        content = ''
        choices = result.get('choices', [])
        if choices:
            content = choices[0].get('message', {}).get('content', '')
        
        return jsonify({
            'content': content,
            'sources': sources
        })


# ==================== 知识库管理 ====================

@app.route('/api/knowledge/stats', methods=['GET'])
def knowledge_stats():
    """获取知识库统计"""
    study_stats = knowledge.get_collection_stats(config.STUDY_COLLECTION)
    memory_stats = knowledge.get_collection_stats(config.MEMORY_COLLECTION)
    return jsonify({
        'study': study_stats,
        'memory': memory_stats
    })


@app.route('/api/knowledge/documents', methods=['GET'])
def knowledge_documents():
    """列出知识库文档"""
    collection = request.args.get('collection', config.STUDY_COLLECTION)
    docs = knowledge.list_documents(collection)
    return jsonify(docs)


@app.route('/api/knowledge/upload', methods=['POST'])
def upload_knowledge():
    """上传文件到学习知识库"""
    if 'file' not in request.files:
        return jsonify({"error": "未找到文件"}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "未选择文件"}), 400
    
    if not allowed_file(file.filename):
        return jsonify({"error": f"不支持的文件类型"}), 400
    
    filename = secure_filename(file.filename)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_filename = f"{timestamp}_{filename}"
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], safe_filename)
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    file.save(file_path)
    
    # 提取文本
    ext = filename.rsplit('.', 1)[1].lower()
    if ext == 'pdf':
        text = extract_text_from_pdf(file_path)
    elif ext in ['doc', 'docx']:
        text = extract_text_from_docx(file_path)
    else:
        text = extract_text_from_txt(file_path)
    
    if not text or len(text) < 20:
        return jsonify({"error": "文件内容为空或无法提取"}), 400
    
    chunks = knowledge.chunk_text(text)
    doc_id = f"upload_{safe_filename}"
    metadatas = [{'filename': filename, 'source': 'upload'} for _ in chunks]
    knowledge.add_document(config.STUDY_COLLECTION, doc_id, chunks, metadatas)
    
    return jsonify({
        "success": True,
        "doc_id": doc_id,
        "filename": filename,
        "chunks": len(chunks),
        "message": f"文件已添加到知识库（{len(chunks)} 个段落）"
    })


@app.route('/api/knowledge/delete', methods=['POST'])
def delete_knowledge():
    """从知识库删除文档"""
    data = request.json
    doc_id = data.get('doc_id')
    collection = data.get('collection', config.STUDY_COLLECTION)
    
    if not doc_id:
        return jsonify({"error": "缺少 doc_id"}), 400
    
    count = knowledge.delete_document(collection, doc_id)
    return jsonify({
        "success": True,
        "deleted_chunks": count,
        "message": f"已删除 {count} 个段落"
    })


# ==================== 备忘录同步 ====================

@app.route('/api/notes/sync', methods=['POST'])
def sync_notes():
    """同步 Mac 备忘录"""
    result = sync_notes_to_knowledge()
    return jsonify(result)


@app.route('/api/notes/preview', methods=['GET'])
def preview_notes():
    """预览 Mac 备忘录（不导入）"""
    notes = read_mac_notes()
    preview = [{
        'title': n['title'],
        'folder': n['folder'],
        'date': n['date'],
        'preview': n['body'][:100] + '...' if len(n['body']) > 100 else n['body']
    } for n in notes[:20]]
    return jsonify({"count": len(notes), "preview": preview})


# ==================== 性格管理 ====================

@app.route('/api/personalities', methods=['GET'])
def get_personalities():
    """获取所有性格设定"""
    return jsonify(load_personalities())


@app.route('/api/personalities', methods=['POST'])
def save_personality():
    """保存/更新性格设定"""
    data = request.json
    pid = data.get('id')
    name = data.get('name', '')
    prompt = data.get('prompt', '')
    
    if not pid or not name or not prompt:
        return jsonify({"error": "缺少必要字段"}), 400
    
    personalities = load_personalities()
    personalities[pid] = {"name": name, "prompt": prompt}
    save_personalities(personalities)
    
    return jsonify({"success": True, "message": "性格设定已保存"})


@app.route('/api/personalities/<pid>', methods=['DELETE'])
def delete_personality(pid):
    """删除性格设定"""
    personalities = load_personalities()
    if pid in personalities and pid != 'default':
        del personalities[pid]
        save_personalities(personalities)
        return jsonify({"success": True})
    return jsonify({"error": "无法删除"}), 400


# ==================== 对话历史 ====================

@app.route('/api/history', methods=['GET', 'POST'])
def history():
    """对话历史管理"""
    os.makedirs(app.config['HISTORY_FOLDER'], exist_ok=True)
    
    if request.method == 'GET':
        conversation_id = request.args.get('conversation_id')
        if conversation_id:
            file_path = os.path.join(app.config['HISTORY_FOLDER'], f"{conversation_id}.json")
            if os.path.exists(file_path):
                with open(file_path, 'r', encoding='utf-8') as f:
                    return jsonify(json.load(f))
            return jsonify({"error": "对话不存在"}), 404
        else:
            histories = []
            for filename in os.listdir(app.config['HISTORY_FOLDER']):
                if filename.endswith('.json'):
                    with open(os.path.join(app.config['HISTORY_FOLDER'], filename), 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        histories.append({
                            "conversation_id": data.get('conversation_id'),
                            "mode": data.get('mode'),
                            "title": data.get('title'),
                            "created_at": data.get('created_at'),
                            "updated_at": data.get('updated_at'),
                            "message_count": len(data.get('messages', []))
                        })
            histories.sort(key=lambda x: x.get('updated_at', ''), reverse=True)
            return jsonify(histories)
    
    elif request.method == 'POST':
        data = request.json
        conversation_id = data.get('conversation_id')
        if not conversation_id:
            return jsonify({"error": "缺少 conversation_id"}), 400
        
        file_path = os.path.join(app.config['HISTORY_FOLDER'], f"{conversation_id}.json")
        data['updated_at'] = datetime.now().isoformat()
        if not os.path.exists(file_path):
            data['created_at'] = data['updated_at']
        
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        
        return jsonify({"success": True})


@app.route('/api/history/<conversation_id>', methods=['DELETE'])
def delete_history(conversation_id):
    """删除对话历史"""
    file_path = os.path.join(app.config['HISTORY_FOLDER'], f"{conversation_id}.json")
    if os.path.exists(file_path):
        os.remove(file_path)
        return jsonify({"success": True})
    return jsonify({"error": "对话不存在"}), 404


# ==================== 图片生成 ====================

@app.route('/api/image/generate', methods=['POST'])
def generate_image():
    """调用火山引擎 doubao-seedream 图片生成 API"""
    data = request.json
    prompt = data.get('prompt', '')
    aspect_ratio = data.get('aspect_ratio', '1:1')
    
    if not prompt:
        return jsonify({"error": "请输入图片描述"}), 400
    
    # 将前端的 aspect_ratio 转换为 size 参数
    size_map = {
        '1:1': '1024x1024',
        '16:9': '1920x1080',
        '9:16': '1080x1920',
        '4:3': '1024x768',
        '3:4': '768x1024',
    }
    size = size_map.get(aspect_ratio, '1024x1024')
    
    headers = {
        "Authorization": f"Bearer {config.IMAGE_API_KEY}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": config.IMAGE_MODEL,
        "prompt": prompt,
        "response_format": "url",
        "n": 1,
        "size": size
    }
    
    try:
        print(f"[IMAGE] 生成图片: {prompt[:50]}... (size={size})")
        response = requests.post(
            config.IMAGE_API_URL,
            headers=headers,
            json=payload,
            timeout=120
        )
        result = response.json()
        
        # 检查火山引擎错误
        if 'error' in result:
            error_msg = result['error'].get('message', str(result['error']))
            print(f"[ERROR] 图片生成失败: {error_msg}")
            return jsonify({"error": f"图片生成失败: {error_msg}"}), 500
        
        # 提取图片 URL
        images = []
        if 'data' in result and result['data']:
            for item in result['data']:
                if 'url' in item:
                    images.append(item['url'])
                elif 'b64_json' in item:
                    import base64
                    img_data = base64.b64decode(item['b64_json'])
                    img_filename = f"gen_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                    img_path = os.path.join(app.config['UPLOAD_FOLDER'], 'generated', img_filename)
                    os.makedirs(os.path.dirname(img_path), exist_ok=True)
                    with open(img_path, 'wb') as f:
                        f.write(img_data)
                    images.append(f"/static/generated/{img_filename}")
        
        if not images:
            return jsonify({"error": "API 未返回图片"}), 500
        
        return jsonify({
            "success": True,
            "images": images,
            "prompt": prompt
        })
        
    except requests.exceptions.RequestException as e:
        error_msg = str(e)
        if hasattr(e, 'response') and e.response is not None:
            try:
                error_data = e.response.json()
                error_msg = error_data.get('error', {}).get('message', error_msg)
            except:
                error_msg = e.response.text[:200]
        print(f"[ERROR] 图片生成失败: {error_msg}")
        return jsonify({"error": f"图片生成失败: {error_msg}"}), 500


# ==================== 头像管理 ====================

def load_avatar_config():
    """加载头像配置"""
    if os.path.exists(config.AVATAR_CONFIG_FILE):
        try:
            with open(config.AVATAR_CONFIG_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    return {}

def save_avatar_config(avatars):
    """保存头像配置"""
    os.makedirs(os.path.dirname(config.AVATAR_CONFIG_FILE), exist_ok=True)
    with open(config.AVATAR_CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(avatars, f, ensure_ascii=False, indent=2)


@app.route('/api/avatars', methods=['GET'])
def get_avatars():
    """获取所有头像配置"""
    return jsonify(load_avatar_config())


@app.route('/api/avatars/upload', methods=['POST'])
def upload_avatar():
    """上传头像"""
    if 'file' not in request.files:
        return jsonify({"error": "未找到文件"}), 400
    
    file = request.files['file']
    avatar_key = request.form.get('key', 'user')  # user, ai_study, ai_chat, ai_image, ai_personality_xxx
    
    if file.filename == '':
        return jsonify({"error": "未选择文件"}), 400
    
    # 检查文件类型
    allowed = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
    ext = file.filename.rsplit('.', 1)[1].lower() if '.' in file.filename else ''
    if ext not in allowed:
        return jsonify({"error": "不支持的图片格式"}), 400
    
    # 保存文件
    os.makedirs(config.AVATARS_DIR, exist_ok=True)
    filename = f"{avatar_key}.{ext}"
    file_path = os.path.join(config.AVATARS_DIR, filename)
    file.save(file_path)
    
    # 更新配置
    avatars = load_avatar_config()
    avatars[avatar_key] = f"/static/avatars/{filename}"
    save_avatar_config(avatars)
    
    return jsonify({
        "success": True,
        "key": avatar_key,
        "url": f"/static/avatars/{filename}",
        "message": "头像已更新"
    })


@app.route('/api/avatars/default')
def get_default_avatar():
    """获取默认头像路径"""
    return jsonify({"url": "/static/avatars/default.png"})


# ==================== 密码锁屏 ====================

import hashlib

def hash_password(password):
    """哈希密码"""
    return hashlib.sha256(password.encode('utf-8')).hexdigest()

def load_password():
    """加载密码"""
    if os.path.exists(config.PASSWORD_FILE):
        try:
            with open(config.PASSWORD_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    # 首次使用，创建默认密码
    pw_data = {"hash": hash_password(config.DEFAULT_PASSWORD)}
    save_password(pw_data)
    return pw_data

def save_password(pw_data):
    """保存密码"""
    os.makedirs(os.path.dirname(config.PASSWORD_FILE), exist_ok=True)
    with open(config.PASSWORD_FILE, 'w', encoding='utf-8') as f:
        json.dump(pw_data, f)


@app.route('/api/auth/verify', methods=['POST'])
def verify_password():
    """验证密码"""
    data = request.json
    password = data.get('password', '')
    
    pw_data = load_password()
    if hash_password(password) == pw_data['hash']:
        return jsonify({"success": True})
    return jsonify({"success": False, "error": "密码错误"}), 401


@app.route('/api/auth/reset', methods=['POST'])
def reset_password():
    """重置密码"""
    data = request.json
    old_password = data.get('old_password', '')
    new_password = data.get('new_password', '')
    
    if not new_password or len(new_password) < 1:
        return jsonify({"error": "新密码不能为空"}), 400
    
    pw_data = load_password()
    if hash_password(old_password) != pw_data['hash']:
        return jsonify({"error": "旧密码错误"}), 401
    
    pw_data['hash'] = hash_password(new_password)
    save_password(pw_data)
    
    return jsonify({"success": True, "message": "密码已更新"})


# ==================== Todos API ====================

@app.route('/api/todos', methods=['GET'])
def get_todos():
    return jsonify(load_todos())

@app.route('/api/todos', methods=['POST'])
def add_todo():
    data = request.json
    title = data.get('title')
    if not title:
        return jsonify({"error": "缺少标题"}), 400
        
    todos = load_todos()
    new_todo = {
        "id": str(int(time.time() * 1000)),
        "title": title,
        "completed": False
    }
    todos.append(new_todo)
    save_todos(todos)
    return jsonify(new_todo)

@app.route('/api/todos/<todo_id>', methods=['PUT'])
def update_todo(todo_id):
    data = request.json
    todos = load_todos()
    for t in todos:
        if t['id'] == todo_id:
            if 'completed' in data:
                t['completed'] = data['completed']
            save_todos(todos)
            return jsonify(t)
    return jsonify({"error": "未找到待办"}), 404

@app.route('/api/todos/<todo_id>', methods=['DELETE'])
def delete_todo(todo_id):
    todos = load_todos()
    initial_len = len(todos)
    todos = [t for t in todos if t['id'] != todo_id]
    if len(todos) < initial_len:
        save_todos(todos)
        return jsonify({"success": True})
    return jsonify({"error": "未找到待办"}), 404


# ==================== 启动 ====================

if __name__ == '__main__':
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs(app.config['HISTORY_FOLDER'], exist_ok=True)
    os.makedirs(config.AVATARS_DIR, exist_ok=True)
    
    print("=" * 60)
    print("🤖 Francie Land")
    print("=" * 60)
    print(f"模型: {config.MODEL_NAME}")
    print(f"图片: {config.IMAGE_MODEL}")
    print(f"访问地址: http://localhost:5002")
    print(f"初始密码: {config.DEFAULT_PASSWORD}")
    print(f"按 Ctrl+C 停止服务器")
    print("=" * 60)
    
    # 启动定时任务（在 debug 模式下避免被 Werkzeug 重载器启动两次）
    if not app.debug or os.environ.get('WERKZEUG_RUN_MAIN') == 'true':
        scheduler = BackgroundScheduler()
        # 每天凌晨 3:00 执行一次
        scheduler.add_job(func=sync_notes_to_knowledge, trigger="cron", hour=3, minute=0)
        scheduler.start()
        print("⏰ 后台定时同步任务已开启 (每日 03:00)。")
    
    app.run(debug=True, host='0.0.0.0', port=5002)

