# 阿里云百炼智能体应用本地网站

基于Flask和原生JavaScript开发的本地Web应用，集成阿里云百炼平台的三个智能体应用。

## 功能特性

- **三个智能体应用**：聊天应用、备忘录应用、学习助手应用
- **多轮对话**：支持session管理，保持上下文
- **对话历史**：自动保存对话历史到本地文件
- **文件上传**：学习助手支持上传PDF/Word/TXT文件
- **功能丰富的界面**：侧边栏历史列表、消息复制、响应式布局

## 安装和运行

### 1. 安装依赖

```bash
cd ~/bailian-agent-web
pip3 install -r requirements.txt
```

### 2. 运行服务器

```bash
python3 app.py
```

服务器启动后，在浏览器访问：**http://localhost:5001**

### 3. 停止服务器

在终端按 `Ctrl+C` 停止服务器。

## 使用说明

### 切换智能体

点击顶部导航栏的三个标签页，切换不同的智能体：
- **聊天应用**：用于日常闲聊
- **备忘录应用**：管理任务和事件
- **学习助手应用**：辅助学习，支持文件上传

### 对话管理

- **新建对话**：点击侧边栏的"新建对话"按钮
- **切换对话**：点击侧边栏的历史对话列表
- **删除对话**：悬停在历史对话上，点击删除按钮
- **清除所有历史**：点击侧边栏底部的"清除所有历史"按钮

### 文件上传（学习助手）

1. 切换到"学习助手应用"标签页
2. 点击输入框左侧的上传按钮
3. 选择PDF、Word或TXT文件（最大10MB）
4. 文件内容会被提取并发送给AI

### 消息操作

- **复制消息**：点击AI消息下方的"复制"按钮
- **多行输入**：按 `Shift+Enter` 换行，按 `Enter` 发送

## 项目结构

```
bailian-agent-web/
├── app.py                  # Flask后端服务器
├── config.py               # API配置
├── requirements.txt        # Python依赖
├── data/
│   ├── history/           # 对话历史（JSON）
│   └── uploads/           # 上传的文件
├── static/
│   ├── css/style.css      # 样式文件
│   └── js/app.js          # 前端逻辑
└── templates/
    └── index.html         # 主页面
```

## 配置说明

API配置存储在 `config.py` 文件中：

- **API_KEY**：阿里云百炼API密钥
- **APPS**：三个智能体应用的ID和信息
- **MAX_FILE_SIZE**：文件上传大小限制（默认10MB）
- **ALLOWED_EXTENSIONS**：允许的文件类型

## 技术栈

- **后端**：Flask 3.0
- **前端**：原生HTML/CSS/JavaScript
- **API**：阿里云百炼 DashScope API
- **文件处理**：PyPDF2、python-docx

## 注意事项

1. **API密钥安全**：请勿将 `config.py` 提交到公开的代码仓库
2. **文件大小限制**：上传文件不能超过10MB
3. **端口占用**：如果5001端口被占用，可以修改 `app.py` 中的端口号
4. **开发模式**：当前运行在Flask开发模式，生产环境建议使用WSGI服务器（如Gunicorn）

## 故障排除

### 端口已被占用

如果看到 "Address already in use" 错误：

```bash
# 修改 app.py 最后一行的端口号
app.run(debug=True, host='0.0.0.0', port=5002)  # 改为其他端口
```

### API调用失败

- 检查 `config.py` 中的API_KEY是否正确
- 检查应用ID是否正确
- 检查网络连接是否正常

### 文件上传失败

- 检查文件大小是否超过10MB
- 检查文件格式是否支持（PDF、Word、TXT）
- 检查 `data/uploads/` 目录是否有写入权限

## 更新日志

### v1.0.0 (2026-02-28)
- 初始版本发布
- 支持三个智能体应用切换
- 实现对话历史持久化
- 添加文件上传功能
- 功能丰富的UI界面

## 联系方式

如有问题或建议，请参考阿里云百炼官方文档：
- [DashScope应用调用文档](https://help.aliyun.com/zh/model-studio/dashscope-api-reference/)
- [百炼应用调用指南](https://www.alibabacloud.com/help/zh/model-studio/application-calling-guide)
