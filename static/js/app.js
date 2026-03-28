/**
 * AI 多模式个人助手 - 前端逻辑
 * 支持学习模式、聊天模式、画图模式
 * 包含密码锁屏、自定义头像、性格设定
 */

// ==================== State ====================
const state = {
    mode: 'study',
    conversationId: null,
    messages: [],
    personalities: {},
    currentPersonality: 'default',
    isGenerating: false,
    avatars: {},          // key -> url
    unlocked: false,
    unlocked: false,
    pendingAvatarKey: '',  // which avatar is being uploaded
    attachmentBase64: null // Store attached image as base64
};

// ==================== DOM Helpers ====================
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

// ==================== Init ====================
document.addEventListener('DOMContentLoaded', () => {
    checkLockState();
    setupLockEvents();
    setupKeyboardShortcuts();
});

function initApp() {
    loadAvatars();
    loadHistory();
    loadPersonalities();
    loadKnowledgeStats();
    loadTodos();
    setupAppEvents();
    switchMode(state.mode);
}

// ==================== Lock Screen ====================
function checkLockState() {
    const unlocked = sessionStorage.getItem('app_unlocked') === 'true';
    if (unlocked) {
        doUnlock();
    }
}

function setupLockEvents() {
    $('#unlockBtn').addEventListener('click', attemptUnlock);
    $('#lockPassword').addEventListener('keydown', (e) => {
        if (e.key === 'Enter') attemptUnlock();
    });
}

async function attemptUnlock() {
    const pw = $('#lockPassword').value;
    if (!pw) return;

    try {
        const res = await fetch('/api/auth/verify', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ password: pw })
        });
        const data = await res.json();

        if (data.success) {
            doUnlock();
        } else {
            $('#lockError').textContent = '❌ 密码错误';
            $('#lockPassword').value = '';
            $('#lockPassword').focus();
        }
    } catch (err) {
        $('#lockError').textContent = '❌ 连接失败';
    }
}

function doUnlock() {
    state.unlocked = true;
    sessionStorage.setItem('app_unlocked', 'true');
    $('#lockScreen').style.display = 'none';
    $('#appContainer').style.display = 'flex';
    initApp();
}

function lockApp() {
    state.unlocked = false;
    sessionStorage.removeItem('app_unlocked');
    $('#lockScreen').style.display = 'flex';
    $('#appContainer').style.display = 'none';
    $('#lockPassword').value = '';
    $('#lockError').textContent = '';
    $('#lockPassword').focus();
}

function setupKeyboardShortcuts() {
    document.addEventListener('keydown', (e) => {
        // Ctrl+L or Cmd+L to lock
        if ((e.ctrlKey || e.metaKey) && e.key === 'l') {
            e.preventDefault();
            if (state.unlocked) lockApp();
        }
    });
}

// ==================== App Events ====================
function setupAppEvents() {
    // Send
    $('#sendBtn').addEventListener('click', sendMessage);
    $('#messageInput').addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); }
    });
    $('#messageInput').addEventListener('input', () => {
        const el = $('#messageInput');
        el.style.height = 'auto';
        el.style.height = Math.min(el.scrollHeight, 200) + 'px';
    });

    // Attachments
    $('#attachBtn').addEventListener('click', () => $('#chatAttachment').click());
    $('#chatAttachment').addEventListener('change', handleAttachment);
    $('#removeAttachmentBtn').addEventListener('click', clearAttachment);

    // Modes
    $('#studyModeBtn').addEventListener('click', () => switchMode('study'));
    $('#chatModeBtn').addEventListener('click', () => switchMode('chat'));
    $('#imageModeBtn').addEventListener('click', () => switchMode('image'));

    // Top bar actions
    $('#newChatBtn').addEventListener('click', newChat);
    $('#clearHistoryBtn').addEventListener('click', clearAllHistory);
    $('#settingsBtn').addEventListener('click', openSettings);
    $('#lockBtn').addEventListener('click', lockApp);

    // Knowledge
    $('#uploadKnowledgeBtn').addEventListener('click', () => $('#knowledgeFileInput').click());
    $('#knowledgeFileInput').addEventListener('change', uploadKnowledge);

    // Notes
    $('#syncNotesBtn').addEventListener('click', syncNotes);

    // Personality
    $('#editPersonalityBtn').addEventListener('click', openPersonalityEditor);
    $('#deletePersonalityBtn').addEventListener('click', deletePersonality);
    $('#savePersonalityBtn').addEventListener('click', savePersonality);
    $('#personalitySelect').addEventListener('change', (e) => { state.currentPersonality = e.target.value; });

    // Sidebar
    $('#sidebarToggle').addEventListener('click', () => {
        $('#sidebar').classList.toggle('open');
        $('#sidebar').classList.toggle('collapsed');
    });

    // Password reset
    $('#resetPasswordBtn').addEventListener('click', resetPassword);

    // Avatar upload
    $('#avatarFileInput').addEventListener('change', handleAvatarUpload);

    // Todo panel
    $('#todoToggleBtn').addEventListener('click', () => $('#todoPanel').classList.toggle('active'));
    $('#closeTodoBtn').addEventListener('click', () => $('#todoPanel').classList.remove('active'));
    $('#addTodoBtn').addEventListener('click', () => addTodoFromInput());
    $('#newTodoInput').addEventListener('keydown', (e) => { if (e.key === 'Enter') addTodoFromInput(); });
}

