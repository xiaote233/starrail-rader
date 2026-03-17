from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone

import requests

from starrail_radar.collectors.bilibili import REQUEST_TIMEOUT, build_session


BASE_API = "https://bbs-api.miyoushe.com/"
RECENT_POSTS_API = "painter/wapi/getRecentForumPostList"
HOT_POSTS_API = "painter/wapi/getHotForumPostList"
POST_REPLIES_API = "post/wapi/getPostReplies"
POST_FULL_API = "post/wapi/getPostFull"
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0 Safari/537.36",
    "Referer": "https://www.miyoushe.com/",
}
STAR_RAIL_GAME_ID = 6
STAR_RAIL_FORUM_IDS = [52, 53, 61]
HTML_TAG_RE = re.compile(r"<[^>]+>")
WHITESPACE_RE = re.compile(r"\s+")
GENERIC_QUERY_TOKENS = {
    "星穹铁道",
    "崩坏：星穹铁道",
    "崩坏星穹铁道",
    "立绘",
    "角色",
    "pv",
    "上线",
    "实装",
    "技能",
    "改动",
    "强度",
    "配队",
    "前瞻",
    "版本",
    "4.0",
}


@dataclass(frozen=True)
class MiyoushePost:
    post_id: str
    forum_id: int
    subject: str
    content: str
    uid: str
    nickname: str
    created_at: int
    reply_time: str
    url: str


