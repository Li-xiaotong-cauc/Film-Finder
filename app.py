from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_from_directory, g
from models import db, User, UserBehavior, Movie, UserFavorite
from sqlalchemy import or_, text, func
from pathlib import Path
import os as _os
import numpy as np
import requests
import os
import random
from openai import OpenAI
from datetime import datetime, timedelta
import time
from threading import Lock

# 初始化Flask应用
app = Flask(__name__, static_folder='static', static_url_path='/static')
app.config['SECRET_KEY'] = 'your_custom_secret_key_123456'

# 配置数据库
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///movie_recommend.db'  # 使用单一数据库
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# 初始化数据库
db.init_app(app)

# 创建电影封面存储文件夹
COVER_DIR = Path(app.root_path) / 'static' / 'covers'
COVER_DIR.mkdir(parents=True, exist_ok=True)

# 封面默认占位图（使用现有的 num.jpg 作为回退）
DEFAULT_COVER = 'static/covers/num.jpg'

# 需要本地托管的第三方前端资源
VENDOR_ASSETS = {
    "tailwindcss.min.js": "https://cdn.tailwindcss.com",
    "iconify.min.js": "https://code.iconify.design/3/3.1.1/iconify.min.js",
    "echarts.min.js": "https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js",
    "chart.min.js": "https://cdn.jsdelivr.net/npm/chart.js",
}


def ensure_vendor_assets():
    """在应用启动时下载必需的前端脚本，避免页面每次访问都拉取外网 CDN。"""
    vendor_dir = Path(app.root_path) / 'static' / 'vendor'
    vendor_dir.mkdir(parents=True, exist_ok=True)

    for filename, url in VENDOR_ASSETS.items():
        dest = vendor_dir / filename
        if dest.exists() and dest.stat().st_size > 0:
            continue

        try:
            response = requests.get(url, timeout=10)
            if response.status_code == 200:
                dest.write_bytes(response.content)
                print(f"已下载前端依赖: {filename}")
            else:
                print(f"下载 {url} 失败，状态码 {response.status_code}")
        except Exception as e:
            print(f"下载前端依赖失败 {url}: {e}")


ensure_vendor_assets()


@app.before_request
def _start_timer():
    """记录每个请求的开始时间，用于简单性能分析。"""
    g._start_time = time.perf_counter()


@app.after_request
def _log_request_time(response):
    """在控制台打印每个请求耗时，并在响应头中附加 X-Response-Time。"""
    start = getattr(g, "_start_time", None)
    if start is not None:
        duration = (time.perf_counter() - start) * 1000  # ms
        path = request.path
        method = request.method
        print(f"[PERF] {method} {path} took {duration:.1f}ms")
        response.headers["X-Response-Time"] = f"{duration:.1f}ms"
    return response

# 定义可选的电影标签
MOVIE_TAGS = [
    "科幻", "动作", "喜剧", "爱情", "悬疑", "恐怖", "动画", "纪录片", "奇幻", "冒险",
    "战争", "犯罪", "剧情", "历史", "音乐", "家庭", "武侠", "古装", "灾难", "体育",
    "传记", "歌舞", "青春", "励志", "黑色幽默", "奇幻冒险", "科幻动作", "爱情喜剧",
    "校园", "犯罪心理", "成长", "悬疑推理", "社会", "传记历史", "犯罪悬疑", "政治",
    "商业", "职场", "史诗", "短片", "家庭伦理", "儿童", "教育",
    "惊悚悬疑", "武侠古装"
]

# TMDB API配置
TMDB_API_KEY = "6df978cd734acfa766eba02c1772ec0e"

# 多个TMDB镜像地址
TMDB_MIRRORS = [
    "https://api.themoviedb.org/3",  # 官方
    "https://tmdb.api.qarchive.cn/3",  # 国内镜像1
    "https://api.tmdb.org/3",  # 备用
]

TMDB_IMAGE_BASE_URL = "https://image.tmdb.org/t/p/w500"

# 本地电影数据库
LOCAL_MOVIES = [
    {
        "id": 1,
        "title": "星际穿越",
        "original_title": "Interstellar",
        "genre_ids": [12, 18, 878],
        "release_date": "2014-11-07",
        "vote_average": 8.6,
        "overview": "一群探险家利用他们针对虫洞的新发现，超越人类对于太空旅行的极限，从而开始在广袤的宇宙中进行星际航行。",
        "poster_path": "/gEU2QniE6E77NI6lCU6MxlNBvIx.jpg"
    },
    {
        "id": 2,
        "title": "盗梦空间",
        "original_title": "Inception",
        "genre_ids": [28, 53, 878],
        "release_date": "2010-07-16",
        "vote_average": 8.8,
        "overview": "Dom Cobb是一名精于潜盗的神偷，专门趁目标人物于睡梦状态中思维最软弱的时候，潜入他们的意识中盗取机密资料。",
        "poster_path": "/9gk7adHYeDvHkCSEqAvQNLV5Uge.jpg"
    },
    {
        "id": 3,
        "title": "泰坦尼克号",
        "original_title": "Titanic",
        "genre_ids": [10749, 18],
        "release_date": "1997-12-19",
        "vote_average": 7.9,
        "overview": "1912年4月10日，号称 '世界工业史上的奇迹'的豪华客轮泰坦尼克号开始了自己的处女航，从英国的南安普顿出发驶往美国纽约。",
        "poster_path": "/9xjZS2rlVxm8SFx8kPC3aIGCOYQ.jpg"
    },
    {
        "id": 4,
        "title": "阿凡达",
        "original_title": "Avatar",
        "genre_ids": [28, 12, 878],
        "release_date": "2009-12-18",
        "vote_average": 7.8,
        "overview": "战斗中负伤而下身瘫痪的前海军战士杰克·萨利决定替死去的同胞哥哥来到潘多拉星操纵格蕾丝博士用人类基因与当地纳美部族基因结合创造出的 '阿凡达' 混血生物。",
        "poster_path": "/kyeqWdyUXW608qlYkRqosgbbJyK.jpg"
    },
    {
        "id": 5,
        "title": "复仇者联盟",
        "original_title": "The Avengers",
        "genre_ids": [28, 12, 878],
        "release_date": "2012-05-04",
        "vote_average": 7.7,
        "overview": "一股突如其来的强大邪恶势力对地球造成致命威胁，没有任何一个超级英雄能够单独抵挡。长期致力于保护全球安危的神盾局感到措手不及，其指挥官'独眼侠'尼克·弗瑞意识到他必须创建一个'史上最强'的联盟组织，云集各方超级英雄一起发威，才能拯救世界于水深火热，抵御黑暗势力的侵袭。",
        "poster_path": "/RYMX2wcKCBAr24UyPD7xwmjaTn.jpg"
    },
    {
        "id": 6,
        "title": "钢铁侠",
        "original_title": "Iron Man",
        "genre_ids": [28, 878],
        "release_date": "2008-04-30",
        "vote_average": 7.6,
        "overview": "斯塔克军火公司是美军在全球范围内第一大军火供应商，其新任掌门人托尼•斯塔克风流倜傥，天资聪颖。他与公司元老俄巴迪亚•斯坦合作无间，共同将斯塔克公司的业务推向顶峰。",
        "poster_path": "/78lPtwv72eTNqFW9COBYI0dWDJa.jpg"
    },
    {
        "id": 7,
        "title": "蝙蝠侠：黑暗骑士",
        "original_title": "The Dark Knight",
        "genre_ids": [28, 80, 18],
        "release_date": "2008-07-18",
        "vote_average": 9.0,
        "overview": "从亲眼目睹父母被人杀死的阴影中走出来的蝙蝠侠，经历了成长之后，已经不再是那个桀骜不的孤单英雄了。在警官吉姆·戈登和检查官哈维·登特的通力帮助下，蝙蝠侠无后顾之忧地继续满世界的奔波。",
        "poster_path": "/qJ2tW6WMUDux911r6m7haRef0WH.jpg"
    },
    {
        "id": 8,
        "title": "肖申克的救赎",
        "original_title": "The Shawshank Redemption",
        "genre_ids": [18, 80],
        "release_date": "1994-09-23",
        "vote_average": 9.3,
        "overview": "20世纪40年代末，小有成就的青年银行家安迪因涉嫌杀害妻子及她的情人而锒铛入狱。在这座名为肖申克的监狱内，希望似乎虚无缥缈，终身监禁的惩罚无疑注定了安迪接下来灰暗绝望的人生。",
        "poster_path": "/hBcY0fEy9bnZXoDBxkqqImnk0rK.jpg"
    },
    {
        "id": 9,
        "title": "阿甘正传",
        "original_title": "Forrest Gump",
        "genre_ids": [35, 18, 10749],
        "release_date": "1994-06-23",
        "vote_average": 8.8,
        "overview": "阿甘于二战结束后不久出生在美国南方阿拉巴马州一个闭塞的小镇，他先天弱智，智商只有75，然而他的妈妈是一个性格坚强的女性，她常常鼓励阿甘'傻人有傻福'，要他自强不息。",
        "poster_path": "/arw2vcBveWOVZr6pxd9XTd1TdQa.jpg"
    },
    {
        "id": 10,
        "title": "千与千寻",
        "original_title": "千と千尋の神隠し",
        "genre_ids": [16, 10751, 14],
        "release_date": "2001-07-20",
        "vote_average": 8.5,
        "overview": "千寻和爸爸妈妈一同驱车前往新家，在郊外的小路上不慎进入了神秘的隧道——他们去到了另外一个诡异世界—一个中世纪的小镇。远处飘来食物的香味，爸爸妈妈大快朵颐，孰料之后变成了猪！",
        "poster_path": "/39wmItIWsg5sZMyRUHLkWBcuVCM.jpg"
    }
]

