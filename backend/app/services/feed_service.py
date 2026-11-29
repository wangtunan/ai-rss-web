import feedparser
import requests

from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from time import sleep, strftime
from urllib.parse import urljoin

# 部分源会对默认 UA 返回 403 或 HTML 页面，统一带浏览器 UA
REQUEST_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
)
REQUEST_TIMEOUT = 20


def _request(method: str, url: str, **kwargs) -> requests.Response:
    """
    统一发请求：带 UA、超时，并对偶发的连接/TLS 错误重试一次。
    """
    kwargs.setdefault("timeout", REQUEST_TIMEOUT)
    headers = {"User-Agent": REQUEST_UA, **kwargs.pop("headers", {})}

    last_error: Exception | None = None
    for attempt in range(2):
        try:
            response = requests.request(method, url, headers=headers, **kwargs)
            response.raise_for_status()
            return response
        except Exception as exc:
            last_error = exc
            if attempt == 0:
                sleep(1)

    assert last_error is not None
    raise last_error


def _normalize_bbs_time(text: str, now: datetime) -> str:
    """
    虎扑列表的时间形如 `11-30 00:32`、`今天 12:34`、`昨天 08:00`，统一成 YYYY-MM-DD HH:MM:SS。
    """
    text = text.strip()
    for prefix, delta in (("今天", 0), ("昨天", 1)):
        if text.startswith(prefix):
            try:
                clock = datetime.strptime(text[len(prefix) :].strip(), "%H:%M").time()
            except ValueError:
                return ""
            return datetime.combine((now - timedelta(days=delta)).date(), clock).strftime(
                "%Y-%m-%d %H:%M:%S"
            )

    try:
        parsed = datetime.strptime(f"{now.year}-{text}", "%Y-%m-%d %H:%M")
    except ValueError:
        return ""

    # 跨年时页面上还是去年的月份
    if parsed > now + timedelta(days=1):
        parsed = parsed.replace(year=now.year - 1)
    return parsed.strftime("%Y-%m-%d %H:%M:%S")


def _parse_hupu_bbs(feed_item: dict, max_entries: int = 10) -> list[dict]:
    """
    虎扑论坛列表页没有 RSS，直接解析 HTML 列表。
    """
    feed_url = feed_item.get("url", "")
    feed_category = feed_item.get("category", "hupu")
    feed_name = feed_item.get("name", feed_category)

    try:
        response = _request("get", feed_url)
    except Exception as exc:
        print(f"[feed] {feed_name}（{feed_category}）请求失败：{exc}")
        return []

    soup = BeautifulSoup(response.text, "html.parser")
    now = datetime.now()
    result: list[dict] = []

    for node in soup.select("li.bbs-sl-web-post-body")[:max_entries]:
        link_node = node.select_one(".post-title a")
        if not link_node or not link_node.get("href"):
            continue

        title = link_node.get_text(strip=True)
        time_node = node.select_one(".post-time")
        published_time = _normalize_bbs_time(time_node.get_text(strip=True), now) if time_node else ""

        result.append(
            {
                "category": feed_category,
                "title": title,
                # 帖子正文需要逐条再请求，这里用标题作为摘要素材
                "link": urljoin("https://bbs.hupu.com", link_node["href"]),
                "published_time": published_time,
                "raw_content": title,
            }
        )

    if not result:
        print(f"[feed] {feed_name}（{feed_category}）未解析到条目：HTTP {response.status_code}")

    return result


