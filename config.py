# Minimax 2.5 CN 配置
import os
from dotenv import load_dotenv

load_dotenv()

# API密钥（从环境变量读取，请在 .env 文件中配置）
API_KEY = os.environ.get("MINIMAX_API_KEY", "")

# API端点（国内）
API_BASE_URL = "https://api.minimaxi.com/v1/text/chatcompletion_v2"

# 模型名称
MODEL_NAME = "MiniMax-M2.5"

# ==================== 图片生成 ====================
IMAGE_API_KEY = os.environ.get("IMAGE_API_KEY", "")
IMAGE_API_URL = "https://ark.cn-beijing.volces.com/api/v3/images/generations"
IMAGE_MODEL = "doubao-seedream-4-0-250828"

# 三个模式
MODES = {
    "study": {
        "name": "📚 学习模式",
        "description": "根据课程资料回答问题"
    },
    "chat": {
        "name": "💬 聊天模式",
        "description": "自定义AI性格，了解你的近况"
    },
    "image": {
        "name": "🎨 画图模式",
        "description": "AI 生成图片"
    }
}

# ChromaDB 配置
CHROMA_PERSIST_DIR = os.path.join(os.path.dirname(__file__), 'data', 'chromadb')
STUDY_COLLECTION = "study_docs"
MEMORY_COLLECTION = "memories"

# Embedding 模型
EMBEDDING_MODEL = "BAAI/bge-small-zh-v1.5"

# 学习资料目录（从环境变量读取，或使用默认路径）
SLIDES_DIR = os.environ.get("SLIDES_DIR", os.path.join(os.path.expanduser("~"), "Documents", "slides"))

# 文件上传配置
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB
ALLOWED_EXTENSIONS = {'txt', 'pdf', 'doc', 'docx', 'pptx', 'md'}

# AI 性格预设
DEFAULT_PERSONALITIES = {
    "default": {
        "name": "默认助手",
        "prompt": '你是一个友好、热情的AI助手。'
    },
    "gentle": {
        "name": "温柔猫娘",
        "prompt": '你是一个温柔可爱的猫娘，说话时会加上"喵~"，性格温和体贴。'
    },
    "butler": {
        "name": "英式管家",
        "prompt": '你是一位优雅的英式管家，说话礼貌得体，称呼用户为"主人"。'
    }
}

# 性格配置存储路径
PERSONALITIES_FILE = os.path.join(os.path.dirname(__file__), 'data', 'personalities.json')

# ==================== 头像 ====================
AVATARS_DIR = os.path.join(os.path.dirname(__file__), 'static', 'avatars')
AVATAR_CONFIG_FILE = os.path.join(os.path.dirname(__file__), 'data', 'avatars.json')

# ==================== 密码锁屏 ====================
PASSWORD_FILE = os.path.join(os.path.dirname(__file__), 'data', 'password.json')
DEFAULT_PASSWORD = "1234"  # 初始密码

