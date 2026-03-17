from __future__ import annotations

import json
import re
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


SEARCH_URL = "https://search.bilibili.com/all"
VIEW_API = "https://api.bilibili.com/x/web-interface/view"
REPLY_API = "https://api.bilibili.com/x/v2/reply"
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0 Safari/537.36",
    "Referer": "https://www.bilibili.com/",
}
BVID_RE = re.compile(r"BV[0-9A-Za-z]{10}")
REQUEST_TIMEOUT = (8, 12)
RETRY_STATUS_CODES = (429, 500, 502, 503, 504)


@dataclass(frozen=True)
class BilibiliVideo:
    bvid: str
    aid: int
    title: str
    owner_name: str
    pubdate: int
    desc: str
    url: str


def build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update(DEFAULT_HEADERS)
    retry = Retry(
        total=2,
        connect=2,
        read=2,
        backoff_factor=0.5,
        status_forcelist=RETRY_STATUS_CODES,
        allowed_methods=frozenset({"GET"}),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def _request_json(session: requests.Session, url: str, params: dict | None = None) -> dict:
    response = session.get(url, params=params, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    if payload.get("code") not in (0, None):
        raise RuntimeError(f"Bilibili API returned code {payload.get('code')} for {url}")
    return payload


def search_video_ids_by_keyword(
    keyword: str,
    max_pages: int = 1,
    max_videos: int = 10,
    session: requests.Session | None = None,
) -> list[str]:
    session = session or build_session()

    bvids: OrderedDict[str, None] = OrderedDict()
    for page in range(1, max_pages + 1):
        try:
            response = session.get(
                SEARCH_URL,
                params={"keyword": keyword, "page": page},
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()
        except requests.RequestException:
            continue
        matches = BVID_RE.findall(response.text)
        for bvid in matches:
            bvids.setdefault(bvid, None)
            if len(bvids) >= max_videos:
                return list(bvids.keys())
    return list(bvids.keys())


def fetch_video_detail(bvid: str, session: requests.Session | None = None) -> BilibiliVideo:
    session = session or build_session()
    payload = _request_json(session, VIEW_API, params={"bvid": bvid})
    data = payload.get("data") or {}
    return BilibiliVideo(
        bvid=bvid,
        aid=int(data.get("aid") or 0),
        title=str(data.get("title") or ""),
        owner_name=str((data.get("owner") or {}).get("name") or ""),
        pubdate=int(data.get("pubdate") or 0),
        desc=str(data.get("desc") or ""),
        url=f"https://www.bilibili.com/video/{bvid}/",
    )


def _flatten_replies(replies: Iterable[dict], video: BilibiliVideo, keyword: str) -> list[dict]:
    crawl_time = datetime.now(timezone.utc).astimezone().isoformat()
    records: list[dict] = []
    for reply in replies:
        rpid = str(reply.get("rpid") or "")
        if not rpid:
            continue
        content = str((reply.get("content") or {}).get("message") or "").strip()
        if not content:
            continue
        member = reply.get("member") or {}
        metadata = {
            "bvid": video.bvid,
            "aid": video.aid,
            "owner_name": video.owner_name,
            "video_pubdate": video.pubdate,
            "video_desc": video.desc,
            "reply_mid": member.get("mid"),
            "reply_rpid": rpid,
            "source_keyword": keyword,
        }
        publish_time = datetime.fromtimestamp(
            int(reply.get("ctime") or 0),
            tz=timezone.utc,
        ).astimezone().isoformat()
        records.append(
            {
                "platform": "bilibili",
                "post_id": video.bvid,
                "comment_id": f"{video.bvid}-{rpid}",
                "author_name": str(member.get("uname") or ""),
                "publish_time": publish_time,
                "content": content,
                "source_title": video.title,
                "source_keywords": keyword,
                "source_metadata": json.dumps(metadata, ensure_ascii=False),
                "like_count": int(reply.get("like") or 0),
                "reply_count": int(reply.get("rcount") or 0),
                "url": video.url,
                "crawl_time": crawl_time,
            }
        )
    return records


def fetch_video_comments(
    video: BilibiliVideo,
    keyword: str,
    comments_per_video: int = 40,
    max_reply_pages: int = 3,
    session: requests.Session | None = None,
) -> list[dict]:
    session = session or build_session()

    records: list[dict] = []
    if not video.aid:
        return records

    for page in range(1, max_reply_pages + 1):
        try:
            payload = _request_json(
                session,
                REPLY_API,
                params={
                    "pn": page,
                    "type": 1,
                    "oid": video.aid,
                    "sort": 2,
                },
            )
        except requests.RequestException:
            break
        except RuntimeError:
            break
        replies = ((payload.get("data") or {}).get("replies") or [])
        if not replies:
            break
        records.extend(_flatten_replies(replies, video, keyword))
        if len(records) >= comments_per_video:
            return records[:comments_per_video]

    return records[:comments_per_video]


def collect_comments_by_keyword(
    keyword: str,
    max_pages: int = 1,
    max_videos: int = 5,
    comments_per_video: int = 20,
    max_reply_pages: int = 2,
) -> tuple[list[dict], list[BilibiliVideo]]:
    session = build_session()

    bvids = search_video_ids_by_keyword(
        keyword=keyword,
        max_pages=max_pages,
        max_videos=max_videos,
        session=session,
    )
    videos: list[BilibiliVideo] = []
    records: list[dict] = []

    for bvid in bvids:
        try:
            video = fetch_video_detail(bvid, session=session)
        except Exception:
            continue
        videos.append(video)
        try:
            records.extend(
                fetch_video_comments(
                    video=video,
                    keyword=keyword,
                    comments_per_video=comments_per_video,
                    max_reply_pages=max_reply_pages,
                    session=session,
                )
            )
        except Exception:
            continue

    return records, videos
