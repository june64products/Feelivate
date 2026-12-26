"""Meta Marketing API, straight REST calls, split into a read client and a
write client so the two tokens can never be confused.

  * META_READ_TOKEN   — ads_read. Used by the collector. May live anywhere the
                        collector runs.
  * META_WRITE_TOKEN  — ads_management. Used ONLY by runner.py. Not created
                        until the agency handover is confirmed.

Both are read from the environment at call time and are never stored in the
database, logged, or passed to a model.

When a token is missing the clients raise MetaNotConfigured, which callers
turn into a "no_token" state rather than an error: the daily run still sends
a report that says what is missing.
"""
import os
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

import requests
from loguru import logger

GRAPH = "https://graph.facebook.com/v21.0"
TIMEOUT = 40


class MetaNotConfigured(Exception):
    pass


class MetaError(Exception):
    def __init__(self, message: str, code: Optional[int] = None, raw: Any = None):
        super().__init__(message)
        self.code = code
        self.raw = raw


def _check(r: requests.Response) -> Dict[str, Any]:
    try:
        data = r.json()
    except Exception:
        data = {"raw": r.text[:500]}
    if r.status_code >= 400 or (isinstance(data, dict) and "error" in data):
        err = (data or {}).get("error", {}) if isinstance(data, dict) else {}
        msg = err.get("error_user_msg") or err.get("message") or f"HTTP {r.status_code}"
        raise MetaError(msg, code=err.get("code"), raw=err)
    return data


