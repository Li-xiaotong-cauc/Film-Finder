import os
import glob

# 要删除的数据库文件列表
db_files = [
    'users.db',
    'movies.db',
    'movie_recommend.db',
    'users.db-journal',
    'movies.db-journal'
]

print("正在清理旧的数据库文件...")

deleted_count = 0
for db_file in db_files:
    if os.path.exists(db_file):
        try:
            os.remove(db_file)
            print(f"✓ 已删除: {db_file}")
            deleted_count += 1
        except Exception as e:
            print(f"✗ 删除失败 {db_file}: {e}")
    else:
        print(f"- 文件不存在: {db_file}")

print(f"\n清理完成！共删除了 {deleted_count} 个文件")
print("现在可以运行 app.py 启动新版本了")