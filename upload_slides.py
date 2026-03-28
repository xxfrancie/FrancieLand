import os
import requests
import glob

# 5001-Slides目录路径
SLIDES_DIR = '/Users/rufeixu/Documents/5001-Slides'
# 上传API端点
UPLOAD_URL = 'http://localhost:5001/api/knowledge/batch'

# 支持的文件类型
SUPPORTED_EXTENSIONS = {
    '.pdf', '.doc', '.docx', '.txt',
    '.py', '.js', '.html', '.css', '.ts', '.tsx', '.jsx', '.json', '.xml',
    '.java', '.c', '.cpp', '.cs', '.go', '.rust', '.php', '.rb', '.swift', '.kt',
    '.md', '.markdown', '.yml', '.yaml', '.ini', '.conf', '.log'
}

def get_files_to_upload():
    """获取所有支持的文件"""
    files = []
    for ext in SUPPORTED_EXTENSIONS:
        files.extend(glob.glob(os.path.join(SLIDES_DIR, f'*{ext}')))
    return files

def upload_files(files):
    """批量上传文件（分批处理）"""
    if not files:
        print("没有找到支持的文件")
        return
    
    print(f"找到 {len(files)} 个文件，准备上传...")
    
    # 分批上传，每批2个文件
    batch_size = 2
    total_success = 0
    total_files = len(files)
    
    for i in range(0, total_files, batch_size):
        batch_files = files[i:i+batch_size]
        print(f"\n正在上传第 {i//batch_size + 1} 批，共 {len(batch_files)} 个文件...")
        
        # 准备文件数据
        files_data = []
        for file_path in batch_files:
            filename = os.path.basename(file_path)
            files_data.append(('files', (filename, open(file_path, 'rb'), 'application/octet-stream')))
        
        try:
            # 发送请求
            response = requests.post(UPLOAD_URL, files=files_data, timeout=300)
            
            # 处理响应
            if response.status_code == 200:
                data = response.json()
                if data.get('success'):
                    results = data.get('results', [])
                    success_count = sum(1 for r in results if r.get('success'))
                    total_success += success_count
                    print(f"批处理完成！成功: {success_count}/{len(results)}")
                    
                    # 打印失败的文件
                    failed = [r for r in results if not r.get('success')]
                    if failed:
                        print("以下文件上传失败:")
                        for f in failed:
                            print(f"- {f.get('filename')}: {f.get('error')}")
                else:
                    print(f"上传失败: {data.get('error')}")
            else:
                print(f"请求失败: {response.status_code}")
                print(response.text)
        except Exception as e:
            print(f"上传出错: {str(e)}")
        finally:
            # 关闭文件
            for _, (_, file_obj, _) in files_data:
                file_obj.close()
    
    print(f"\n全部上传完成！成功: {total_success}/{total_files}")

def main():
    """主函数"""
    print("开始上传5001-Slides到知识库...")
    
    # 获取文件
    files = get_files_to_upload()
    
    # 上传文件
    upload_files(files)
    
    print("上传任务完成！")

if __name__ == '__main__':
    main()