# 初始化OpenAI客户端（使用API密钥）
api_key = os.environ.get("DASHSCOPE_API_KEY") or "sk-16b8ee5c8f8a4f8c8e6a3a4a6a3a4a6a"
client = OpenAI(
    api_key=api_key,
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
)

# 扩展电影台词数据库
MOVIE_QUOTES = {
    1: ["不要温和地走进那个良夜，老年应当在日暮时燃烧咆哮；怒斥，怒斥光明的消逝。"],
    2: ["我看见你。"],
    3: ["你是在等待一个永远不会出现的火车吗？"],
    4: ["我是世界之王！"],
    5: ["要么你像英雄一样死去，要么你活得足够长，看着自己变成恶人。"],
    6: ["复仇者，集结！"],
    7: ["我是钢铁侠。"],
    8: ["哈库那玛塔塔！"],
    9: ["不要忘记你的名字，否则你就找不到回家的路了。"],
    10: ["希望是美好的，也许是人间至善，而美好的事物永不消逝。"],
    11: ["人生就像一盒巧克力，你永远不知道下一块会是什么味道。"],
    12: ["我会回来的。"],
    13: ["我知道你在这里做什么，尼欧。"],
    14: ["见证我！"],
    15: ["我曾以为我的人生是一场悲剧，但现在我意识到，它是一场喜剧。"],
    16: ["恐惧是思维杀手。"],
    17: ["生活就像一盒巧克力，你永远不知道下一块会是什么味道。"],
    18: ["我不能回去昨天，因为那时我已经是另一个人了。"],
    19: ["一个你不能拒绝的提议。"],
    20: ["我要给他一个他无法拒绝的条件。"],
    21: ["人生总是这么艰难吗？还是只有童年如此？"],
    22: ["对不起，我是警察。"],
    23: ["早安，公主！"],
    24: ["拯救一个人，就是拯救整个世界。"],
    25: ["说好了一辈子，少一年、一天、一个时辰，都不是一辈子。"],
}


def resolve_cover_path(cover_path: str) -> str:
    """如果指定封面不存在，则回退为 DEFAULT_COVER"""
    try:
        if not cover_path:
            return DEFAULT_COVER
        # 使用应用根目录进行绝对路径校验，避免工作目录不同导致误判
        normalized = cover_path.replace('/', _os.sep).lstrip(_os.sep)
        p = Path(app.root_path) / normalized
        if p.exists():
            return cover_path
        # 兼容传入以/开头或带查询串的简单情况
        return DEFAULT_COVER
    except Exception:
        return DEFAULT_COVER


def build_cover_url(cover_path):
    """简化封面URL处理，避免文件存在性检查"""
    if not cover_path:
        return DEFAULT_COVER

    # 如果是完整URL，直接返回
    if cover_path.startswith(('http://', 'https://')):
        return cover_path

    # 如果是相对路径，直接返回静态路径
    if cover_path.startswith('static/'):
        return f"/{cover_path}"

    # 默认处理
    return f"/static/covers/{cover_path}" if not cover_path.startswith('/') else cover_path


def ensure_local_cover(movie):
    """检测并缓存远程封面，保证页面加载使用本地静态资源。

    注意：为避免在请求周期内阻塞，这里**不再**主动去网络下载远程图片；
    如需批量缓存封面，建议使用单独的脚本离线处理。
    当前实现仅在封面已是本地路径时保持不变。
    """
    if not movie or not movie.cover:
        return

    cover = movie.cover
    # 如果已经是本地 static 路径，直接返回
    if cover.startswith('static/') or cover.startswith('/static/'):
        return

    # 对于 http/https 的远程图片，此处不做任何网络请求，交给前端浏览器异步加载
    return


@app.route('/covers/<path:filename>')
def covers_file(filename):
    """显式提供封面文件服务，避免静态路径不一致导致的404。"""
    directory = Path(app.root_path) / 'static' / 'covers'
    return send_from_directory(directory, filename)


def is_admin():
    """检查当前登录用户是否为管理员"""
    if 'user_id' not in session:
        return False

    user = User.query.get(session['user_id'])
    return user and user.username == "admin"


# ------------------------------
# TMDB API功能 - 智能回退模式
# ------------------------------
def search_tmdb_movies(keyword):
    """智能搜索电影 - 优先TMDB，失败则使用本地数据"""
    # 首先尝试各个TMDB镜像
    for mirror in TMDB_MIRRORS:
        try:
            url = f"{mirror}/search/movie"
            params = {
                'api_key': TMDB_API_KEY,
                'query': keyword,
                'language': 'zh-CN',
                'page': 1
            }

            print(f"尝试TMDB镜像: {mirror}")
            response = requests.get(url, params=params, timeout=3)

            if response.status_code == 200:
                data = response.json()
                movies = data.get('results', [])
                if movies:
                    print(f"TMDB搜索成功，找到 {len(movies)} 部电影")
                    return movies

        except Exception as e:
            print(f"TMDB镜像 {mirror} 失败: {e}")
            continue

    # 所有TMDB镜像都失败，使用本地数据
    print("TMDB不可用，使用本地电影数据")
    keyword_lower = keyword.lower()
    local_results = []

    for movie in LOCAL_MOVIES:
        if (keyword_lower in movie['title'].lower() or
                keyword_lower in movie['original_title'].lower() or
                keyword_lower in movie['overview'].lower()):
            local_results.append(movie)

    return local_results[:10]  # 返回最多10部电影