// ==================== Mode ====================
function switchMode(mode) {
    state.mode = mode;
    $$('.mode-btn').forEach(btn => btn.classList.remove('active'));
    $(`.mode-btn[data-mode="${mode}"]`).classList.add('active');

    // Toggle panels
    $('#studySettingsPanel').style.display = mode === 'study' ? 'block' : 'none';
    $('#chatSettingsPanel').style.display = mode === 'chat' ? 'block' : 'none';
    $('#imageSettingsPanel').style.display = mode === 'image' ? 'block' : 'none';

    const placeholders = {
        study: '问一个关于课程的问题...',
        chat: '和 AI 聊聊天...',
        image: '描述你想要的画面...'
    };
    $('#messageInput').placeholder = placeholders[mode] || '';
    newChat();
}

function switchModeQuiet(mode) {
    state.mode = mode;
    $$('.mode-btn').forEach(btn => btn.classList.remove('active'));
    $(`.mode-btn[data-mode="${mode}"]`).classList.add('active');
    $('#studySettingsPanel').style.display = mode === 'study' ? 'block' : 'none';
    $('#chatSettingsPanel').style.display = mode === 'chat' ? 'block' : 'none';
    $('#imageSettingsPanel').style.display = mode === 'image' ? 'block' : 'none';
}

// ==================== Chat / Image ====================
function newChat() {
    state.conversationId = 'conv_' + Date.now();
    state.messages = [];
    const wrapper = $('#messagesWrapper');
    wrapper.innerHTML = '';
    wrapper.appendChild(createWelcomeScreen());
    $('#messageInput').focus();
    $$('.history-item').forEach(item => item.classList.remove('active'));
}

async function sendMessage() {
    const text = $('#messageInput').value.trim();
    if (!text || state.isGenerating) return;
    state.isGenerating = true;
    $('#sendBtn').disabled = true;

    // Remove welcome screen
    const welcome = $('#messagesWrapper').querySelector('.welcome-screen');
    if (welcome) welcome.remove();

    if (state.mode === 'image') {
        await handleImageGeneration(text);
    } else {
        await handleChatMessage(text);
    }

    state.isGenerating = false;
    $('#sendBtn').disabled = false;
    scrollToBottom();
}

