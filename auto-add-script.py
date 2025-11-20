#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量添加电影脚本
支持从多种数据源批量导入电影数据：
1. 内置电影列表
2. CSV文件导入
3. JSON文件导入
4. 手动输入列表

用法：
python auto-add-script.py --source builtin     # 使用内置列表
python auto-add-script.py --source csv --file movies.csv  # 从CSV导入
python auto-add-script.py --source json --file movies.json  # 从JSON导入
python auto-add-script.py --source manual --count 20  # 手动生成20部电影
"""

import argparse
import csv
import json
import random
import sys
from datetime import datetime
from flask import Flask
from models import db, Movie

def create_app():
    """创建Flask应用"""
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'your_custom_secret_key_123456'
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///movie_recommend.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    db.init_app(app)
    return app

# 内置电影数据（扩展版）
BUILTIN_MOVIES = [
    # 科幻类
    {"title": "星际穿越", "genre": "科幻", "tags": "科幻,冒险,太空", "description": "探索虫洞寻找新家园。", "year": 2014, "cover": "static/covers/interstellar.jpg"},
    {"title": "阿凡达", "genre": "科幻", "tags": "科幻,冒险,3D", "description": "潘多拉星球的史诗冒险。", "year": 2009, "cover": "static/covers/avatar.jpg"},
    {"title": "盗梦空间", "genre": "悬疑,科幻", "tags": "科幻,悬疑,梦境", "description": "梦境中的潜入与对抗。", "year": 2010, "cover": "static/covers/inception.jpg"},
    {"title": "黑客帝国", "genre": "科幻,动作", "tags": "科幻,动作,虚拟现实", "description": "矩阵中的真实与反抗。", "year": 1999, "cover": "static/covers/matrix.jpg"},
    {"title": "沙丘", "genre": "科幻,冒险", "tags": "科幻,史诗,沙漠", "description": "厄拉科斯的庞大史诗。", "year": 2021, "cover": "static/covers/dune.jpg"},
    {"title": "银翼杀手2049", "genre": "科幻,剧情", "tags": "科幻,赛博朋克,未来", "description": "复制人与身份之谜。", "year": 2017, "cover": "static/covers/blade_runner_2049.jpg"},
    {"title": "火星救援", "genre": "科幻,冒险", "tags": "科幻,太空,生存", "description": "独自在火星求生。", "year": 2015, "cover": "static/covers/the_martian.jpg"},
    {"title": "终结者2：审判日", "genre": "动作,科幻", "tags": "科幻,动作,机器人", "description": "T-800守护约翰·康纳。", "year": 1991, "cover": "static/covers/terminator2.jpg"},
    
    # 动作类
    {"title": "蝙蝠侠：黑暗骑士", "genre": "动作,犯罪", "tags": "动作,犯罪,超级英雄", "description": "哥谭的正义与混沌。", "year": 2008, "cover": "static/covers/dark_knight.jpg"},
    {"title": "复仇者联盟", "genre": "动作,科幻", "tags": "动作,科幻,超级英雄", "description": "超级英雄集结对抗外星威胁。", "year": 2012, "cover": "static/covers/avengers.jpg"},
    {"title": "钢铁侠", "genre": "动作,科幻", "tags": "动作,科幻,超级英雄", "description": "托尼·斯塔克的装甲英雄起源。", "year": 2008, "cover": "static/covers/iron_man.jpg"},
    {"title": "疯狂的麦克斯4：狂暴之路", "genre": "动作,冒险", "tags": "动作,冒险,末日", "description": "末日荒原的疯狂逃亡。", "year": 2015, "cover": "static/covers/mad_max_fury_road.jpg"},
    
    # 剧情类
    {"title": "肖申克的救赎", "genre": "剧情", "tags": "剧情,励志,监狱", "description": "希望与自由的赞歌。", "year": 1994, "cover": "static/covers/shawshank.jpg"},
    {"title": "阿甘正传", "genre": "剧情,爱情", "tags": "剧情,励志,人生", "description": "阿甘的一生与奇迹。", "year": 1994, "cover": "static/covers/forrest_gump.jpg"},
    {"title": "美丽人生", "genre": "剧情,爱情", "tags": "剧情,战争,父爱", "description": "笑中带泪的生命赞歌。", "year": 1997, "cover": "static/covers/life_is_beautiful.jpg"},
    {"title": "当幸福来敲门", "genre": "剧情,传记", "tags": "剧情,励志,奋斗", "description": "逆境中的父爱与坚持。", "year": 2006, "cover": "static/covers/pursuit_of_happyness.jpg"},
    {"title": "绿皮书", "genre": "剧情,传记", "tags": "剧情,种族,友谊", "description": "跨越种族的巡演之旅。", "year": 2018, "cover": "static/covers/green_book.jpg"},
    
    # 爱情类
    {"title": "泰坦尼克号", "genre": "爱情,剧情", "tags": "爱情,灾难,史诗", "description": "跨越阶级的爱情故事。", "year": 1997, "cover": "static/covers/titanic.jpg"},
    {"title": "爱乐之城", "genre": "爱情,歌舞", "tags": "爱情,音乐,梦想", "description": "追梦人的爱与抉择。", "year": 2016, "cover": "static/covers/la_la_land.jpg"},
    {"title": "大话西游之大圣娶亲", "genre": "爱情,奇幻", "tags": "爱情,喜剧,神话", "description": "至尊宝与紫霞的宿命。", "year": 1995, "cover": "static/covers/a_chinese_odyssey.jpg"},
    
    # 动画类
    {"title": "狮子王", "genre": "动画,冒险", "tags": "动画,冒险,成长", "description": "辛巴的成长与荣耀之旅。", "year": 1994, "cover": "static/covers/lion_king.jpg"},
    {"title": "千与千寻", "genre": "动画,奇幻", "tags": "动画,奇幻,成长", "description": "少女千寻的神隐世界历险。", "year": 2001, "cover": "static/covers/spirited_away.jpg"},
    {"title": "疯狂动物城", "genre": "动画,冒险", "tags": "动画,冒险,喜剧", "description": "万物共生的大城市。", "year": 2016, "cover": "static/covers/zootopia.jpg"},
    {"title": "寻梦环游记", "genre": "动画,冒险", "tags": "动画,音乐,亲情", "description": "音乐与亲情的追寻。", "year": 2017, "cover": "static/covers/coco.jpg"},
    
    # 悬疑犯罪类
    {"title": "七宗罪", "genre": "悬疑,犯罪", "tags": "悬疑,犯罪,心理", "description": "连环罪案与人性拷问。", "year": 1995, "cover": "static/covers/se7en.jpg"},
    {"title": "搏击俱乐部", "genre": "剧情,惊悚", "tags": "悬疑,心理,社会", "description": "规则一：不要谈论搏击俱乐部。", "year": 1999, "cover": "static/covers/fight_club.jpg"},
    {"title": "致命魔术", "genre": "剧情,悬疑", "tags": "悬疑,魔术,竞争", "description": "魔术师的宿命对决。", "year": 2006, "cover": "static/covers/the_prestige.jpg"},
    {"title": "无间道", "genre": "犯罪,惊悚", "tags": "犯罪,卧底,警匪", "description": "警匪之间的双面人生。", "year": 2002, "cover": "static/covers/infernal_affairs.jpg"},
    
    # 奇幻冒险类
    {"title": "指环王：王者归来", "genre": "奇幻,冒险", "tags": "奇幻,史诗,冒险", "description": "中土世界的最终之战。", "year": 2003, "cover": "static/covers/lotr_rotk.jpg"},
    {"title": "哈利·波特与魔法石", "genre": "奇幻,冒险", "tags": "奇幻,魔法,成长", "description": "魔法世界的入门之旅。", "year": 2001, "cover": "static/covers/harry_potter1.jpg"},
    {"title": "驯龙高手", "genre": "动画,冒险", "tags": "动画,冒险,龙", "description": "人与龙的羁绊。", "year": 2010, "cover": "static/covers/how_to_train_your_dragon.jpg"},
]

# 手动生成电影的数据模板
MOVIE_TEMPLATES = {
    "科幻": [
        {"title": "星际探索", "tags": "科幻,太空,冒险", "description": "人类探索宇宙的壮丽旅程。"},
        {"title": "未来都市", "tags": "科幻,未来,科技", "description": "高科技城市中的生存挑战。"},
        {"title": "时间旅行者", "tags": "科幻,时间,冒险", "description": "穿越时空的奇妙冒险。"},
    ],
    "动作": [
        {"title": "极限特工", "tags": "动作,特工,冒险", "description": "特工执行危险任务的惊险故事。"},
        {"title": "城市猎人", "tags": "动作,犯罪,都市", "description": "都市中的正义守护者。"},
    ],
    "剧情": [
        {"title": "人生旅程", "tags": "剧情,人生,成长", "description": "普通人不平凡的人生故事。"},
        {"title": "家庭纽带", "tags": "剧情,家庭,情感", "description": "家庭成员之间的情感纠葛。"},
    ],
    "爱情": [
        {"title": "遇见爱情", "tags": "爱情,浪漫,相遇", "description": "命中注定的浪漫邂逅。"},
        {"title": "时光恋人", "tags": "爱情,时光,命运", "description": "跨越时空的爱情故事。"},
    ]
}

def add_movie_batch(movies_data, skip_duplicates=True):
    """批量添加电影到数据库"""
    added_count = 0
    skipped_count = 0
    error_count = 0
    
    for movie_data in movies_data:
        try:
            # 检查必填字段
            if not movie_data.get('title'):
                print(f"⚠️ 跳过：电影标题为空")
                skipped_count += 1
                continue

            # 检查重复
            if skip_duplicates:
                existing_movie = Movie.query.filter_by(title=movie_data['title']).first()
                if existing_movie:
                    print(f"⚠️ 跳过重复：{movie_data['title']}")
                    skipped_count += 1
                    continue

            # 字段类型转换和过滤
            def safe_int(val):
                try:
                    return int(val)
                except:
                    return None
            def safe_float(val):
                try:
                    return float(val)
                except:
                    return None

            movie = Movie(
                title=movie_data.get('title', ''),
                genre=movie_data.get('genre', ''),
                tags=movie_data.get('tags', ''),
                description=movie_data.get('description', ''),
                year=safe_int(movie_data.get('year')),
                cover=movie_data.get('cover', 'static/covers/default.jpg'),
                rating=safe_float(movie_data.get('rating')),
            )

            db.session.add(movie)
            added_count += 1
            print(f"✅ 添加：{movie_data.get('title', '')}")

            # 每添加10条提交一次，避免事务过大
            if added_count % 10 == 0:
                db.session.commit()
                print(f"📊 已提交 {added_count} 部电影...")

        except Exception as e:
            error_count += 1
            print(f"❌ 添加失败：{movie_data.get('title', 'Unknown')} - {e}")
            continue
    
    # 提交剩余记录
    try:
        db.session.commit()
        print(f"🎉 批量添加完成！")
        print(f"   - 成功添加：{added_count} 部")
        print(f"   - 跳过重复：{skipped_count} 部")
        print(f"   - 添加失败：{error_count} 部")
        return added_count
    except Exception as e:
        db.session.rollback()
        print(f"❌ 提交失败：{e}")
        return 0

def import_from_csv(file_path):
    """从CSV文件导入电影数据"""
    print(f"📁 从CSV文件导入：{file_path}")
    
    try:
        with open(file_path, 'r', encoding='utf-8') as file:
            reader = csv.DictReader(file)
            movies_data = []
            
            for row in reader:
                movie_data = {
                    'title': row.get('标题') or row.get('title', ''),
                    'genre': row.get('类型') or row.get('genre', ''),
                    'tags': row.get('标签') or row.get('tags', ''),
                    'description': row.get('描述') or row.get('description', ''),
                    'year': int(row['年份']) if row.get('年份') and row['年份'].isdigit() else None,
                    'cover': row.get('封面') or row.get('cover', ''),
                    'director': row.get('导演') or row.get('director', ''),
                    'actors': row.get('主演') or row.get('actors', ''),
                    'country': row.get('国家') or row.get('country', ''),
                    'language': row.get('语言') or row.get('language', ''),
                    'duration': int(row['时长']) if row.get('时长') and row['时长'].isdigit() else None,
                    'rating': float(row['评分']) if row.get('评分') else None,
                    'rating_count': int(row['评分人数']) if row.get('评分人数') and row['评分人数'].isdigit() else None
                }
                movies_data.append(movie_data)
            
            return add_movie_batch(movies_data)
            
    except Exception as e:
        print(f"❌ CSV导入失败：{e}")
        return 0

def import_from_json(file_path):
    """从JSON文件导入电影数据"""
    print(f"📁 从JSON文件导入：{file_path}")
    
    try:
        with open(file_path, 'r', encoding='utf-8') as file:
            movies_data = json.load(file)
            if not isinstance(movies_data, list):
                print("❌ JSON文件格式错误：应为电影列表")
                return 0

            # 只保留Movie表支持的字段
            allowed_fields = {'title', 'genre', 'tags', 'description', 'year', 'cover', 'rating'}
            filtered_movies = []
            for m in movies_data:
                filtered = {k: v for k, v in m.items() if k in allowed_fields}
                filtered_movies.append(filtered)
            return add_movie_batch(filtered_movies)
    except Exception as e:
        print(f"❌ JSON导入失败：{e}")
        return 0

def generate_manual_movies(count):
    """手动生成电影数据"""
    print(f"🎬 手动生成 {count} 部电影数据")
    
    movies_data = []
    genres = list(MOVIE_TEMPLATES.keys())
    
    for i in range(count):
        genre = random.choice(genres)
        template = random.choice(MOVIE_TEMPLATES[genre])
        
        movie_data = {
            'title': f"{template['title']} {i+1}",
            'genre': genre,
            'tags': template['tags'],
            'description': template['description'],
            'year': random.randint(1990, 2024),
            'cover': 'static/covers/default.jpg'
        }
        movies_data.append(movie_data)
    
    return add_movie_batch(movies_data)

def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='批量添加电影脚本')
    parser.add_argument('--source', choices=['builtin', 'csv', 'json', 'manual'], 
                       default='builtin', help='数据源类型')
    parser.add_argument('--file', help='数据文件路径（CSV或JSON）')
    parser.add_argument('--count', type=int, default=50, help='手动生成电影数量')
    parser.add_argument('--skip-duplicates', action='store_true', default=True,
                       help='跳过重复电影（默认开启）')
    
    args = parser.parse_args()
    
    # 创建应用上下文
    app = create_app()
    
    with app.app_context():
        # 创建数据库表
        db.create_all()
        
        added_count = 0
        
        if args.source == 'builtin':
            print("🎬 使用内置电影列表")
            added_count = add_movie_batch(BUILTIN_MOVIES, args.skip_duplicates)
            
        elif args.source == 'csv':
            if not args.file:
                print("❌ 请使用 --file 参数指定CSV文件路径")
                return
            added_count = import_from_csv(args.file)
            
        elif args.source == 'json':
            if not args.file:
                print("❌ 请使用 --file 参数指定JSON文件路径")
                return
            added_count = import_from_json(args.file)
            
        elif args.source == 'manual':
            added_count = generate_manual_movies(args.count)
        
        # 显示统计信息
        total_movies = Movie.query.count()
        print(f"\n📊 数据库统计：")
        print(f"   - 当前电影总数：{total_movies}")
        print(f"   - 本次添加：{added_count} 部")
        
        if added_count > 0:
            print(f"\n✅ 批量添加完成！")
        else:
            print(f"\nℹ️ 没有添加新电影（可能都是重复数据）")

if __name__ == '__main__':
    main()
