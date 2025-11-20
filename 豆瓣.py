import requests
from bs4 import BeautifulSoup
import json
import time
import random
import os


def get_more_douban_movies(need_count=400):
    # 保存路径设置
    save_dir = "static/covers"
    json_path = "douban_50_movies.json"
    if not os.path.exists(save_dir):
        os.makedirs(save_dir)

    # 读取已有数据，获取已爬取的电影URL用于去重
    existing_data = []
    existing_urls = set()
    if os.path.exists(json_path):
        with open(json_path, "r", encoding="utf-8") as f:
            existing_data = json.load(f)
        # 提取已爬取的电影详情页URL（通过重新请求列表页获取，确保去重准确性）
        print(f"已存在{len(existing_data)}部电影，开始获取去重URL...")
        existing_urls = get_existing_urls(existing_data)
        print(f"去重URL获取完成，共{len(existing_urls)}个")

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
        "Cookie": ""  # 建议添加豆瓣Cookie以提高稳定性
    }

    # 计算起始页（已有50部，从第3页开始：2*25=50）
    start_page = len(existing_data) // 25 if len(existing_data) % 25 == 0 else (len(existing_data) // 25) + 1
    movie_data = existing_data.copy()
    # 计算已有图片数量，避免文件名重复
    image_count = len(existing_data) + 1

    # 需要新增的数量
    need_add = need_count
    print(f"需要新增{need_add}部电影，从第{start_page + 1}页开始爬取...")

    # 开始爬取（豆瓣Top250共10页，最多250部，若需要更多可调整）
    for page in range(start_page, 10):  # 10页刚好250部，如需更多可修改范围
        if need_add <= 0:
            break

        url = f"https://movie.douban.com/top250?start={page * 25}&filter="
        try:
            print(f"正在爬取第{page + 1}页：{url}")
            response = requests.get(url, headers=headers, timeout=15)
            response.raise_for_status()  # 检查请求是否成功
            soup = BeautifulSoup(response.text, "lxml")
            movie_items = soup.find_all(class_="item")

            for item in movie_items:
                if need_add <= 0:
                    break

                # 获取电影详情页URL
                detail_url = item.find(class_="pic").a.get("href")

                # 去重检查
                if detail_url in existing_urls:
                    print(f"电影已存在：{detail_url}，跳过")
                    continue

                # 爬取详情页
                try:
                    print(f"正在爬取：{detail_url}")
                    detail_response = requests.get(detail_url, headers=headers, timeout=15)
                    detail_response.raise_for_status()
                    detail_soup = BeautifulSoup(detail_response.text, "lxml")

                    # 提取电影信息
                    title_tag = detail_soup.find(property="v:itemreviewed")
                    if not title_tag:
                        print("未找到标题，跳过")
                        continue
                    title = title_tag.text

                    genre_tags = detail_soup.find_all(property="v:genre")
                    genre = "/".join([g.text for g in genre_tags]) if genre_tags else "未知类型"

                    intro_tag = detail_soup.find(class_="intro")
                    description = intro_tag.p.text.strip() if (intro_tag and intro_tag.p) else "暂无简介"

                    year_tag = detail_soup.find(class_="year")
                    year = int(year_tag.text.strip("()")) if (year_tag and year_tag.text.strip("()").isdigit()) else 0

                    rating_tag = detail_soup.find(property="v:average")
                    rating = float(rating_tag.text) if (
                                rating_tag and rating_tag.text.replace(".", "").isdigit()) else 0.0

                    cover_tag = detail_soup.find(id="mainpic").img
                    if not cover_tag:
                        print("未找到封面图片，跳过")
                        continue
                    cover_url = cover_tag.get("src")

                    # 下载图片
                    try:
                        img_ext = cover_url.split(".")[-1].split("?")[0].lower()
                        # 限制图片后缀类型
                        if img_ext not in ["jpg", "jpeg", "png", "gif"]:
                            img_ext = "jpg"
                        img_name = f"{image_count}.{img_ext}"
                        img_path = os.path.join(save_dir, img_name)

                        img_response = requests.get(cover_url, headers=headers, timeout=15)
                        img_response.raise_for_status()
                        with open(img_path, "wb") as f:
                            f.write(img_response.content)
                        print(f"已下载图片：{img_path}")

                        # 构造数据
                        local_cover_path = f"static/covers/{img_name}"
                        tags = ["热门"] + genre.split("/")
                        if rating > 8.5:
                            tags.extend(["经典", "高分"])
                        tags = ",".join(list(set(tags)))  # 去重标签

                        movie_data.append({
                            "title": title,
                            "genre": genre.replace("/", ","),
                            "description": description,
                            "year": year,
                            "rating": rating,
                            "cover": local_cover_path,
                            "tags": tags,
                            "detail_url": detail_url  # 新增URL用于后续去重
                        })

                        existing_urls.add(detail_url)
                        image_count += 1
                        need_add -= 1
                        print(f"已成功爬取{len(movie_data)}部，还需{need_add}部")

                        # 随机延时，降低反爬风险
                        time.sleep(random.uniform(2, 4))

                    except Exception as e:
                        print(f"图片下载失败：{e}，跳过该电影")
                        continue

                except Exception as e:
                    print(f"详情页爬取失败：{e}，跳过该电影")
                    # 延长延时后继续
                    time.sleep(random.uniform(3, 5))
                    continue

            # 每页爬取完成后保存一次，防止意外丢失
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(movie_data, f, ensure_ascii=False, indent=2)
            print(f"第{page + 1}页爬取完成，已临时保存数据")
            # 页间延时
            time.sleep(random.uniform(5, 8))

        except Exception as e:
            print(f"列表页爬取失败：{e}，等待后重试")
            time.sleep(random.uniform(10, 15))
            continue

    # 最终保存
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(movie_data, f, ensure_ascii=False, indent=2)
    print(f"爬取结束，共获取{len(movie_data)}部电影，数据保存至{json_path}")
    print(f"图片保存至 {os.path.abspath(save_dir)} 目录")


def get_existing_urls(existing_data):
    """重新获取已有数据的详情页URL，确保去重准确性"""
    urls = set()
    # 检查是否已有detail_url字段
    if existing_data and "detail_url" in existing_data[0]:
        return {item["detail_url"] for item in existing_data}

    # 如果没有，则需要重新从列表页爬取对应URL（较慢但准确）
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
    }
    # 计算已有数据分布的页数
    pages = set()
    for i in range(len(existing_data)):
        pages.add(i // 25)

    for page in pages:
        try:
            url = f"https://movie.douban.com/top250?start={page * 25}&filter="
            response = requests.get(url, headers=headers, timeout=15)
            soup = BeautifulSoup(response.text, "lxml")
            movie_items = soup.find_all(class_="item")
            for item in movie_items:
                urls.add(item.find(class_="pic").a.get("href"))
            time.sleep(random.uniform(1, 2))
        except Exception as e:
            print(f"获取历史URL失败：{e}")
            continue
    return urls


if __name__ == "__main__":
    get_more_douban_movies(400)  # 继续爬取400部