async function handleChatMessage(text) {
    appendMessage('user', text);
    state.messages.push({ role: 'user', content: text });
    $('#messageInput').value = '';
    $('#messageInput').style.height = 'auto';

    const thinkingEl = appendThinking();

    try {
        const payload = {
            mode: state.mode,
            prompt: text,
            stream: true,
            personality_id: state.currentPersonality,
            history: state.messages.slice(0, -1)
        };
        if (state.attachmentBase64) {
            payload.image_url = state.attachmentBase64;
            clearAttachment();
        }

        const response = await fetch('/api/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);

        thinkingEl.remove();
        const msgEl = appendMessage('assistant', '');
        const contentEl = msgEl.querySelector('.message-text');
        let fullContent = '';
        let sources = [];

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const lines = buffer.split('\n');
            buffer = lines.pop();
            for (const line of lines) {
                if (line.startsWith('data: ')) {
                    const jsonStr = line.slice(6).trim();
                    if (!jsonStr) continue;
                    try {
                        const data = JSON.parse(jsonStr);
                        if (data.type === 'content') {
                            fullContent += data.content;
                            contentEl.innerHTML = renderMarkdown(fullContent);
                            scrollToBottom();
                        } else if (data.type === 'sources') {
                            sources = data.sources;
                        } else if (data.type === 'error') {
                            contentEl.innerHTML = `<span style="color:var(--danger)">❌ ${data.content}</span>`;
                        } else if (data.type === 'done') { break; }
                    } catch (e) { /* skip */ }
                }
            }
        }

        // 拦截 Todo 标签
        const todoMatch = fullContent.match(/\[TODO:\s*(\{.*?\})\s*\]/is);
        if (todoMatch) {
            try {
                const todoJson = JSON.parse(todoMatch[1]);
                if (todoJson.action === 'add_todo' && todoJson.title) {
                    addTodo(todoJson.title);
                }
            } catch (e) {
                console.error("解析 Todo JSON 失败", e);
            }
            fullContent = fullContent.replace(/\[TODO:\s*(\{.*?\})\s*\]/g, '').trim();
            contentEl.innerHTML = renderMarkdown(fullContent);
        } else {
            // 兜底：模型口头说"帮你添加了X"但漏掉标记时，从文本提取
            const fallbackMatch = fullContent.match(
                /(?:帮你|为你|已经?|我)[^，。！\n]{0,10}(?:添加|加入|记录|创建|设置)[^，。！\n]{0,5}(?:日程|待办|提醒|打卡)?[：:「『【\s"]*([^，。！\n「』】"]{2,20})/
            );
            if (fallbackMatch && /(?:日程|待办|提醒|打卡|添加|加入|记录)/.test(fullContent)) {
                addTodo(fallbackMatch[1].trim());
            }
        }

        if (sources.length > 0) {
            const sourcesHtml = sources.map(s =>
                `<span class="sources-tag">📄 ${s.filename} (${(s.score * 100).toFixed(0)}%)</span>`
            ).join('');
            contentEl.innerHTML += `<div style="margin-top:8px">${sourcesHtml}</div>`;
        }

        state.messages.push({ role: 'assistant', content: fullContent });
        saveConversation();

    } catch (err) {
        thinkingEl.remove();
        appendMessage('assistant', `❌ 请求失败: ${err.message}`);
    }
}

async function handleImageGeneration(text) {
    appendMessage('user', text);
    state.messages.push({ role: 'user', content: text });
    $('#messageInput').value = '';
    $('#messageInput').style.height = 'auto';

    const thinkingEl = appendThinking();

    try {
        const aspectRatio = $('#aspectRatioSelect').value;
        const res = await fetch('/api/image/generate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ prompt: text, aspect_ratio: aspectRatio })
        });
        const data = await res.json();
        thinkingEl.remove();

        if (data.success && data.images && data.images.length > 0) {
            const imagesHtml = data.images.map(url =>
                `<img src="${url}" class="generated-image" onclick="window.open('${url}', '_blank')" alt="${text}">`
            ).join('');
            const msgEl = appendMessage('assistant', '');
            msgEl.querySelector('.message-text').innerHTML = `<p>🎨 根据「${text}」生成的图片：</p>${imagesHtml}`;
            state.messages.push({ role: 'assistant', content: `[图片] ${text}` });
        } else {
            appendMessage('assistant', `❌ ${data.error || '图片生成失败'}`);
        }
        saveConversation();
    } catch (err) {
        thinkingEl.remove();
        appendMessage('assistant', `❌ 图片生成失败: ${err.message}`);
    }
}

