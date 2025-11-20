import requests
import json
import time
import random
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def get_tmdb_50_movies(api_key):
    base_url = "https://api.themoviedb.org/3"
    movies = []
    output_file = "tmdb_50_movies.json"  # 输出文件路径

    # 尝试加载已保存的部分数据（如果存在）
    try:
        with open(output_file, "r", encoding="utf-8") as f:
            existing_data = json.load(f)
            movies = existing_data
            print(f"检测到已保存{len(movies)}部电影，将继续爬取...")
    except (FileNotFoundError, json.JSONDecodeError):
        print("未检测到已有数据，将从头开始爬取")

    # 配置会话和重试策略
    retry_strategy = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"]
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session = requests.Session()
    session.mount("https://", adapter)
    session.mount("http://", adapter)

    # 爬取逻辑（从当前进度继续）
    page = 1
    while len(movies) < 50:
        url = f"{base_url}/movie/popular?api_key={api_key}&language=zh-CN&page={page}"
        try:
            # 随机延时，降低请求频率
            time.sleep(random.uniform(1, 2))
            response = session.get(url, timeout=10)
            response.raise_for_status()
            page_data = response.json()

            for movie in page_data["results"]:
                # 跳过已爬取的电影（避免重复）
                if any(m["title"] == movie["title"] for m in movies):
                    continue
                # 控制总量不超过50
                if len(movies) >= 50:
                    break

                # 获取电影详情
                detail_url = f"{base_url}/movie/{movie['id']}?api_key={api_key}&language=zh-CN"
                time.sleep(random.uniform(0.5, 1.5))
                detail_res = session.get(detail_url, timeout=10)
                detail_res.raise_for_status()
                detail_data = detail_res.json()

                # 提取信息
                movie_info = {
                    "title": detail_data["title"],
                    "genre": ", ".join([g["name"] for g in detail_data["genres"]]),
                    "description": detail_data["overview"],
                    "year": detail_data["release_date"].split("-")[0] if detail_data.get("release_date") else "未知",
                    "rating": detail_data["vote_average"],
                    "cover": f"https://image.tmdb.org/t/p/w500{detail_data['poster_path']}" if detail_data.get(
                        "poster_path") else "",
                    "tags": ", ".join([g["name"] for g in detail_data["genres"]])
                }
                movies.append(movie_info)
                print(f"已爬取 {len(movies)}/50 部：{detail_data['title']}")

                # 每爬取10部保存一次，避免意外丢失
                if len(movies) % 10 == 0:
                    with open(output_file, "w", encoding="utf-8") as f:
                        json.dump(movies, f, ensure_ascii=False, indent=2)
                    print(f"已临时保存{len(movies)}部电影数据")

            page += 1

        except Exception as e:
            print(f"\n爬取出错：{str(e)}")
            # 出错时立即保存已爬取的数据
            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(movies, f, ensure_ascii=False, indent=2)
            print(f"已保存当前进度：{len(movies)}部电影")

            # 询问是否继续
            choice = input("是否继续爬取？(y/n)：")
            if choice.lower() != "y":
                print("爬取终止，已保存当前数据")
                return
            time.sleep(5)  # 延迟5秒再重试

    # 最终保存完整数据
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(movies, f, ensure_ascii=False, indent=2)
    print(f"爬取完成！共获取{len(movies)}部电影，数据已保存至{output_file}")


if __name__ == "__main__":
    api_key = "6df978cd734acfa766eba02c1772ec0e"
    get_tmdb_50_movies(api_key)