def _parse_juejin_api(feed_item: dict, max_entries: int = 10) -> list[dict]:
    """
    掘金官网的 /rss 和页面都会对机房 IP 返回反爬页面，改用官方推荐接口（JSON）。
    """
    feed_url = feed_item.get("url", "")
    feed_category = feed_item.get("category", "juejin")
    feed_name = feed_item.get("name", feed_category)

    payload = {
        "id_type": 2,
        "client_type": 2608,
        "sort_type": 200,
        "cursor": "0",
        "limit": max_entries,
    }

    try:
        response = _request(
            "post",
            feed_url,
            json=payload,
            headers={"Content-Type": "application/json", "Referer": "https://juejin.cn/"},
        )
        data = response.json()
    except Exception as exc:
        print(f"[feed] {feed_name}（{feed_category}）请求失败：{exc}")
        return []

    result: list[dict] = []
    for item in data.get("data", []):
        article = (item.get("item_info") or {}).get("article_info") or {}
        article_id = article.get("article_id")
        title = article.get("title")
        if not article_id or not title:
            # 广告/沸点等非文章条目直接跳过
            continue

        # 接口里 ctime 有时是字符串，统一转成时间戳
        try:
            ctime = int(article.get("ctime") or 0)
        except (TypeError, ValueError):
            ctime = 0
        published_time = datetime.fromtimestamp(ctime).strftime("%Y-%m-%d %H:%M:%S") if ctime else ""

        result.append(
            {
                "category": feed_category,
                "title": title,
                "link": f"https://juejin.cn/post/{article_id}",
                "published_time": published_time,
                "raw_content": (article.get("brief_content") or "")[:500],
            }
        )

        if len(result) >= max_entries:
            break

    if not result:
        print(f"[feed] {feed_name}（{feed_category}）未解析到条目：HTTP {response.status_code}")

    return result


def _parse_rss(feed_item: dict, max_entries: int = 10) -> list[dict]:
    feed_url = feed_item.get("url")
    feed_category = feed_item.get("category", "")
    feed_name = feed_item.get("name", feed_category)

    if not feed_url:
        return []

    # 自己发请求，便于控制超时与 UA；feedparser 里的 url 读取没有超时
    try:
        response = _request("get", feed_url)
    except Exception as exc:
        print(f"[feed] {feed_name}（{feed_category}）请求失败：{exc}")
        return []

    feed = feedparser.parse(response.content)
    if not feed.entries:
        print(
            f"[feed] {feed_name}（{feed_category}）未解析到条目："
            f"HTTP {response.status_code}，content-type={response.headers.get('content-type')}，bozo={feed.bozo}"
        )
        return []

    sorted_entries = sorted(
        feed.entries,
        key=lambda entry: entry.get("published_parsed") or entry.get("updated_parsed") or (0,) * 9,
        reverse=True,
    )

    result: list[dict] = []
    for entry in sorted_entries[:max_entries]:
        content = entry.get("summary", "") or entry.get("description", "")
        time_struct = entry.get("published_parsed") or entry.get("updated_parsed")
        formatted_time = strftime("%Y-%m-%d %H:%M:%S", time_struct) if time_struct else ""

        result.append(
            {
                "category": feed_category,
                "title": entry.get("title", ""),
                "link": entry.get("link", ""),
                "published_time": formatted_time,
                "raw_content": content[:500],
            }
        )

    return result


def _parse_one_feed(feed_item: dict, max_entries: int = 10) -> list[dict]:
    feed_type = feed_item.get("type")
    if feed_type == "hupu_bbs":
        return _parse_hupu_bbs(feed_item, max_entries)
    if feed_type == "juejin_api":
        return _parse_juejin_api(feed_item, max_entries)
    return _parse_rss(feed_item, max_entries)


def parse_feeds(feed_sources: list[dict], max_entries: int = 10) -> list[dict]:
    """
    并发解析多个 feed 源，返回扁平化条目列表。
    """
    if not feed_sources:
        return []

    entries: list[dict] = []
    workers = min(max(len(feed_sources), 4), 20)

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [executor.submit(_parse_one_feed, item, max_entries) for item in feed_sources]

        for future in as_completed(futures):
            try:
                entries.extend(future.result())
            except Exception as exc:
                # 单个源失败不影响整体抓取。
                print(f"[feed] 解析异常：{exc}")

    return entries