// ==================== Attachment ====================
function handleAttachment(e) {
    const file = e.target.files[0];
    if (!file) return;

    // File size check (e.g. 5MB)
    if (file.size > 5 * 1024 * 1024) {
        alert('图片过大，请上传 5MB 以内的图片');
        return;
    }

    const reader = new FileReader();
    reader.onload = (event) => {
        state.attachmentBase64 = event.target.result;
        $('#previewImage').src = state.attachmentBase64;
        $('#attachmentPreview').style.display = 'inline-block';
    };
    reader.readAsDataURL(file);
    e.target.value = '';
}

function clearAttachment() {
    state.attachmentBase64 = null;
    $('#previewImage').src = '';
    $('#attachmentPreview').style.display = 'none';
    $('#chatAttachment').value = '';
}

// ==================== Avatar ====================
async function loadAvatars() {
    try {
        const res = await fetch('/api/avatars');
        state.avatars = await res.json();
        applyAvatars();
    } catch (e) { console.error('Failed to load avatars', e); }
}

function applyAvatars() {
    // Update setting page avatar circles
    for (const [key, url] of Object.entries(state.avatars)) {
        const el = $(`#avatar_${key}`);
        if (el) {
            el.innerHTML = `<img src="${url}?t=${Date.now()}" alt="${key}">`;
        }
    }
}

function getUserAvatarHtml() {
    const url = state.avatars['user'];
    if (url) return `<img src="${url}" alt="我">`;
    return '<img src="/static/avatars/default.png" alt="我">';
}

function getAIAvatarHtml() {
    // Check mode-specific, then personality-specific, then fallback
    const modeKey = `ai_${state.mode}`;
    const personalityKey = `ai_personality_${state.currentPersonality}`;
    const url = state.avatars[personalityKey] || state.avatars[modeKey];
    if (url) return `<img src="${url}" alt="AI">`;
    const emojis = { study: '📚', chat: '💬', image: '🎨' };
    return emojis[state.mode] || '🤖';
}

function triggerAvatarUpload(key) {
    state.pendingAvatarKey = key;
    $('#avatarFileInput').click();
}

async function handleAvatarUpload(e) {
    const file = e.target.files[0];
    if (!file) return;

    const formData = new FormData();
    formData.append('file', file);
    formData.append('key', state.pendingAvatarKey);

    try {
        const res = await fetch('/api/avatars/upload', { method: 'POST', body: formData });
        const data = await res.json();
        if (data.success) {
            state.avatars[data.key] = data.url;
            applyAvatars();
        }
    } catch (err) {
        alert('头像上传失败');
    }
    e.target.value = '';
}

// ==================== Message Rendering ====================
function appendMessage(role, content) {
    const div = document.createElement('div');
    div.className = `message ${role}`;

    const avatarContent = role === 'user' ? getUserAvatarHtml() : getAIAvatarHtml();

    div.innerHTML = `
        <div class="message-avatar">${avatarContent}</div>
        <div class="message-body">
            <div class="message-content">
                <div class="message-text">${content ? renderMarkdown(content) : ''}</div>
            </div>
            ${role === 'assistant' ? `
            <div class="message-actions">
                <button onclick="copyMessage(this)">📋 复制</button>
            </div>` : ''}
        </div>
    `;
    $('#messagesWrapper').appendChild(div);
    scrollToBottom();
    return div;
}

function appendThinking() {
    const div = document.createElement('div');
    div.className = 'message assistant';
    const avatarContent = getAIAvatarHtml();
    div.innerHTML = `
        <div class="message-avatar">${avatarContent}</div>
        <div class="message-body">
            <div class="message-content">
                <div class="thinking-indicator">
                    <div class="thinking-dot"></div><div class="thinking-dot"></div><div class="thinking-dot"></div>
                </div>
            </div>
        </div>
    `;
    $('#messagesWrapper').appendChild(div);
    scrollToBottom();
    return div;
}

function createWelcomeScreen() {
    const div = document.createElement('div');
    div.className = 'welcome-screen';
    const icons = { study: '📚', chat: '💬', image: '🎨' };
    const names = { study: '学习模式', chat: '聊天模式', image: '画图模式' };
    const hints = { study: '问我任何关于课程资料的问题', chat: '和我聊聊天吧，我了解你的近况', image: '描述你想要的图片' };
    div.innerHTML = `
        <div class="welcome-icon">${icons[state.mode]}</div>
        <h1>${names[state.mode]}</h1>
        <p>${hints[state.mode]}</p>
    `;
    return div;
}