def _request_json(session: requests.Session, path: str, params: dict | None = None) -> dict:
    response = session.get(BASE_API + path, params=params, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    if payload.get("retcode") not in (0, None):
        raise RuntimeError(f"Miyoushe API returned retcode {payload.get('retcode')} for {path}")
    return payload


def _clean_html_text(text: str) -> str:
    no_tags = HTML_TAG_RE.sub(" ", text or "")
    compact = WHITESPACE_RE.sub(" ", no_tags)
    return compact.strip()


def _build_post_item(item: dict) -> MiyoushePost:
    post = item.get("post") or {}
    user = item.get("user") or {}
    post_id = str(post.get("post_id") or "")
    return MiyoushePost(
        post_id=post_id,
        forum_id=int(post.get("f_forum_id") or 0),
        subject=str(post.get("subject") or "").strip(),
        content=_clean_html_text(str(post.get("content") or "")),
        uid=str(post.get("uid") or ""),
        nickname=str(user.get("nickname") or ""),
        created_at=int(post.get("created_at") or 0),
        reply_time=str(post.get("reply_time") or ""),
        url=f"https://www.miyoushe.com/sr/article/{post_id}",
    )


def _matches_query(post: MiyoushePost, keyword: str) -> bool:
    normalized = keyword.lower()
    tokens = [token for token in re.split(r"\s+", normalized) if token]
    haystack = f"{post.subject} {post.content}".lower()
    entity_tokens = [token for token in tokens if token not in GENERIC_QUERY_TOKENS]
    if entity_tokens and not any(token in haystack for token in entity_tokens):
        return False
    aux_tokens = [
        token
        for token in tokens
        if token in GENERIC_QUERY_TOKENS and token not in {"星穹铁道", "崩坏：星穹铁道", "崩坏星穹铁道"}
    ]
    if aux_tokens:
        return any(token in haystack for token in aux_tokens) or any(token in haystack for token in entity_tokens)
    return any(token in haystack for token in tokens) if tokens else False


def fetch_forum_posts(
    forum_id: int,
    *,
    mode: str,
    page_size: int = 20,
    session: requests.Session | None = None,
) -> list[MiyoushePost]:
    session = session or build_session()
    session.headers.update(DEFAULT_HEADERS)
    path = HOT_POSTS_API if mode == "hot" else RECENT_POSTS_API
    payload = _request_json(
        session,
        path,
        params={"forum_id": forum_id, "gids": STAR_RAIL_GAME_ID, "page_size": page_size, "sort_type": 1},
    )
    items = ((payload.get("data") or {}).get("list") or [])
    return [_build_post_item(item) for item in items if (item.get("post") or {}).get("post_id")]


def fetch_post_full(post_id: str, session: requests.Session | None = None) -> MiyoushePost | None:
    session = session or build_session()
    session.headers.update(DEFAULT_HEADERS)
    payload = _request_json(session, POST_FULL_API, params={"post_id": post_id})
    data = (payload.get("data") or {}).get("post") or {}
    post = data.get("post") or {}
    user = data.get("user") or {}
    if not post.get("post_id"):
        return None
    return MiyoushePost(
        post_id=str(post.get("post_id") or ""),
        forum_id=int(post.get("f_forum_id") or 0),
        subject=str(post.get("subject") or "").strip(),
        content=_clean_html_text(str(post.get("content") or "")),
        uid=str(post.get("uid") or ""),
        nickname=str(user.get("nickname") or ""),
        created_at=int(post.get("created_at") or 0),
        reply_time=str(post.get("reply_time") or ""),
        url=f"https://www.miyoushe.com/sr/article/{post.get('post_id')}",
    )


def search_posts_by_keyword(
    keyword: str,
    *,
    forum_ids: list[int] | None = None,
    session: requests.Session | None = None,
    page_size: int = 20,
) -> list[MiyoushePost]:
    session = session or build_session()
    session.headers.update(DEFAULT_HEADERS)
    posts: dict[str, MiyoushePost] = {}
    for forum_id in forum_ids or STAR_RAIL_FORUM_IDS:
        for mode in ("recent", "hot"):
            try:
                items = fetch_forum_posts(forum_id, mode=mode, page_size=page_size, session=session)
            except Exception:
                continue
            for item in items:
                if _matches_query(item, keyword):
                    posts.setdefault(item.post_id, item)

    detailed_posts: list[MiyoushePost] = []
    for post in posts.values():
        try:
            full_post = fetch_post_full(post.post_id, session=session)
        except Exception:
            full_post = None
        detailed_posts.append(full_post or post)
    return detailed_posts


def fetch_post_replies(
    post_id: str,
    *,
    size: int = 20,
    max_pages: int = 2,
    session: requests.Session | None = None,
) -> list[dict]:
    session = session or build_session()
    session.headers.update(DEFAULT_HEADERS)
    replies: list[dict] = []
    last_id = 0
    for _ in range(max_pages):
        payload = _request_json(
            session,
            POST_REPLIES_API,
            params={"post_id": post_id, "size": size, "last_id": last_id, "order_type": 1},
        )
        data = payload.get("data") or {}
        chunk = data.get("list") or []
        if not chunk:
            break
        replies.extend(chunk)
        last_id = data.get("last_id") or 0
        if not last_id or data.get("is_last"):
            break
        if len(replies) >= size:
            break
    return replies[:size]


def _reply_to_record(reply: dict, post: MiyoushePost, keyword: str) -> dict | None:
    reply_id = str(reply.get("reply_id") or "")
    content = _clean_html_text(str(reply.get("content") or ""))
    if not reply_id or not content:
        return None
    user = reply.get("user") or {}
    created_at = int(reply.get("created_at") or 0)
    publish_time = (
        datetime.fromtimestamp(created_at, tz=timezone.utc).astimezone().isoformat()
        if created_at
        else ""
    )
    metadata = {
        "post_id": post.post_id,
        "forum_id": post.forum_id,
        "post_subject": post.subject,
        "source_keyword": keyword,
        "reply_floor": reply.get("floor_num"),
    }
    return {
        "platform": "miyoushe",
        "post_id": post.post_id,
        "comment_id": f"{post.post_id}-{reply_id}",
        "author_name": str(user.get("nickname") or ""),
        "publish_time": publish_time or datetime.now(timezone.utc).astimezone().isoformat(),
        "content": content,
        "source_title": post.subject,
        "source_keywords": keyword,
        "source_metadata": json.dumps(metadata, ensure_ascii=False),
        "like_count": int(reply.get("like_num") or 0),
        "reply_count": int(reply.get("sub_reply_count") or 0),
        "url": post.url,
        "crawl_time": datetime.now(timezone.utc).astimezone().isoformat(),
    }


def _post_to_record(post: MiyoushePost, keyword: str) -> dict:
    publish_time = (
        datetime.fromtimestamp(post.created_at, tz=timezone.utc).astimezone().isoformat()
        if post.created_at
        else datetime.now(timezone.utc).astimezone().isoformat()
    )
    metadata = {
        "post_id": post.post_id,
        "forum_id": post.forum_id,
        "source_keyword": keyword,
        "record_type": "post",
    }
    return {
        "platform": "miyoushe",
        "post_id": post.post_id,
        "comment_id": f"{post.post_id}-post",
        "author_name": post.nickname,
        "publish_time": publish_time,
        "content": post.subject if not post.content else f"{post.subject} {post.content}".strip(),
        "source_title": post.subject,
        "source_keywords": keyword,
        "source_metadata": json.dumps(metadata, ensure_ascii=False),
        "like_count": 0,
        "reply_count": 0,
        "url": post.url,
        "crawl_time": datetime.now(timezone.utc).astimezone().isoformat(),
    }


def collect_posts_by_keyword(
    keyword: str,
    *,
    max_posts: int = 5,
    comments_per_post: int = 10,
    max_reply_pages: int = 2,
    forum_ids: list[int] | None = None,
) -> tuple[list[dict], list[MiyoushePost]]:
    session = build_session()
    session.headers.update(DEFAULT_HEADERS)
    posts = search_posts_by_keyword(
        keyword,
        forum_ids=forum_ids,
        session=session,
        page_size=max(max_posts * 8, 40),
    )[:max_posts]
    records: list[dict] = []
    for post in posts:
        records.append(_post_to_record(post, keyword))
        try:
            replies = fetch_post_replies(
                post.post_id,
                size=comments_per_post,
                max_pages=max_reply_pages,
                session=session,
            )
        except Exception:
            continue
        for reply in replies[:comments_per_post]:
            item = _reply_to_record(reply, post, keyword)
            if item:
                records.append(item)
    return records, posts