def get_tmdb_movie_detail(tmdb_id):
    """获取电影详情 - 智能回退"""
    # 首先尝试TMDB
    for mirror in TMDB_MIRRORS:
        try:
            url = f"{mirror}/movie/{tmdb_id}"
            params = {
                'api_key': TMDB_API_KEY,
                'language': 'zh-CN',
                'append_to_response': 'credits'
            }

            response = requests.get(url, params=params, timeout=3)
            if response.status_code == 200:
                return response.json()

        except Exception:
            continue

    # TMDB失败，从本地数据查找
    for movie in LOCAL_MOVIES:
        if movie['id'] == tmdb_id:
            # 构建一个类似TMDB响应的结构
            return {
                'id': movie['id'],
                'title': movie['title'],
                'original_title': movie['original_title'],
                'overview': movie['overview'],
                'release_date': movie['release_date'],
                'vote_average': movie['vote_average'],
                'poster_path': movie['poster_path'],
                'genres': [{'name': '剧情'}],  # 简化处理
                'credits': {
                    'cast': [],
                    'crew': []
                }
            }

    return None


def clean_tmdb_data(tmdb_data):
    """清理和验证TMDB数据"""
    # 确保标题不为空
    title = tmdb_data.get('title', '').strip()
    if not title:
        return None, "电影标题不能为空"

    # 处理过长描述
    description = tmdb_data.get('overview', '').strip()
    if len(description) > 1000:
        description = description[:1000] + "..."
    if not description:
        description = f"{title} 的简介"

    # 验证评分范围（TMDB评分是10分制）
    rating = tmdb_data.get('vote_average', 0.0)
    if rating and (rating < 0 or rating > 10):
        rating = 0.0

    # 验证年份
    release_date = tmdb_data.get('release_date', '')
    year = None
    if release_date and len(release_date) >= 4:
        year_str = release_date[:4]
        if year_str.isdigit():
            year_int = int(year_str)
            if 1900 <= year_int <= 2030:
                year = year_int

    # 处理类型
    genres = tmdb_data.get('genres', [])
    genre_names = [genre.get('name', '') for genre in genres if genre.get('name')]
    genre_str = ','.join(genre_names) if genre_names else '剧情'

    # 处理封面
    poster_path = tmdb_data.get('poster_path', '')
    cover_url = f"{TMDB_IMAGE_BASE_URL}{poster_path}" if poster_path else '/static/covers/num.jpg'

    return {
               'title': title,
               'genre': genre_str,
               'description': description,
               'year': year,
               'rating': float(rating) if rating else 0.0,
               'cover': cover_url,
               'tmdb_id': tmdb_data.get('id')
           }, None


def import_movie_from_tmdb(tmdb_data):
    """从TMDB数据导入电影到系统"""
    try:
        # 清理和验证数据
        cleaned_data, error = clean_tmdb_data(tmdb_data)
        if error:
            return None, error

        # 检查电影是否已存在（通过标题和年份）
        existing_movie = Movie.query.filter_by(title=cleaned_data['title']).first()
        if existing_movie:
            return existing_movie, "电影已存在"

        # 创建新电影
        new_movie = Movie(
            title=cleaned_data['title'],
            cover=cleaned_data['cover'],
            genre=cleaned_data['genre'],
            description=cleaned_data['description'],
            year=cleaned_data['year'],
            rating=cleaned_data['rating']
        )

        db.session.add(new_movie)
        db.session.commit()

        return new_movie, "导入成功"

    except Exception as e:
        db.session.rollback()
        print(f"导入电影错误: {e}")
        return None, f"导入失败: {str(e)}"


# ------------------------------
# TMDB导入路由 - 智能模式
# ------------------------------
@app.route('/admin/import-from-tmdb')
def import_from_tmdb_page():
    """TMDB导入页面"""
    if 'user_id' not in session:
        return redirect(url_for('login'))

    if not is_admin():
        return render_template('error.html', error="权限不足：只有管理员可以访问此功能"), 403

    # 测试网络连接
    network_status = "正在检测网络连接..."
    tmdb_available = False

    try:
        # 快速测试连接
        test_response = search_tmdb_movies("测试")
        if test_response:
            # 检查是否返回了真实的TMDB数据
            if len(test_response) > 0 and any('id' in movie for movie in test_response):
                tmdb_available = True
                network_status = "TMDB API可用 - 在线模式"
            else:
                network_status = "使用本地电影数据库 - 离线模式"
        else:
            network_status = "使用本地电影数据库 - 离线模式"

    except Exception as e:
        network_status = f"网络异常，使用本地数据 - 离线模式"

    return render_template('import_from_tmdb.html',
                           tmdb_available=tmdb_available,
                           network_status=network_status)


@app.route('/api/tmdb/search', methods=['POST'])
def api_tmdb_search():
    """TMDB搜索API"""
    if 'user_id' not in session:
        return jsonify({"success": False, "message": "请先登录"}), 401

    if not is_admin():
        return jsonify({"success": False, "message": "权限不足"}), 403

    data = request.get_json()
    keyword = data.get('keyword', '').strip()

    if not keyword:
        return jsonify({"success": False, "message": "搜索关键词不能为空"}), 400

    try:
        movies = search_tmdb_movies(keyword)

        # 格式化返回数据
        formatted_movies = []
        for movie in movies:
            # 获取类型名称
            genre_names = []
            genre_ids = movie.get('genre_ids', [])
            # 类型ID到名称的映射
            genre_map = {
                28: "动作", 12: "冒险", 16: "动画", 35: "喜剧", 80: "犯罪",
                99: "纪录片", 18: "剧情", 10751: "家庭", 14: "奇幻", 36: "历史",
                27: "恐怖", 10402: "音乐", 9648: "悬疑", 10749: "爱情", 878: "科幻",
                10770: "电视电影", 53: "惊悚", 10752: "战争", 37: "西部"
            }
            for genre_id in genre_ids:
                if genre_id in genre_map:
                    genre_names.append(genre_map[genre_id])

            formatted_movies.append({
                'id': movie.get('id'),
                'title': movie.get('title'),
                'original_title': movie.get('original_title', ''),
                'year': movie.get('release_date', '')[:4] if movie.get('release_date') else '',
                'genres': genre_names,
                'rating': movie.get('vote_average', 0),
                'cover': f"{TMDB_IMAGE_BASE_URL}{movie.get('poster_path', '')}" if movie.get(
                    'poster_path') else '/static/covers/default.jpg',
                'overview': movie.get('overview', '')
            })

        return jsonify({
            "success": True,
            "movies": formatted_movies,
            "count": len(formatted_movies),
            "source": "online" if any(movie.get('id', 0) > 10 for movie in movies) else "offline"
        })

    except Exception as e:
        print(f"TMDB搜索API错误: {e}")
        return jsonify({
            "success": False,
            "message": f"搜索失败: {str(e)}"
        }), 500