function renderMarkdown(text) {
    if (!text) return '';
    // 为流式渲染补偿尚未闭合的代码块
    const codeBlocks = (text.match(/```/g) || []).length;
    let safeText = text;
    if (codeBlocks % 2 !== 0) {
        safeText += '\n```';
    }

    try {
        if (typeof marked !== 'undefined') {
            return marked.parse(safeText);
        }
    } catch (e) {
        console.warn('Markdown parsing failed', e);
    }
    // Fallback simple parsing
    let html = safeText
        .replace(/```(\w*)\n([\s\S]*?)```/g, '<pre><code class="language-$1">$2</code></pre>')
        .replace(/`([^`]+)`/g, '<code>$1</code>')
        .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
        .replace(/\*(.+?)\*/g, '<em>$1</em>')
        .replace(/\n\n/g, '</p><p>')
        .replace(/\n/g, '<br>');
    return `<p>${html}</p>`;
}

function scrollToBottom() {
    const c = $('#messagesContainer');
    c.scrollTop = c.scrollHeight;
}

function copyMessage(btn) {
    const text = btn.closest('.message-body').querySelector('.message-text').innerText;
    navigator.clipboard.writeText(text).then(() => {
        btn.textContent = '✅ 已复制';
        setTimeout(() => btn.textContent = '📋 复制', 2000);
    });
}

// ==================== History ====================
async function loadHistory() {
    try {
        const res = await fetch('/api/history');
        const histories = await res.json();
        renderHistoryList(histories);
    } catch (e) { console.error('Failed to load history', e); }
}

function renderHistoryList(histories) {
    const list = $('#historyList');
    list.innerHTML = '';
    histories.forEach(h => {
        const div = document.createElement('div');
        div.className = `history-item ${h.conversation_id === state.conversationId ? 'active' : ''}`;
        const icons = { study: '📚', chat: '💬', image: '🎨' };
        div.innerHTML = `
            <span class="mode-badge">${icons[h.mode] || '💬'}</span>
            <span class="title">${h.title || '新对话'}</span>
            <button class="delete-btn" onclick="event.stopPropagation(); deleteHistory('${h.conversation_id}')">✕</button>
        `;
        div.addEventListener('click', () => loadConversation(h.conversation_id));
        list.appendChild(div);
    });
}

async function loadConversation(conversationId) {
    try {
        const res = await fetch(`/api/history?conversation_id=${conversationId}`);
        const data = await res.json();
        state.conversationId = conversationId;
        state.messages = data.messages || [];
        if (data.mode) switchModeQuiet(data.mode);
        $('#messagesWrapper').innerHTML = '';
        state.messages.forEach(msg => appendMessage(msg.role, msg.content));
        $$('.history-item').forEach(item => item.classList.remove('active'));
    } catch (e) { console.error('Failed to load conversation', e); }
}

async function saveConversation() {
    if (!state.conversationId || state.messages.length === 0) return;
    const title = state.messages[0]?.content?.slice(0, 30) || '新对话';
    try {
        await fetch('/api/history', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                conversation_id: state.conversationId,
                mode: state.mode,
                title: title,
                messages: state.messages
            })
        });
        loadHistory();
    } catch (e) { console.error('Failed to save', e); }
}

async function deleteHistory(conversationId) {
    if (!confirm('确定要删除这条对话吗？\n此操作不可撤销。')) return;
    try {
        await fetch(`/api/history/${conversationId}`, { method: 'DELETE' });
        if (conversationId === state.conversationId) newChat();
        loadHistory();
    } catch (e) { console.error('Failed to delete', e); }
}

async function clearAllHistory() {
    if (!confirm('确定要清除所有对话历史吗？')) return;
    try {
        const res = await fetch('/api/history');
        const histories = await res.json();
        for (const h of histories) {
            await fetch(`/api/history/${h.conversation_id}`, { method: 'DELETE' });
        }
        newChat();
        loadHistory();
    } catch (e) { console.error('Failed to clear', e); }
}

// ==================== Knowledge ====================
async function loadKnowledgeStats() {
    try {
        const res = await fetch('/api/knowledge/stats');
        const data = await res.json();
        const count = data.study?.count || 0;
        $('#knowledgeInfo').textContent = count > 0
            ? `📚 知识库: ${count} 个文本段落`
            : '📚 知识库为空';
    } catch (e) { $('#knowledgeInfo').textContent = '📚 知识库状态获取失败'; }
}

async function uploadKnowledge(e) {
    const file = e.target.files[0];
    if (!file) return;
    const formData = new FormData();
    formData.append('file', file);
    $('#knowledgeInfo').textContent = `📚 正在上传 ${file.name}...`;
    try {
        const res = await fetch('/api/knowledge/upload', { method: 'POST', body: formData });
        const data = await res.json();
        if (data.success) { $('#knowledgeInfo').textContent = `✅ ${data.message}`; loadKnowledgeStats(); }
        else { $('#knowledgeInfo').textContent = `❌ ${data.error}`; }
    } catch (err) { $('#knowledgeInfo').textContent = `❌ 上传失败`; }
    e.target.value = '';
}

// ==================== Notes ====================
async function syncNotes() {
    $('#syncStatus').textContent = '🔄 正在同步备忘录...';
    $('#syncNotesBtn').disabled = true;
    try {
        const res = await fetch('/api/notes/sync', { method: 'POST' });
        const data = await res.json();
        $('#syncStatus').textContent = data.success ? `✅ ${data.message}` : `❌ ${data.message}`;
    } catch (err) { $('#syncStatus').textContent = `❌ 同步失败`; }
    finally { $('#syncNotesBtn').disabled = false; }
}

// ==================== Personalities ====================
async function loadPersonalities() {
    try {
        const res = await fetch('/api/personalities');
        state.personalities = await res.json();
        renderPersonalitySelect();
    } catch (e) { console.error('Failed to load personalities', e); }
}

function renderPersonalitySelect() {
    const select = $('#personalitySelect');
    select.innerHTML = '';
    for (const [id, p] of Object.entries(state.personalities)) {
        const opt = document.createElement('option');
        opt.value = id;
        opt.textContent = p.name;
        if (id === state.currentPersonality) opt.selected = true;
        select.appendChild(opt);
    }
}

function openPersonalityEditor() {
    const p = state.personalities[state.currentPersonality];
    $('#personalityId').value = state.currentPersonality === 'default' ? '' : state.currentPersonality;
    $('#personalityName').value = p?.name || '';
    $('#personalityPrompt').value = p?.prompt || '';
    openModal('personalityModal');
}

async function deletePersonality() {
    const id = state.currentPersonality;
    if (id === 'default') { alert('默认性格不能删除'); return; }
    const name = state.personalities[id]?.name || id;
    if (!confirm(`确定要删除性格「${name}」吗？\n此操作不可撤销。`)) return;
    try {
        const res = await fetch(`/api/personalities/${id}`, { method: 'DELETE' });
        const data = await res.json();
        if (data.success) {
            state.currentPersonality = 'default';
            await loadPersonalities();
        } else {
            alert(data.error || '删除失败');
        }
    } catch (e) { alert('删除失败'); }
}

async function savePersonality() {
    const id = $('#personalityId').value.trim() || 'custom_' + Date.now();
    const name = $('#personalityName').value.trim();
    const prompt = $('#personalityPrompt').value.trim();
    if (!name || !prompt) { alert('请填写名称和提示词'); return; }
    try {
        const res = await fetch('/api/personalities', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id, name, prompt })
        });
        const data = await res.json();
        if (data.success) { state.currentPersonality = id; await loadPersonalities(); closeModal('personalityModal'); }
    } catch (e) { alert('保存失败'); }
}

// ==================== Todo / 打卡 ====================

async function loadTodos() {
    try {
        const res = await fetch('/api/todos');
        const todos = await res.json();
        renderTodos(todos);
    } catch (e) { console.error('加载待办失败', e); }
}

function renderTodos(todos) {
    const list = $('#todoList');
    list.innerHTML = '';
    if (!todos.length) {
        list.innerHTML = '<p style="color:var(--text-muted);font-size:13px;text-align:center;margin-top:24px;">暂无日程，让 AI 帮你添加吧～</p>';
        return;
    }
    todos.forEach(t => {
        const div = document.createElement('div');
        div.className = `todo-item${t.completed ? ' completed' : ''}`;
        div.dataset.id = t.id;
        div.innerHTML = `
            <input type="checkbox" class="todo-checkbox" ${t.completed ? 'checked' : ''}>
            <span class="todo-title">${escapeHtml(t.title)}</span>
            <button class="todo-delete" title="删除">✕</button>
        `;
        div.querySelector('.todo-checkbox').addEventListener('change', (e) => {
            toggleTodo(t.id, e.target.checked);
        });
        div.querySelector('.todo-delete').addEventListener('click', () => {
            if (confirm(`确定删除「${t.title}」吗？`)) deleteTodo(t.id);
        });
        list.appendChild(div);
    });
}

function escapeHtml(str) {
    return str.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

async function addTodo(title) {
    if (!title.trim()) return;
    try {
        await fetch('/api/todos', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ title: title.trim() })
        });
        loadTodos();
        // 自动打开面板，让用户看到新增的项
        $('#todoPanel').classList.add('active');
    } catch (e) { console.error('添加待办失败', e); }
}

async function addTodoFromInput() {
    const input = $('#newTodoInput');
    await addTodo(input.value);
    input.value = '';
}

async function toggleTodo(id, completed) {
    try {
        await fetch(`/api/todos/${id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ completed })
        });
        loadTodos();
    } catch (e) { console.error('更新待办失败', e); }
}