class _Client:
    token_env = ""

    def __init__(self, account_id: Optional[str]):
        self.account_id = account_id or os.getenv("META_AD_ACCOUNT_ID") or ""
        if self.account_id and not self.account_id.startswith("act_"):
            self.account_id = "act_" + self.account_id

    @property
    def token(self) -> str:
        t = os.getenv(self.token_env, "")
        if not t:
            raise MetaNotConfigured(f"{self.token_env} is not set")
        if not self.account_id:
            raise MetaNotConfigured("META_AD_ACCOUNT_ID is not set")
        return t

    def _get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        p = dict(params or {})
        p["access_token"] = self.token
        return _check(requests.get(f"{GRAPH}/{path}", params=p, timeout=TIMEOUT))

    def _get_all(self, path: str, params: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        data = self._get(path, params)
        out.extend(data.get("data", []))
        nxt = (data.get("paging") or {}).get("next")
        hops = 0
        while nxt and hops < 20:
            r = requests.get(nxt, timeout=TIMEOUT)
            data = _check(r)
            out.extend(data.get("data", []))
            nxt = (data.get("paging") or {}).get("next")
            hops += 1
        return out


class ReadClient(_Client):
    token_env = "META_READ_TOKEN"

    def account(self) -> Dict[str, Any]:
        return self._get(self.account_id, {"fields": "name,currency,timezone_name,account_status,spend_cap,amount_spent"})

    def ads(self) -> List[Dict[str, Any]]:
        """Every ad in the account with its set, campaign and effective status."""
        return self._get_all(f"{self.account_id}/ads", {
            "fields": "id,name,status,effective_status,adset_id,campaign_id,created_time,"
                      "adset{id,name,daily_budget,lifetime_budget,status,targeting{geo_locations}},"
                      "campaign{id,name,objective,status},creative{id,title,body,object_story_spec}",
            "limit": 200,
        })

    def ad(self, meta_ad_id: str) -> Dict[str, Any]:
        return self._get(meta_ad_id, {"fields": "id,name,status,effective_status,adset_id,campaign_id,"
                                                "adset{id,daily_budget,lifetime_budget,status,targeting{geo_locations}}"})

    def insights(self, since: date, until: date) -> List[Dict[str, Any]]:
        """Per-ad, per-day results. Sign-ups = CompleteRegistration actions."""
        rows = self._get_all(f"{self.account_id}/insights", {
            "level": "ad",
            "fields": "ad_id,ad_name,adset_id,campaign_id,spend,impressions,reach,clicks,inline_link_clicks,actions",
            "time_range": f'{{"since":"{since.isoformat()}","until":"{until.isoformat()}"}}',
            "time_increment": 1,
            "limit": 500,
        })
        out = []
        for r in rows:
            signups = 0
            for a in r.get("actions") or []:
                t = a.get("action_type", "")
                if t in ("offsite_conversion.fb_pixel_complete_registration", "complete_registration"):
                    try:
                        signups += int(float(a.get("value", 0)))
                    except Exception:
                        pass
            out.append({
                "meta_ad_id": r.get("ad_id"),
                "ad_name": r.get("ad_name"),
                "adset_id": r.get("adset_id"),
                "campaign_id": r.get("campaign_id"),
                "date": r.get("date_start"),
                "spend": float(r.get("spend") or 0),
                "impressions": int(r.get("impressions") or 0),
                "reach": int(r.get("reach") or 0),
                "clicks": int(r.get("clicks") or 0),
                "link_clicks": int(r.get("inline_link_clicks") or 0),
                "meta_signups": signups,
            })
        return out


class WriteClient(_Client):
    """The only code allowed to change ads. Every method returns Meta's reply
    so the runner can save it on the proposal."""
    token_env = "META_WRITE_TOKEN"

    def _post(self, path: str, data: Dict[str, Any]) -> Dict[str, Any]:
        d = dict(data)
        d["access_token"] = self.token
        return _check(requests.post(f"{GRAPH}/{path}", data=d, timeout=TIMEOUT))

    def read_back(self, meta_ad_id: str) -> Dict[str, Any]:
        p = {"access_token": self.token,
             "fields": "id,name,status,effective_status,adset_id,campaign_id,adset{id,daily_budget,lifetime_budget,status,targeting{geo_locations}},creative{id,object_story_spec}"}
        return _check(requests.get(f"{GRAPH}/{meta_ad_id}", params=p, timeout=TIMEOUT))

    def set_ad_status(self, meta_ad_id: str, status: str) -> Dict[str, Any]:
        assert status in ("PAUSED", "ACTIVE")
        return self._post(meta_ad_id, {"status": status})

    def set_adset_budget(self, meta_adset_id: str, daily_budget_minor: int) -> Dict[str, Any]:
        """daily_budget is in the account currency's minor unit (paise for INR)."""
        return self._post(meta_adset_id, {"daily_budget": int(daily_budget_minor)})

    def create_campaign(self, name: str, objective: str = "OUTCOME_LEADS") -> Dict[str, Any]:
        return self._post(f"{self.account_id}/campaigns", {
            "name": name, "objective": objective, "status": "PAUSED",
            "special_ad_categories": "[]",
        })

    def create_adset(self, name: str, campaign_id: str, daily_budget_minor: int, countries: List[str],
                     pixel_id: str, age_min: int = 18, age_max: int = 45) -> Dict[str, Any]:
        import json as _json
        return self._post(f"{self.account_id}/adsets", {
            "name": name, "campaign_id": campaign_id, "status": "PAUSED",
            "daily_budget": int(daily_budget_minor),
            "billing_event": "IMPRESSIONS", "optimization_goal": "OFFSITE_CONVERSIONS",
            "bid_strategy": "LOWEST_COST_WITHOUT_CAP",
            "promoted_object": _json.dumps({"pixel_id": pixel_id, "custom_event_type": "COMPLETE_REGISTRATION"}),
            "targeting": _json.dumps({
                "geo_locations": {"countries": countries},
                "age_min": age_min, "age_max": age_max,
                "publisher_platforms": ["instagram", "facebook"],
                "instagram_positions": ["stream", "story", "reels"],
                "facebook_positions": ["feed", "story", "facebook_reels"],
            }),
        })

    def upload_video(self, file_path_or_url: str, title: str) -> Dict[str, Any]:
        """A public URL is handed to Meta to fetch (file_url); a local path is streamed up."""
        if file_path_or_url.startswith(("http://", "https://")):
            return self._post(f"{self.account_id}/advideos", {"file_url": file_path_or_url, "title": title})
        with open(file_path_or_url, "rb") as fh:
            r = requests.post(f"{GRAPH}/{self.account_id}/advideos",
                              data={"access_token": self.token, "title": title},
                              files={"source": fh}, timeout=300)
        return _check(r)

    def create_video_creative(self, name: str, page_id: str, video_id: str, message: str, link: str,
                              headline: str, image_url: str, cta: str = "SIGN_UP") -> Dict[str, Any]:
        import json as _json
        return self._post(f"{self.account_id}/adcreatives", {
            "name": name,
            "object_story_spec": _json.dumps({
                "page_id": page_id,
                "video_data": {
                    "video_id": video_id, "message": message, "title": headline,
                    "image_url": image_url,
                    "call_to_action": {"type": cta, "value": {"link": link}},
                },
            }),
        })

    def create_ad(self, name: str, adset_id: str, creative_id: str) -> Dict[str, Any]:
        import json as _json
        return self._post(f"{self.account_id}/ads", {
            "name": name, "adset_id": adset_id, "status": "PAUSED",
            "creative": _json.dumps({"creative_id": creative_id}),
        })


class PageClient:
    """Posting department: organic posts on the Facebook Page and Instagram Reels.

    Uses a PAGE access token (META_PAGE_TOKEN, with pages_manage_posts,
    pages_read_engagement, instagram_basic, instagram_content_publish) — a
    different token from the ad account's. Held only by publisher.py.
    """
    def __init__(self, page_id: Optional[str], ig_user_id: Optional[str]):
        self.page_id = page_id or os.getenv("META_PAGE_ID") or ""
        self.ig_user_id = ig_user_id or os.getenv("META_IG_USER_ID") or ""

    @property
    def token(self) -> str:
        t = os.getenv("META_PAGE_TOKEN", "")
        if not t:
            raise MetaNotConfigured("META_PAGE_TOKEN is not set")
        return t

    def _post(self, path: str, data: Dict[str, Any]) -> Dict[str, Any]:
        d = dict(data)
        d["access_token"] = self.token
        return _check(requests.post(f"{GRAPH}/{path}", data=d, timeout=TIMEOUT))

    def _get(self, path: str, params: Dict[str, Any]) -> Dict[str, Any]:
        p = dict(params)
        p["access_token"] = self.token
        return _check(requests.get(f"{GRAPH}/{path}", params=p, timeout=TIMEOUT))

    def delete_object(self, object_id: str) -> Dict[str, Any]:
        """Remove a Page post / photo / video we published. (Instagram media cannot be
        deleted through the API — Meta does not offer it; that is done in the app.)"""
        return _check(requests.delete(f"{GRAPH}/{object_id}", params={"access_token": self.token}, timeout=TIMEOUT))

    def me(self) -> Dict[str, Any]:
        out = {"page": self._get(self.page_id, {"fields": "id,name,link"}) if self.page_id else None}
        if self.ig_user_id:
            out["instagram"] = self._get(self.ig_user_id, {"fields": "id,username"})
        return out

    # ── what the channels look like right now (for the dashboard) ────────────
    def page_overview(self) -> Optional[Dict[str, Any]]:
        if not self.page_id:
            return None
        return self._get(self.page_id, {"fields": "id,name,link,fan_count,followers_count,picture{url}"})

    def instagram_overview(self) -> Optional[Dict[str, Any]]:
        if not self.ig_user_id:
            return None
        return self._get(self.ig_user_id, {"fields": "id,username,name,followers_count,follows_count,media_count,profile_picture_url"})

    def instagram_recent(self, limit: int = 8) -> List[Dict[str, Any]]:
        if not self.ig_user_id:
            return []
        d = self._get(f"{self.ig_user_id}/media", {"fields": "id,caption,media_type,media_url,thumbnail_url,permalink,timestamp,like_count,comments_count", "limit": limit})
        return list(d.get("data") or [])

    def facebook_recent(self, limit: int = 8) -> List[Dict[str, Any]]:
        if not self.page_id:
            return []
        try:
            d = self._get(f"{self.page_id}/posts", {"fields": "id,message,created_time,permalink_url,full_picture,likes.summary(true).limit(0),comments.summary(true).limit(0)", "limit": limit})
        except MetaError:
            d = self._get(f"{self.page_id}/posts", {"fields": "id,message,created_time,permalink_url,full_picture", "limit": limit})
        out = []
        for p in d.get("data") or []:
            out.append({"id": p.get("id"), "message": p.get("message"), "created_time": p.get("created_time"), "permalink_url": p.get("permalink_url"),
                        "full_picture": p.get("full_picture"),
                        "likes": ((p.get("likes") or {}).get("summary") or {}).get("total_count"),
                        "comments": ((p.get("comments") or {}).get("summary") or {}).get("total_count")})
        return out

    # Facebook Page video post (the Page fetches the file from a public URL)
    def facebook_video_post(self, file_url: str, description: str, title: str, thumb: Optional[bytes] = None) -> Dict[str, Any]:
        if not self.page_id:
            raise MetaNotConfigured("META_PAGE_ID is not set")
        data = {"file_url": file_url, "description": description, "title": title[:100], "access_token": self.token}
        if thumb:
            return _check(requests.post(f"{GRAPH}/{self.page_id}/videos", data=data,
                                        files={"thumb": ("cover.jpg", thumb, "image/jpeg")}, timeout=180))
        return _check(requests.post(f"{GRAPH}/{self.page_id}/videos", data=data, timeout=TIMEOUT))

    def facebook_post_permalink(self, post_id: str) -> Optional[str]:
        try:
            return self._get(post_id, {"fields": "permalink_url"}).get("permalink_url")
        except Exception:
            return None

    # Instagram Reels: create a container, wait until FINISHED, then publish
    def instagram_create_reel(self, video_url: str, caption: str, cover_url: Optional[str] = None) -> Dict[str, Any]:
        if not self.ig_user_id:
            raise MetaNotConfigured("META_IG_USER_ID is not set")
        d: Dict[str, Any] = {"media_type": "REELS", "video_url": video_url, "caption": caption[:2200], "share_to_feed": "true"}
        if cover_url:
            d["cover_url"] = cover_url
        return self._post(f"{self.ig_user_id}/media", d)

    def instagram_container_status(self, container_id: str) -> Dict[str, Any]:
        return self._get(container_id, {"fields": "status_code,status"})

    def instagram_publish(self, container_id: str) -> Dict[str, Any]:
        return self._post(f"{self.ig_user_id}/media_publish", {"creation_id": container_id})

    def instagram_permalink(self, media_id: str) -> Optional[str]:
        try:
            return self._get(media_id, {"fields": "permalink"}).get("permalink")
        except Exception:
            return None

    # ── Facebook: photo post, multi-photo (carousel) post, stories ────────────
    def facebook_photo_post(self, image_url: str, caption: str) -> Dict[str, Any]:
        if not self.page_id:
            raise MetaNotConfigured("META_PAGE_ID is not set")
        return self._post(f"{self.page_id}/photos", {"url": image_url, "caption": caption, "published": "true"})

    def _facebook_photo_unpublished(self, image_url: str) -> str:
        if not self.page_id:
            raise MetaNotConfigured("META_PAGE_ID is not set")
        return str(self._post(f"{self.page_id}/photos", {"url": image_url, "published": "false"}).get("id"))

    def facebook_multi_photo_post(self, image_urls: List[str], message: str) -> Dict[str, Any]:
        """Several photos in one Page post (what Facebook shows as a swipeable album)."""
        ids = [self._facebook_photo_unpublished(u) for u in image_urls]
        return self._post(f"{self.page_id}/feed", {"message": message, "attached_media": _json.dumps([{"media_fbid": i} for i in ids])})

    def facebook_photo_story(self, image_url: str) -> Dict[str, Any]:
        pid = self._facebook_photo_unpublished(image_url)
        return self._post(f"{self.page_id}/photo_stories", {"photo_id": pid})

    def facebook_video_story(self, video_url: str) -> Dict[str, Any]:
        """Page video story: start → the Page pulls the file from our URL → finish."""
        if not self.page_id:
            raise MetaNotConfigured("META_PAGE_ID is not set")
        start = self._post(f"{self.page_id}/video_stories", {"upload_phase": "start"})
        vid = start.get("video_id")
        upload_url = start.get("upload_url") or f"https://rupload.facebook.com/video-upload/v21.0/{vid}"
        _check(requests.post(upload_url, headers={"Authorization": f"OAuth {self.token}", "file_url": video_url}, timeout=180))
        reply = self._post(f"{self.page_id}/video_stories", {"upload_phase": "finish", "video_id": vid})
        reply.setdefault("video_id", vid)
        return reply

    # ── Instagram: image, carousel, story containers (publish as for reels) ──
    def instagram_create_image(self, image_url: str, caption: str) -> Dict[str, Any]:
        if not self.ig_user_id:
            raise MetaNotConfigured("META_IG_USER_ID is not set")
        return self._post(f"{self.ig_user_id}/media", {"image_url": image_url, "caption": caption[:2200]})

    def instagram_create_carousel_item(self, url: str, is_video: bool = False) -> Dict[str, Any]:
        if not self.ig_user_id:
            raise MetaNotConfigured("META_IG_USER_ID is not set")
        d: Dict[str, Any] = {"is_carousel_item": "true"}
        if is_video:
            d.update({"media_type": "VIDEO", "video_url": url})
        else:
            d["image_url"] = url
        return self._post(f"{self.ig_user_id}/media", d)

    def instagram_create_carousel(self, children_ids: List[str], caption: str) -> Dict[str, Any]:
        return self._post(f"{self.ig_user_id}/media", {"media_type": "CAROUSEL", "children": ",".join(children_ids), "caption": caption[:2200]})

    def instagram_create_story(self, url: str, is_video: bool = False) -> Dict[str, Any]:
        if not self.ig_user_id:
            raise MetaNotConfigured("META_IG_USER_ID is not set")
        return self._post(f"{self.ig_user_id}/media", {"media_type": "STORIES", ("video_url" if is_video else "image_url"): url})


def page_client(page_id: Optional[str] = None, ig_user_id: Optional[str] = None) -> PageClient:
    return PageClient(page_id, ig_user_id)


def page_configured() -> bool:
    return bool(os.getenv("META_PAGE_TOKEN")) and bool(os.getenv("META_PAGE_ID") or os.getenv("META_IG_USER_ID"))


def read_client(account_id: Optional[str] = None) -> ReadClient:
    return ReadClient(account_id)


def write_client(account_id: Optional[str] = None) -> WriteClient:
    return WriteClient(account_id)


def read_configured() -> bool:
    return bool(os.getenv("META_READ_TOKEN")) and bool(os.getenv("META_AD_ACCOUNT_ID"))


def write_configured() -> bool:
    return bool(os.getenv("META_WRITE_TOKEN")) and bool(os.getenv("META_AD_ACCOUNT_ID"))


def last_n_days(n: int, today: date) -> List[date]:
    return [today - timedelta(days=i) for i in range(n, 0, -1)]