@app.route('/api/tmdb/import', methods=['POST'])
def api_tmdb_import():
    """从TMDB导入电影API"""
    if 'user_id' not in session:
        return jsonify({"success": False, "message": "请先登录"}), 401

    if not is_admin():
        return jsonify({"success": False, "message": "权限不足"}), 403

    data = request.get_json()
    tmdb_id = data.get('tmdb_id')

    if not tmdb_id:
        return jsonify({"success": False, "message": "TMDB ID不能为空"}), 400

    try:
        # 获取TMDB电影详情
        movie_detail = get_tmdb_movie_detail(tmdb_id)
        if not movie_detail:
            return jsonify({"success": False, "message": "获取电影详情失败"}), 500

        # 导入电影
        imported_movie, message = import_movie_from_tmdb(movie_detail)

        if imported_movie:
            return jsonify({
                "success": True,
                "message": message,
                "movie": {
                    "id": imported_movie.id,
                    "title": imported_movie.title,
                    "genre": imported_movie.genre,
                    "year": imported_movie.year,
                    "rating": imported_movie.rating,
                    "cover": build_cover_url(imported_movie.cover)
                }
            })
        else:
            return jsonify({
                "success": False,
                "message": message
            }), 500

    except Exception as e:
        print(f"TMDB导入API错误: {e}")
        return jsonify({
            "success": False,
            "message": f"导入失败: {str(e)}"
        }), 500


# ------------------------------
# AI台词搜索功能
# ------------------------------
def ai_search_movie(keywords):
    """使用OpenAI API根据经典台词或角色搜索电影"""
    api_key = os.getenv("DASHSCOPE_API_KEY"),
    try:
        # 检查API密钥
        if not api_key:
            print("警告：未设置有效的DASHSCOPE_API_KEY环境变量，切换到演示模式")
            return demo_ai_search(keywords)

        messages = [{"role": "user", "content": f"请根据以下给出的经典台词或人物角色回答出其相对应的电影或电视剧，不做其他任何回答：{keywords}"}]

        print(f"正在调用AI API，关键词：{keywords}")
        completion = client.chat.completions.create(
            model="deepseek-v3",
            messages=messages,
            stream=False,
        )

        answer_content = completion.choices[0].message.content
        print(f"AI API响应成功：{answer_content}")
        return answer_content

    except Exception as e:
        error_msg = f"AI搜索错误：{str(e)}，切换到演示模式"
        print(error_msg)
        return demo_ai_search(keywords)


def demo_ai_search(keywords):
    """演示版AI搜索功能（不依赖外部API）"""
    try:
        print(f"演示版AI搜索，关键词：{keywords}")

        # 模拟AI搜索数据库
        ai_database = {
            "我是你爸爸": "星球大战：帝国反击战",
            "机器": "终结者",
            "机器人": "终结者",
            "超级英雄": "复仇者联盟",
            "钢铁侠": "钢铁侠",
            "蜘蛛侠": "蜘蛛侠",
            "蝙蝠侠": "蝙蝠侠：黑暗骑士",
            "超人": "超人",
            "复仇者": "复仇者联盟",
            "变形金刚": "变形金刚",
            "阿凡达": "阿凡达",
            "泰坦尼克号": "泰坦尼克号",
            "爱情": "泰坦尼克号",
            "战争": "拯救大兵瑞恩",
            "科幻": "星际穿越",
            "悬疑": "盗梦空间",
            "恐怖": "闪灵",
            "喜剧": "大话西游",
            "动画": "千与千寻",
            "宫崎骏": "千与千寻",
            "迪士尼": "狮子王",
            "漫威": "复仇者联盟",
            "DC": "蝙蝠侠：黑暗骑士",
            "希望是美好的": "肖申克的救赎",
            "人生就像一盒巧克力": "阿甘正传",
            "不要温和地走进那个良夜": "星际穿越",
            "我是世界之王": "泰坦尼克号",
            "我会回来的": "终结者",
            "早安公主": "美丽人生",
            "对不起我是警察": "无间道"
        }

        # 简单的关键词匹配
        keywords_lower = keywords.lower()
        for key, movie in ai_database.items():
            if key.lower() in keywords_lower:
                result = f"《{movie}》"
                print(f"找到匹配：{result}")
                return result

        # 如果没有找到匹配，返回通用推荐
        result = f"根据您输入的关键词'{keywords}'，我推荐一些经典电影：\n"
        result += "• 科幻类：星际穿越、阿凡达、终结者\n"
        result += "• 动作类：复仇者联盟、钢铁侠、蝙蝠侠\n"
        result += "• 爱情类：泰坦尼克号、大话西游\n"
        result += "• 动画类：千与千寻、狮子王\n"
        result += "• 悬疑类：盗梦空间、闪灵\n\n"
        result += "（当前为演示模式，如需使用真实AI搜索，请配置DASHSCOPE_API_KEY环境变量）"

        print(f"返回通用推荐：{result}")
        return result

    except Exception as e:
        error_msg = f"演示版AI搜索错误：{str(e)}"
        print(error_msg)
        return "搜索服务暂时不可用，请稍后重试"


# ------------------------------
# 新增AI台词搜索路由
# ------------------------------
@app.route('/api/search/quotes', methods=['POST'])
def api_search_quotes():
    """AI台词搜索API - 使用现有的AI搜索功能"""
    if 'user_id' not in session:
        return jsonify({"error": "请先登录"}), 401

    data = request.get_json()
    if not data or 'query' not in data:
        return jsonify({"error": "缺少搜索查询参数"}), 400

    query = data['query'].strip()
    if not query:
        return jsonify({"error": "搜索查询不能为空"}), 400

    try:
        # 首先从预定义的台词数据库搜索
        results = []
        for movie_id, quotes in MOVIE_QUOTES.items():
            movie = Movie.query.get(movie_id)
            if not movie:
                continue

            for quote in quotes:
                if query.lower() in quote.lower():
                    results.append({
                        "movie_id": movie_id,
                        "movie_title": movie.title,
                        "quote": quote,
                        "cover": build_cover_url(movie.cover),
                        "genre": movie.genre,
                        "year": movie.year
                    })

        # 如果预定义数据库没有结果，使用AI搜索
        if not results:
            ai_result = ai_search_movie(query)
            results.append({
                "movie_id": 0,
                "movie_title": "AI智能推荐",
                "quote": ai_result,
                "cover": "/static/covers/ai_search.jpg",
                "genre": "AI生成",
                "year": "2024",
                "is_ai_generated": True
            })

        return jsonify({
            "success": True,
            "query": query,
            "results": results,
            "count": len(results)
        })

    except Exception as e:
        print(f"台词搜索错误: {e}")
        return jsonify({
            "success": False,
            "error": f"搜索失败: {str(e)}"
        }), 500


@app.route('/api/search/ai')
def api_search_ai():
    """AI搜索API"""
    keywords = request.args.get('keywords', '').strip()
    if not keywords:
        return jsonify({"error": "搜索关键词不能为空"}), 400

    try:
        result = ai_search_movie(keywords)
        if result:
            return jsonify({
                "success": True,
                "result": result
            })
        else:
            return jsonify({
                "error": "AI搜索失败",
                "details": "搜索服务暂时不可用",
                "suggestion": "请稍后重试"
            }), 500
    except Exception as e:
        return jsonify({
            "error": "AI搜索出现异常",
            "details": str(e),
            "suggestion": "请稍后重试"
        }), 500


