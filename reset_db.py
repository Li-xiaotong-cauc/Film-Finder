# reset_db.py
from app import app, db
from models import Movie

with app.app_context():
    # 删除movie表中的所有记录
    Movie.query.delete()
    db.session.commit()
    print("电影库内容已清空完成！")
    db.drop_all()
    db.create_all()
    print("数据库重置完成！")