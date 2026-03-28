"""
PDF 课件导入脚本
将 SDSC5001 Slides 中的 PDF 文件导入到 ChromaDB
"""
import os
import sys
import fitz  # PyMuPDF
import knowledge
import config


def extract_text_from_pdf(file_path):
    """使用 PyMuPDF 提取 PDF 文本"""
    try:
        doc = fitz.open(file_path)
        text = ""
        for page_num, page in enumerate(doc):
            page_text = page.get_text()
            if page_text.strip():
                text += f"\n--- 第{page_num + 1}页 ---\n"
                text += page_text
        doc.close()
        return text
    except Exception as e:
        print(f"[ERROR] PDF 提取失败 {file_path}: {e}")
        return ""


def import_slides(slides_dir=None):
    """
    导入 PDF slides 到 ChromaDB
    """
    if slides_dir is None:
        slides_dir = config.SLIDES_DIR
    
    if not os.path.exists(slides_dir):
        print(f"[ERROR] 目录不存在: {slides_dir}")
        return
    
    # 获取所有 PDF 文件（排除 assn 文件夹）
    pdf_files = []
    for item in os.listdir(slides_dir):
        item_path = os.path.join(slides_dir, item)
        # 排除 assn 文件夹
        if os.path.isdir(item_path) and 'assn' in item.lower():
            print(f"[SKIP] 跳过 assn 文件夹: {item}")
            continue
        if item.lower().endswith('.pdf') and item.startswith('SDSC'):
            pdf_files.append(item_path)
    
    pdf_files.sort()
    print(f"[INFO] 找到 {len(pdf_files)} 个 PDF 文件")
    
    for pdf_path in pdf_files:
        filename = os.path.basename(pdf_path)
        print(f"\n[IMPORT] 正在导入: {filename}")
        
        # 提取文本
        text = extract_text_from_pdf(pdf_path)
        if not text or len(text) < 50:
            print(f"[WARN] 文件内容太少，跳过: {filename}")
            continue
        
        print(f"  提取文本: {len(text)} 字符")
        
        # 分 chunk
        chunks = knowledge.chunk_text(text, chunk_size=800, overlap=100)
        print(f"  分割为 {len(chunks)} 个段落")
        
        # 生成 doc_id
        doc_id = f"slide_{filename.replace(' ', '_').replace('.pdf', '')}"
        
        # 删除旧的同名文档
        knowledge.delete_document(config.STUDY_COLLECTION, doc_id)
        
        # 添加到知识库
        metadatas = [{
            'filename': filename,
            'source': 'pdf_slides',
        } for _ in chunks]
        
        knowledge.add_document(config.STUDY_COLLECTION, doc_id, chunks, metadatas)
        print(f"  ✅ 导入完成")
    
    # 输出统计
    stats = knowledge.get_collection_stats(config.STUDY_COLLECTION)
    print(f"\n{'='*50}")
    print(f"导入完成！")
    print(f"知识库总段落数: {stats['count']}")
    print(f"{'='*50}")


if __name__ == '__main__':
    import_slides()