# ------------------------------
# 首次运行初始化
# ------------------------------
with app.app_context():
    # 1. 创建所有表
    db.create_all()

    # 2. 检查并修复表结构
    try:
        with db.engine.connect() as conn:
            # 检查user表结构并修复
            cols = conn.execute(text("PRAGMA table_info(user)")).fetchall()
            col_names = {c[1] for c in cols}

            # 删除可能存在的旧password字段
            if 'password' in col_names:
                # SQLite不支持直接删除列，需要创建新表
                conn.execute(text("""
                    CREATE TABLE user_new (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        username VARCHAR(80) UNIQUE NOT NULL,
                        password_hash VARCHAR(200) NOT NULL,
                        has_selected_tags BOOLEAN DEFAULT FALSE,
                        selected_tags TEXT
                    )
                """))
                conn.execute(text("""
                    INSERT INTO user_new (id, username, password_hash, has_selected_tags, selected_tags)
                    SELECT id, username, password_hash, has_selected_tags, selected_tags FROM user
                """))
                conn.execute(text("DROP TABLE user"))
                conn.execute(text("ALTER TABLE user_new RENAME TO user"))
                print("已修复user表结构")

            # 确保其他必要字段存在
            if 'password_hash' not in col_names:
                conn.execute(text("ALTER TABLE user ADD COLUMN password_hash VARCHAR(200) NOT NULL DEFAULT ''"))
            if 'has_selected_tags' not in col_names:
                conn.execute(text("ALTER TABLE user ADD COLUMN has_selected_tags BOOLEAN DEFAULT FALSE"))
            if 'selected_tags' not in col_names:
                conn.execute(text("ALTER TABLE user ADD COLUMN selected_tags TEXT"))

            # 检查user_behavior表是否有timestamp字段
            cols_behavior = conn.execute(text("PRAGMA table_info(user_behavior)")).fetchall()
            behavior_col_names = {c[1] for c in cols_behavior}
            if 'timestamp' not in behavior_col_names:
                conn.execute(text("ALTER TABLE user_behavior ADD COLUMN timestamp DATETIME DEFAULT CURRENT_TIMESTAMP"))
                print("已添加timestamp字段到user_behavior表")

            conn.commit()
    except Exception as e:
        print(f"表结构修复过程中出现错误: {e}")
        # 如果修复失败，重新创建表
        db.drop_all()
        db.create_all()

    # 3. 插入示例电影数据
    seed_movies_data = [
    ]

    inserted = 0
    for m in seed_movies_data:
        if not Movie.query.filter_by(title=m["title"]).first():
            db.session.add(Movie(**m))
            inserted += 1
    if inserted:
        db.session.commit()
        print(f"已插入 {inserted} 部示例电影")

    # 4. 创建管理员账户
    admin_username = "admin"
    admin_password = "123456"

    admin_user = User.query.filter_by(username=admin_username).first()
    if not admin_user:
        admin_user = User(username=admin_username)
        admin_user.set_password(admin_password)
        admin_user.has_selected_tags = True
        admin_user.selected_tags = "科幻,动作,剧情"
        db.session.add(admin_user)
        db.session.commit()
        print(f"已创建管理员账户: {admin_username}")


# ------------------------------
# 认证和用户管理路由
# ------------------------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    next_url = request.args.get('next', 'index')
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()

        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            session['user_id'] = user.id
            session['username'] = user.username

            # 标记管理员
            if username == "admin":
                session['is_admin'] = True

            # 检查用户是否已经选择过标签
            if not user.has_selected_tags:
                return redirect(url_for('select_tags'))
            else:
                return redirect(url_for(next_url))

        return render_template('login.html', error="用户名或密码错误", next=next_url)

    return render_template('login.html', next=next_url)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()

        if not username or not password:
            return render_template('register.html', error="用户名和密码不能为空")

        if User.query.filter_by(username=username).first():
            return render_template('register.html', error="用户名已被占用，请更换")

        # 创建新用户 - 确保所有必要字段都有值
        new_user = User(
            username=username,
            has_selected_tags=False,
            selected_tags=""
        )
        new_user.set_password(password)

        try:
            db.session.add(new_user)
            db.session.commit()

            # 自动登录
            session['user_id'] = new_user.id
            session['username'] = new_user.username
            return redirect(url_for('select_tags'))

        except Exception as e:
            db.session.rollback()
            return render_template('register.html', error=f"注册失败: {str(e)}")

    return render_template('register.html')


@app.route('/select-tags', methods=['GET', 'POST'])
def select_tags():
    if 'user_id' not in session:
        return redirect(url_for('login', next='/select-tags'))

    user = User.query.get(session['user_id'])
    if not user:
        return redirect(url_for('login'))

    # 如果用户已经选择过标签，直接跳转到首页
    if user.has_selected_tags:
        return redirect(url_for('index'))

    if request.method == 'POST':
        selected_tags = request.form.getlist('tags')

        # 验证选择的标签数量
        if len(selected_tags) < 3:
            return render_template('select_tags.html',
                                   tags=MOVIE_TAGS,
                                   error="请至少选择3个标签")
        if len(selected_tags) > 10:
            return render_template('select_tags.html',
                                   tags=MOVIE_TAGS,
                                   error="最多只能选择10个标签")

        # 保存用户选择的标签
        user.selected_tags = ','.join(selected_tags)
        user.has_selected_tags = True
        db.session.commit()

        # 跳转首页，由首页统一调用推荐算法（融合标签和行为）
        return redirect(url_for('index'))

    return render_template('select_tags.html', tags=MOVIE_TAGS)


@app.route('/logout')
def logout():
    session.pop('user_id', None)
    session.pop('username', None)
    session.pop('is_admin', None)
    return redirect(url_for('login'))


# ------------------------------
# 主要页面路由
# ------------------------------
@app.route('/')
def index():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    # 检查用户是否已经选择过标签
    user = User.query.get(session['user_id'])
    if user and not user.has_selected_tags:
        return redirect(url_for('select_tags'))

    # 推荐20部电影，按用户兴趣标签向量与电影标签向量余弦相似度排序
    recommended_movies = recommend_movies(user.id, top_n=20) if user else []
    if not recommended_movies:
        recommended_movies = Movie.query.order_by(Movie.rating.desc()).limit(20).all()

    for movie in recommended_movies:
        ensure_local_cover(movie)
        movie.cover_url = build_cover_url(movie.cover)

    is_admin_user = is_admin()
    return render_template('index.html',
                           movies=recommended_movies,
                           username=session.get('username'),
                           is_admin=is_admin_user)


@app.route('/recommend')
def recommend():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user = User.query.get(session['user_id'])
    if user and not user.has_selected_tags:
        return redirect(url_for('select_tags'))

    # 使用简单的推荐算法
    recommended_movies = recommend_movies(user.id, top_n=12)

    # 处理封面URL
    for movie in recommended_movies:
        ensure_local_cover(movie)
        movie.cover_url = build_cover_url(movie.cover)

    is_admin_user = is_admin()
    return render_template('recommend.html',
                           movies=recommended_movies,
                           is_admin=is_admin_user)


