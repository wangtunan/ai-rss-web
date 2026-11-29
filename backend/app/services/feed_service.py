import feedparser
import requests

from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from time import strftime
from urllib.parse import urljoin

# 部分源会对默认 UA 返回 403 或 HTML 页面，统一带浏览器 UA
REQUEST_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36"
)
REQUEST_TIMEOUT = 20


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
        response = requests.get(
            feed_url, timeout=REQUEST_TIMEOUT, headers={"User-Agent": REQUEST_UA}
        )
        response.raise_for_status()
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


def _parse_rss(feed_item: dict, max_entries: int = 10) -> list[dict]:
    feed_url = feed_item.get("url")
    feed_category = feed_item.get("category", "")
    feed_name = feed_item.get("name", feed_category)

    if not feed_url:
        return []

    # 自己发请求，便于控制超时与 UA；feedparser 里的 url 读取没有超时
    try:
        response = requests.get(
            feed_url,
            timeout=REQUEST_TIMEOUT,
            headers={"User-Agent": REQUEST_UA},
        )
        response.raise_for_status()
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
    if feed_item.get("type") == "hupu_bbs":
        return _parse_hupu_bbs(feed_item, max_entries)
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