async function deleteTodo(id) {
    try {
        await fetch(`/api/todos/${id}`, { method: 'DELETE' });
        loadTodos();
    } catch (e) { console.error('删除待办失败', e); }
}

// ==================== Password ====================
async function resetPassword() {
    const oldPw = $('#oldPassword').value;
    const newPw = $('#newPassword').value;
    if (!oldPw || !newPw) { $('#passwordStatus').textContent = '请填写旧密码和新密码'; return; }
    try {
        const res = await fetch('/api/auth/reset', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ old_password: oldPw, new_password: newPw })
        });
        const data = await res.json();
        if (data.success) {
            $('#passwordStatus').textContent = '✅ 密码已更新';
            $('#passwordStatus').style.color = 'var(--success)';
            $('#oldPassword').value = '';
            $('#newPassword').value = '';
        } else {
            $('#passwordStatus').textContent = `❌ ${data.error}`;
            $('#passwordStatus').style.color = 'var(--danger)';
        }
    } catch (e) {
        $('#passwordStatus').textContent = '❌ 修改失败';
        $('#passwordStatus').style.color = 'var(--danger)';
    }
}

// ==================== Settings ====================
async function openSettings() {
    openModal('settingsModal');
    loadAvatars();

    try {
        const res = await fetch('/api/knowledge/documents?collection=study_docs');
        const docs = await res.json();
        const list = $('#studyDocsList');
        list.innerHTML = docs.length === 0
            ? '<span style="color:var(--text-muted)">暂无文档</span>'
            : docs.map(d => `<div class="doc-item"><span class="doc-name">📄 ${d.filename || d.doc_id}</span><span class="doc-chunks">${d.chunk_count} 段</span></div>`).join('');
    } catch (e) { $('#studyDocsList').innerHTML = '加载失败'; }

    try {
        const res = await fetch('/api/knowledge/documents?collection=memories');
        const docs = await res.json();
        const list = $('#memoryDocsList');
        list.innerHTML = docs.length === 0
            ? '<span style="color:var(--text-muted)">暂无备忘录数据</span>'
            : docs.map(d => `<div class="doc-item"><span class="doc-name">📝 ${d.filename || d.doc_id}</span><span class="doc-chunks">${d.chunk_count} 段</span></div>`).join('');
    } catch (e) { $('#memoryDocsList').innerHTML = '加载失败'; }
}

// ==================== Modal ====================
function openModal(id) { document.getElementById(id).style.display = 'flex'; }
function closeModal(id) { document.getElementById(id).style.display = 'none'; }
document.addEventListener('click', (e) => {
    if (e.target.classList.contains('modal-overlay')) e.target.style.display = 'none';
});