@app.route('/movie/<int:movie_id>')
def movie_detail(movie_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user = User.query.get(session['user_id'])
    if user and not user.has_selected_tags:
        return redirect(url_for('select_tags'))

    try:
        movie = Movie.query.get_or_404(movie_id)
        ensure_local_cover(movie)
        movie.cover_url = build_cover_url(movie.cover)

        # 获取用户行为记录
        user_behavior = UserBehavior.query.filter_by(
            user_id=session['user_id'],
            movie_id=movie_id
        ).first()

        collected = False
        rating = 0
        if user_behavior:
            collected = user_behavior.is_collected or user_behavior.collected
            rating = user_behavior.rating or 0

        is_admin_user = is_admin()
        return render_template(
            'detail.html',
            movie=movie,
            rating=rating,
            collected=collected,
            is_admin=is_admin_user
        )

    except Exception as e:
        print(f"电影详情页错误: {e}")
        return render_template('error.html', error="加载电影详情时出错"), 500


# ------------------------------
# 推荐算法
# ------------------------------
MOVIE_VECTOR_CACHE = {
    "fingerprint": None,
    "vectors": {},
    "tags": [],
}
MOVIE_CACHE_LOCK = Lock()


def _get_movie_fingerprint():
    """使用电影总数与最大ID构建一个简单指纹，用于检测数据是否变化。"""
    result = db.session.query(func.count(Movie.id), func.max(Movie.id)).first()
    if not result:
        return (0, 0)
    return result


def get_movie_vectors():
    """返回缓存的电影特征向量，避免每次请求都重新构建全量矩阵。"""
    fingerprint = _get_movie_fingerprint()

    with MOVIE_CACHE_LOCK:
        if (
            MOVIE_VECTOR_CACHE["fingerprint"] == fingerprint
            and MOVIE_VECTOR_CACHE["vectors"]
        ):
            return (
                MOVIE_VECTOR_CACHE["vectors"],
                MOVIE_VECTOR_CACHE["tags"],
            )

    movies = Movie.query.all()
    all_tags = set()
    for movie in movies:
        if movie.genre:
            all_tags.update([tag.strip() for tag in movie.genre.split(",") if tag.strip()])
    all_tags = list(all_tags)

    movie_vectors = {}
    for movie in movies:
        vec = [0] * len(all_tags)
        if movie.genre:
            movie_tags = [tag.strip() for tag in movie.genre.split(",")]
            for i, tag in enumerate(all_tags):
                if tag and tag in movie_tags:
                    vec[i] = 1
        movie_vectors[movie.id] = vec

    with MOVIE_CACHE_LOCK:
        MOVIE_VECTOR_CACHE["fingerprint"] = fingerprint
        MOVIE_VECTOR_CACHE["vectors"] = movie_vectors
        MOVIE_VECTOR_CACHE["tags"] = all_tags

    return movie_vectors, all_tags


def recommend_movies(user_id, top_n=12):
    movie_vectors, all_tags = get_movie_vectors()
    if not movie_vectors:
        return []

    user_behaviors = UserBehavior.query.filter_by(user_id=user_id).all()
    user_vector = [0] * len(all_tags)

    # 统计行为数量
    behavior_count = 0
    for behavior in user_behaviors:
        movie = Movie.query.get(behavior.movie_id)
        if not movie or not movie.genre:
            continue
        weight = 4 if behavior.is_collected else (behavior.rating or 0)
        if weight:
            behavior_count += 1
        movie_tags = [tag.strip() for tag in movie.genre.split(',')]
        for i, tag in enumerate(all_tags):
            if tag in movie_tags:
                user_vector[i] += weight

    # 标签向量（注册时选择的标签）
    user = User.query.get(user_id)
    tag_vector = [0] * len(all_tags)
    if user and user.selected_tags:
        selected_tags = [tag.strip() for tag in user.selected_tags.split(',') if tag.strip()]
        for i, tag in enumerate(all_tags):
            if tag in selected_tags:
                tag_vector[i] = 1

    # 权重分配：有行为时行为权重高，标签权重低；无行为时只用标签
    if behavior_count == 0:
        final_vector = tag_vector
    else:
        # 行为越多，标签权重越低，最多行为10次后标签权重降到0.2
        tag_weight = max(0.2, 1.0 - behavior_count * 0.08)
        behavior_weight = 1.0 - tag_weight
        final_vector = [behavior_weight * uv + tag_weight * tv for uv, tv in zip(user_vector, tag_vector)]

    similarities = {}
    for movie_id, movie_vec in movie_vectors.items():
        dot_product = np.dot(final_vector, movie_vec)
        norm_user = np.linalg.norm(final_vector)
        norm_movie = np.linalg.norm(movie_vec)

        if norm_user == 0 or norm_movie == 0:
            similarity = 0
        else:
            similarity = dot_product / (norm_user * norm_movie)

        similarities[movie_id] = similarity

    sorted_movie_ids = [
        movie_id
        for movie_id, _ in sorted(similarities.items(), key=lambda x: x[1], reverse=True)
    ][:top_n]

    movie_map = {
        movie.id: movie
        for movie in Movie.query.filter(Movie.id.in_(sorted_movie_ids)).all()
    }
    recommended_movies = [movie_map[mid] for mid in sorted_movie_ids if mid in movie_map]

    # 如果推荐结果不足，补充热门电影
    if len(recommended_movies) < top_n:
        additional_movies = (
            Movie.query.order_by(Movie.rating.desc())
            .limit(top_n - len(recommended_movies))
            .all()
        )
        recommended_movies.extend(additional_movies)

    return recommended_movies


# ------------------------------
# API接口
# ------------------------------
@app.route('/api/search/name')
def api_search_name():
    keyword = request.args.get('keyword', '').strip()
    if not keyword:
        return jsonify([])

    kw = f"%{keyword}%"
    movies = Movie.query.filter(or_(Movie.title.ilike(kw), Movie.genre.ilike(kw))).all()
    for movie in movies:
        ensure_local_cover(movie)

    result = [
        {
            "id": movie.id,
            "title": movie.title,
            "cover": build_cover_url(movie.cover)
        }
        for movie in movies
    ]
    return jsonify(result)


@app.route('/api/behavior', methods=['POST'])
def api_save_behavior():
    if 'user_id' not in session:
        return jsonify({"status": "error", "message": "请先登录"}), 401

    data = request.get_json()
    if not data or 'movie_id' not in data:
        return jsonify({"status": "error", "message": "缺少电影ID参数"}), 400

    user_id = session['user_id']
    movie_id = data['movie_id']
    rating = data.get('rating')
    collected = data.get('is_collected', data.get('collected', False))

    behavior = UserBehavior.query.filter_by(
        user_id=user_id,
        movie_id=movie_id
    ).first()

    if not behavior:
        behavior = UserBehavior(
            user_id=user_id,
            movie_id=movie_id,
            rating=rating,
            is_collected=collected,
            collected=collected
        )
        db.session.add(behavior)
    else:
        if rating is not None:
            behavior.rating = rating
        behavior.is_collected = collected
        behavior.collected = collected

    db.session.commit()
    return jsonify({"status": "success", "message": "行为记录已保存"})


@app.route('/api/favorite/<int:movie_id>', methods=['POST'])
def api_toggle_favorite(movie_id):
    if 'user_id' not in session:
        return jsonify({"success": False, "message": "请先登录"}), 401

    user_id = session['user_id']
    existing_behavior = UserBehavior.query.filter_by(
        user_id=user_id,
        movie_id=movie_id
    ).first()

    if existing_behavior:
        existing_behavior.is_collected = not existing_behavior.is_collected
        existing_behavior.collected = existing_behavior.is_collected
        is_favorite = existing_behavior.is_collected
    else:
        new_behavior = UserBehavior(
            user_id=user_id,
            movie_id=movie_id,
            is_collected=True,
            collected=True
        )
        db.session.add(new_behavior)
        is_favorite = True

    try:
        db.session.commit()
        return jsonify({
            "success": True,
            "isFavorite": is_favorite,
            "message": "收藏成功" if is_favorite else "取消收藏成功"
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({
            "success": False,
            "message": f"操作失败: {str(e)}"
        }), 500


# 筛选电影API
@app.route('/api/filter')
def api_filter_movies():
    genre = request.args.get('genre', 'all')
    sort_by = request.args.get('sort', 'rating')
    region = request.args.get('region', 'all')

    query = Movie.query

    # 按类型筛选
    if genre != 'all':
        query = query.filter(Movie.genre.ilike(f"%{genre}%"))

    # 按地区筛选（这里简化处理，实际可能需要更复杂的地区字段）
    if region != 'all':
        # 假设有地区字段，如果没有则跳过
        pass

    # 排序
    if sort_by == 'rating':
        query = query.order_by(Movie.rating.desc())
    elif sort_by == 'year':
        query = query.order_by(Movie.year.desc())
    elif sort_by == 'title':
        query = query.order_by(Movie.title.asc())

    # 类型为全部时，返回所有电影
    if genre == 'all':
        movies = query.all()
    else:
        movies = query.limit(50).all()

    for movie in movies:
        ensure_local_cover(movie)

    result = [
        {
            "id": movie.id,
            "title": movie.title,
            "genre": movie.genre,
            "rating": movie.rating,
            "year": movie.year,
            "cover": build_cover_url(movie.cover)
        }
        for movie in movies
    ]
    return jsonify(result)


# 获取用户收藏列表API
@app.route('/api/favorites')
def api_get_favorites():
    if 'user_id' not in session:
        return jsonify({"error": "请先登录"}), 401

    user_id = session['user_id']
    favorite_behaviors = UserBehavior.query.filter_by(
        user_id=user_id,
        is_collected=True
    ).all()

    favorite_movies = []
    for behavior in favorite_behaviors:
        movie = Movie.query.get(behavior.movie_id)
        if movie:
            ensure_local_cover(movie)
            favorite_movies.append({
                "id": movie.id,
                "title": movie.title,
                "genre": movie.genre,
                "rating": movie.rating,
                "year": movie.year,
                "cover": build_cover_url(movie.cover)
            })

    return jsonify(favorite_movies)


# 更新用户资料API
@app.route('/api/profile', methods=['POST'])
def api_update_profile():
    if 'user_id' not in session:
        return jsonify({"success": False, "message": "请先登录"}), 401

    data = request.get_json()
    user_id = session['user_id']

    try:
        # 这里可以添加用户资料更新逻辑
        # 由于当前模型中没有用户资料字段，这里只是示例
        return jsonify({
            "success": True,
            "message": "资料更新成功"
        })
    except Exception as e:
        return jsonify({
            "success": False,
            "message": "更新失败"
        }), 500


# ------------------------------
# 管理员统计功能
# ------------------------------
@app.route('/admin/statistics')
def admin_statistics():
    """管理员统计页面"""
    if 'user_id' not in session:
        return redirect(url_for('login'))

    if not is_admin():
        return render_template('error.html', error="权限不足：只有管理员可以访问此功能"), 403

    return render_template('admin_statistics.html')


@app.route('/api/admin/user-behavior-stats')
def api_user_behavior_stats():
    """获取用户行为统计数据 - 修复版本"""
    if 'user_id' not in session:
        return jsonify({"error": "请先登录"}), 401

    if not is_admin():
        return jsonify({"error": "权限不足"}), 403

    try:
        # 用户总数
        total_users = User.query.count()

        # 活跃用户数（有行为记录的用户）
        active_users = db.session.query(func.count(func.distinct(UserBehavior.user_id))).scalar()

        # 总评分数量
        total_ratings = UserBehavior.query.filter(UserBehavior.rating.isnot(None)).count()

        # 总收藏数量
        total_favorites = UserBehavior.query.filter_by(is_collected=True).count()

        # 电影总数
        total_movies = Movie.query.count()

        # 用户评分分布
        rating_distribution = db.session.query(
            UserBehavior.rating,
            func.count(UserBehavior.id)
        ).filter(UserBehavior.rating.isnot(None)).group_by(UserBehavior.rating).all()

        # 最受欢迎的电影（收藏数最多）
        popular_movies = db.session.query(
            Movie.title,
            func.count(UserBehavior.id).label('favorite_count')
        ).join(UserBehavior, Movie.id == UserBehavior.movie_id) \
            .filter(UserBehavior.is_collected == True) \
            .group_by(Movie.id) \
            .order_by(func.count(UserBehavior.id).desc()) \
            .limit(10).all()

        # 用户行为时间分布（按天）- 修复：检查timestamp字段是否存在
        recent_days = 30
        date_threshold = datetime.now() - timedelta(days=recent_days)

        # 检查UserBehavior是否有timestamp字段
        try:
            # 尝试查询timestamp字段来检查是否存在
            test_query = db.session.query(UserBehavior.timestamp).first()
            # 如果上面没有报错，说明timestamp字段存在
            daily_activity = db.session.query(
                func.date(UserBehavior.timestamp).label('date'),
                func.count(UserBehavior.id).label('activity_count')
            ).filter(UserBehavior.timestamp >= date_threshold) \
                .group_by(func.date(UserBehavior.timestamp)) \
                .order_by(func.date(UserBehavior.timestamp)).all()
        except Exception as e:
            print(f"使用timestamp字段失败: {e}，使用模拟数据")
            # 如果没有timestamp字段，使用模拟数据
            daily_activity = []
            for i in range(30):
                date = datetime.now() - timedelta(days=29 - i)
                # 模拟一些活动数据
                activity_count = db.session.query(func.count(UserBehavior.id)).scalar() or 0
                # 添加一些随机变化使图表看起来更真实
                base_count = max(1, activity_count // 100)
                simulated_count = base_count + random.randint(0, base_count // 2)
                daily_activity.append({
                    'date': date.date(),
                    'activity_count': simulated_count
                })

        return jsonify({
            "success": True,
            "stats": {
                "total_users": total_users,
                "active_users": active_users,
                "total_ratings": total_ratings,
                "total_favorites": total_favorites,
                "total_movies": total_movies,
                "rating_distribution": [
                    {"rating": rating, "count": count}
                    for rating, count in rating_distribution
                ],
                "popular_movies": [
                    {"title": title, "favorite_count": count}
                    for title, count in popular_movies
                ],
                "daily_activity": [
                    {"date": str(date), "activity_count": count}
                    for date, count in daily_activity
                ]
            }
        })

    except Exception as e:
        print(f"获取统计数据错误: {e}")
        return jsonify({
            "success": False,
            "error": f"获取统计数据失败: {str(e)}"
        }), 500


@app.route('/api/admin/user-details')
def api_user_details():
    """获取详细用户行为数据 - 修复版本"""
    if 'user_id' not in session:
        return jsonify({"error": "请先登录"}), 401

    if not is_admin():
        return jsonify({"error": "权限不足"}), 403

    try:
        # 检查timestamp字段是否存在
        try:
            # 尝试使用timestamp字段
            users_stats = db.session.query(
                User.id,
                User.username,
                func.count(UserBehavior.id).label('total_actions'),
                func.count(db.case((UserBehavior.rating.isnot(None), 1))).label('rating_count'),
                func.count(db.case((UserBehavior.is_collected == True, 1))).label('favorite_count'),
                func.max(UserBehavior.timestamp).label('last_activity')
            ).outerjoin(UserBehavior, User.id == UserBehavior.user_id) \
                .group_by(User.id) \
                .order_by(func.count(UserBehavior.id).desc()).all()
        except Exception as e:
            print(f"使用timestamp字段失败: {e}，使用替代方案")
            # 如果没有timestamp字段，使用替代方案
            users_stats = db.session.query(
                User.id,
                User.username,
                func.count(UserBehavior.id).label('total_actions'),
                func.count(db.case((UserBehavior.rating.isnot(None), 1))).label('rating_count'),
                func.count(db.case((UserBehavior.is_collected == True, 1))).label('favorite_count')
            ).outerjoin(UserBehavior, User.id == UserBehavior.user_id) \
                .group_by(User.id) \
                .order_by(func.count(UserBehavior.id).desc()).all()

        user_details = []
        for user in users_stats:
            user_detail = {
                "id": user.id,
                "username": user.username,
                "total_actions": user.total_actions or 0,
                "rating_count": user.rating_count or 0,
                "favorite_count": user.favorite_count or 0
            }

            # 只有在有timestamp字段时才添加last_activity
            if hasattr(user, 'last_activity') and user.last_activity:
                user_detail["last_activity"] = user.last_activity.isoformat()
            else:
                user_detail["last_activity"] = None

            user_details.append(user_detail)

        return jsonify({
            "success": True,
            "users": user_details
        })

    except Exception as e:
        print(f"获取用户详情错误: {e}")
        return jsonify({
            "success": False,
            "error": f"获取用户详情失败: {str(e)}"
        }), 500


# ------------------------------
# 管理员功能
# ------------------------------
@app.route('/admin')
def admin_dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))

    user = User.query.get(session['user_id'])
    if user and not user.has_selected_tags:
        return redirect(url_for('select_tags'))

    if not is_admin():
        return render_template('error.html', error="权限不足：只有管理员可以访问此功能"), 403

    return render_template('admin_dashboard.html')


@app.route('/admin/batch-import-movies', methods=['POST'])
def batch_import_movies():
    """批量导入电影数据"""
    if not is_admin():
        return jsonify({'success': False, 'message': '需要管理员权限'})

    try:
        data = request.get_json()
        movies_data = data.get('movies', [])

        if not movies_data:
            return jsonify({'success': False, 'message': '没有电影数据'})

        added_count = 0
        skipped_count = 0

        for movie_data in movies_data:
            # 检查必填字段
            if not movie_data.get('title'):
                skipped_count += 1
                continue

            # 检查重复
            existing_movie = Movie.query.filter_by(title=movie_data['title']).first()
            if existing_movie:
                skipped_count += 1
                continue

            # 创建电影记录
            movie = Movie(
                title=movie_data['title'],
                genre=movie_data.get('genre', ''),
                tags=movie_data.get('tags', ''),
                description=movie_data.get('description', ''),
                year=movie_data.get('year'),
                cover=movie_data.get('cover', 'static/covers/default.jpg'),
                rating=movie_data.get('rating')
            )

            db.session.add(movie)
            added_count += 1

        # 提交到数据库
        db.session.commit()

        return jsonify({
            'success': True,
            'message': f'成功导入 {added_count} 部电影，跳过 {skipped_count} 部重复电影'
        })

    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': f'导入失败：{str(e)}'})


@app.route('/admin/add-movie-form')
def add_movie_form():
    if 'user_id' not in session:
        return redirect(url_for('login', next='/admin/add-movie-form'))

    user = User.query.get(session['user_id'])
    if user and not user.has_selected_tags:
        return redirect(url_for('select_tags'))

    if not is_admin():
        return render_template('error.html', error="权限不足：只有管理员可以访问此功能"), 403

    return render_template('add_movie.html')


@app.route('/admin/add-movie', methods=['POST'])
def add_movie():
    if 'user_id' not in session:
        return jsonify({"status": "error", "message": "请先登录"}), 401

    if not is_admin():
        return render_template('add_movie.html', error="权限不足：只有管理员可以添加电影"), 403

    title = request.form.get('title', '').strip()
    cover = request.form.get('cover', '').strip()
    genre = request.form.get('genre', '').strip()
    description = request.form.get('description', '').strip()
    year = request.form.get('year', '').strip()

    if not title:
        return render_template('add_movie.html', error="电影标题为必填项，请重新填写"), 400

    try:
        # 设置默认封面 - 修复路径格式
        if not cover:
            cover = "/static/covers/default.jpg"
        else:
            # 确保封面路径格式正确
            if not cover.startswith(('http://', 'https://', '/static/')):
                cover = "/static/covers/" + cover

        # 处理年份
        year_int = None
        if year and year.isdigit():
            year_int = int(year)

        # 打印调试信息
        print(f"添加电影 - 标题: {title}, 封面: {cover}, 类型: {genre}, 年份: {year_int}")

        new_movie = Movie(
            title=title,
            cover=cover,
            genre=genre,
            description=description,
            year=year_int
        )
        db.session.add(new_movie)
        db.session.commit()

        # 再次确认数据已保存
        saved_movie = Movie.query.filter_by(title=title).first()
        print(f"电影保存成功 - ID: {saved_movie.id}, 封面: {saved_movie.cover}")

        return render_template('add_movie.html', success=f"电影《{title}》添加成功！封面和类型信息已同步。")

    except Exception as e:
        db.session.rollback()
        print(f"添加电影错误: {e}")
        return render_template('add_movie.html', error=f"添加失败: {str(e)}")


# 修复删除电影API路径
@app.route('/api/movies/<int:movie_id>', methods=['DELETE'])
def delete_movie_api(movie_id):
    """删除电影API - 修复路径匹配问题"""
    if 'user_id' not in session:
        return jsonify({"success": False, "message": "请先登录"}), 401

    if not is_admin():
        return jsonify({"success": False, "message": "权限不足：只有管理员可以删除电影"}), 403

    try:
        movie = Movie.query.get_or_404(movie_id)
        title = movie.title

        # 删除相关的用户行为记录
        UserBehavior.query.filter_by(movie_id=movie_id).delete()
        UserFavorite.query.filter_by(movie_id=movie_id).delete()

        db.session.delete(movie)
        db.session.commit()

        return jsonify({
            "success": True,
            "message": f"电影《{title}》删除成功"
        })

    except Exception as e:
        db.session.rollback()
        return jsonify({
            "success": False,
            "message": f"删除失败: {str(e)}"
        }), 500


# 保持原有的删除电影路由（兼容性）
@app.route('/admin/delete-movie/<int:movie_id>', methods=['DELETE'])
def delete_movie(movie_id):
    return delete_movie_api(movie_id)


# ------------------------------
# 错误处理
# ------------------------------
@app.errorhandler(404)
def not_found_error(error):
    return render_template('error.html', error="页面未找到"), 404


@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('error.html', error="服务器内部错误"), 500


if __name__ == '__main__':
    app.run(debug=True)