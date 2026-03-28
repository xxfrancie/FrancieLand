"""
Mac 备忘录同步模块
通过 JXA (JavaScript for Automation) 读取 Mac 备忘录内容，向量化后存入 ChromaDB
"""
import subprocess
import json
import os
import re
import tempfile
from datetime import datetime
import knowledge
import config


def read_mac_notes():
    """
    通过 JXA 读取 Mac 备忘录
    返回: list of {title, body, folder, date}
    """
    output_file = os.path.join(tempfile.gettempdir(), 'mac_notes_export.json')
    
    # 使用 JXA (JavaScript for Automation) 替代 AppleScript
    # JXA 处理大字符串和 JSON 序列化更可靠
    jxa_script = f'''
    ObjC.import("Foundation");
    var app = Application("Notes");
    app.includeStandardAdditions = true;
    var allNotes = app.notes();
    var result = [];
    for (var i = 0; i < allNotes.length; i++) {{
        try {{
            var n = allNotes[i];
            var title = n.name() || "";
            var body = n.plaintext() || "";
            var folder = n.container().name() || "";
            var modDate = "";
            try {{ modDate = n.modificationDate().toString(); }} catch(e) {{}}
            if (body.length > 5) {{
                result.push({{
                    "title": title,
                    "body": body,
                    "folder": folder,
                    "date": modDate
                }});
            }}
        }} catch(e) {{
            // skip problematic notes
        }}
    }}
    var jsonStr = JSON.stringify(result);
    var str = $.NSString.alloc.initWithUTF8String(jsonStr);
    str.writeToFileAtomicallyEncodingError("{output_file}", true, $.NSUTF8StringEncoding, null);
    result.length;
    '''
    
    try:
        result = subprocess.run(
            ['osascript', '-l', 'JavaScript', '-e', jxa_script],
            capture_output=True, text=True, timeout=120
        )
        
        if result.returncode != 0:
            print(f"[ERROR] JXA 执行失败: {result.stderr}")
            return []
        
        # 从文件中读取结果
        if not os.path.exists(output_file):
            print("[WARN] JXA 未生成输出文件")
            return []
        
        with open(output_file, 'r', encoding='utf-8') as f:
            notes = json.load(f)
        
        # 清理临时文件
        os.unlink(output_file)
        
        print(f"[INFO] JXA 读取到 {len(notes)} 条备忘录")
        return notes
        
    except subprocess.TimeoutExpired:
        print("[ERROR] JXA 超时")
        return []
    except json.JSONDecodeError as e:
        print(f"[ERROR] JSON 解析失败: {e}")
        return []
    except Exception as e:
        print(f"[ERROR] 读取备忘录失败: {e}")
        return []


def sync_notes_to_knowledge():
    """
    同步 Mac 备忘录到 ChromaDB memories collection
    返回同步结果
    """
    print("[INFO] 开始同步 Mac 备忘录...")
    
    notes = read_mac_notes()
    if not notes:
        return {"success": False, "message": "未读取到任何备忘录", "count": 0}
    
    print(f"[INFO] 读取到 {len(notes)} 条备忘录")
    
    # 清空旧的备忘录数据
    try:
        client, _ = knowledge.get_chroma_client()
        try:
            client.delete_collection(config.MEMORY_COLLECTION)
        except:
            pass
    except:
        pass
    
    synced = 0
    for i, note in enumerate(notes):
        doc_id = f"note_{i}_{re.sub(r'[^a-zA-Z0-9]', '_', note['title'][:30])}"
        
        # 组合标题和正文
        full_text = f"标题：{note['title']}\n"
        if note.get('folder'):
            full_text += f"文件夹：{note['folder']}\n"
        if note.get('date'):
            full_text += f"日期：{note['date']}\n"
        full_text += f"\n{note['body']}"
        
        # 分 chunk
        chunks = knowledge.chunk_text(full_text, chunk_size=500, overlap=50)
        if not chunks:
            continue
        
        metadatas = [{
            'filename': note['title'],
            'source': 'mac_notes',
            'folder': note.get('folder', ''),
            'date': note.get('date', ''),
        } for _ in chunks]
        
        knowledge.add_document(config.MEMORY_COLLECTION, doc_id, chunks, metadatas)
        synced += 1
    
    print(f"[INFO] 成功同步 {synced} 条备忘录")
    return {
        "success": True,
        "message": f"成功同步 {synced} 条备忘录",
        "count": synced,
        "total_read": len(notes)
    }


if __name__ == '__main__':
    result = sync_notes_to_knowledge()
    print(json.dumps(result, ensure_ascii=False, indent=2))
