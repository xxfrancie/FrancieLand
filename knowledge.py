"""
向量知识库模块
使用 ChromaDB + bge-small-zh-v1.5 实现语义检索
"""
import os
import chromadb
from sentence_transformers import SentenceTransformer
import config

# 全局 embedding 模型实例（懒加载）
_embedding_model = None

def get_embedding_model():
    """获取 embedding 模型实例"""
    global _embedding_model
    if _embedding_model is None:
        print("[INFO] 加载 embedding 模型...")
        _embedding_model = SentenceTransformer(config.EMBEDDING_MODEL)
        print("[INFO] Embedding 模型加载完成")
    return _embedding_model


class EmbeddingFunction(chromadb.EmbeddingFunction):
    """ChromaDB 自定义 embedding 函数"""
    def __call__(self, input):
        model = get_embedding_model()
        embeddings = model.encode(input, normalize_embeddings=True)
        return embeddings.tolist()


# 全局 ChromaDB 客户端
_chroma_client = None
_embedding_fn = None

def get_chroma_client():
    """获取 ChromaDB 客户端"""
    global _chroma_client, _embedding_fn
    if _chroma_client is None:
        os.makedirs(config.CHROMA_PERSIST_DIR, exist_ok=True)
        _chroma_client = chromadb.PersistentClient(path=config.CHROMA_PERSIST_DIR)
        _embedding_fn = EmbeddingFunction()
    return _chroma_client, _embedding_fn


def get_collection(collection_name):
    """获取或创建 collection"""
    client, embed_fn = get_chroma_client()
    return client.get_or_create_collection(
        name=collection_name,
        embedding_function=embed_fn,
        metadata={"hnsw:space": "cosine"}
    )


def add_document(collection_name, doc_id, chunks, metadatas=None):
    """
    添加文档到向量库
    chunks: list of str (文本段落)
    metadatas: list of dict (每个段落的元数据)
    """
    collection = get_collection(collection_name)
    
    ids = [f"{doc_id}_chunk_{i}" for i in range(len(chunks))]
    
    if metadatas is None:
        metadatas = [{"doc_id": doc_id, "chunk_index": i} for i in range(len(chunks))]
    else:
        for i, meta in enumerate(metadatas):
            meta["doc_id"] = doc_id
            meta["chunk_index"] = i
    
    # ChromaDB 批量添加（每批最多 5000 条）
    batch_size = 5000
    for start in range(0, len(chunks), batch_size):
        end = min(start + batch_size, len(chunks))
        collection.add(
            ids=ids[start:end],
            documents=chunks[start:end],
            metadatas=metadatas[start:end]
        )
    
    return ids


def retrieve(collection_name, query, top_k=5):
    """
    从向量库检索最相关的段落
    返回: list of {id, document, metadata, distance}
    """
    collection = get_collection(collection_name)
    
    if collection.count() == 0:
        return []
    
    results = collection.query(
        query_texts=[query],
        n_results=min(top_k, collection.count())
    )
    
    items = []
    if results and results['documents'] and results['documents'][0]:
        for i in range(len(results['documents'][0])):
            items.append({
                'id': results['ids'][0][i],
                'document': results['documents'][0][i],
                'metadata': results['metadatas'][0][i] if results['metadatas'] else {},
                'distance': results['distances'][0][i] if results['distances'] else 0
            })
    
    return items


def delete_document(collection_name, doc_id):
    """删除指定文档的所有 chunks"""
    collection = get_collection(collection_name)
    
    # 查找该文档的所有 chunk
    all_items = collection.get(where={"doc_id": doc_id})
    if all_items and all_items['ids']:
        collection.delete(ids=all_items['ids'])
        return len(all_items['ids'])
    return 0


def list_documents(collection_name):
    """列出 collection 中的所有文档"""
    collection = get_collection(collection_name)
    all_items = collection.get()
    
    # 按 doc_id 分组
    docs = {}
    if all_items and all_items['ids']:
        for i, item_id in enumerate(all_items['ids']):
            meta = all_items['metadatas'][i] if all_items['metadatas'] else {}
            doc_id = meta.get('doc_id', 'unknown')
            if doc_id not in docs:
                docs[doc_id] = {
                    'doc_id': doc_id,
                    'filename': meta.get('filename', ''),
                    'chunk_count': 0,
                    'source': meta.get('source', ''),
                }
            docs[doc_id]['chunk_count'] += 1
    
    return list(docs.values())


def get_collection_stats(collection_name):
    """获取 collection 统计信息"""
    collection = get_collection(collection_name)
    return {
        'name': collection_name,
        'count': collection.count()
    }


def chunk_text(text, chunk_size=800, overlap=100):
    """
    将文本分割为段落
    按段落优先分割，然后按固定大小分割
    """
    # 先按双换行分段
    paragraphs = text.split('\n\n')
    
    chunks = []
    current_chunk = ""
    
    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        
        if len(current_chunk) + len(para) <= chunk_size:
            current_chunk += para + "\n\n"
        else:
            if current_chunk:
                chunks.append(current_chunk.strip())
            
            # 如果单个段落超过 chunk_size，强制分割
            if len(para) > chunk_size:
                start = 0
                while start < len(para):
                    end = start + chunk_size
                    chunks.append(para[start:end])
                    start = end - overlap
            else:
                current_chunk = para + "\n\n"
    
    if current_chunk.strip():
        chunks.append(current_chunk.strip())
    
    # 过滤掉太短的 chunks
    chunks = [c for c in chunks if len(c) > 20]
    
    return chunks