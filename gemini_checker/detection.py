import html
import re
from urllib.parse import urlparse

from .models import PageEvidence

GEMINI_URL = "https://gemini.google.com/app?hl=en"
IP_URL = "https://api.ipify.org?format=json"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
REGION_PATTERN = re.compile(r',\s*2\s*,\s*1\s*,\s*200\s*,\s*"([A-Z]{3})"')


def classify_page(http_status: int, final_url: str, body: str) -> PageEvidence:
    location = urlparse(final_url)
    if http_status != 200:
        return PageEvidence("page_error", detail=f"Gemini HTTP {http_status}，无法判定地区。")
    if location.hostname != "gemini.google.com" or "/sorry" in location.path:
        return PageEvidence("page_error", detail="跳转至登录、同意或验证页面，无法判定地区。")
    # Do not match references to reCAPTCHA JavaScript: normal pages may contain them.
    if re.search(r"our systems have detected unusual traffic|<title>\s*(?:sorry|验证码)", body, re.I):
        return PageEvidence("page_error", detail="触发流量验证，无法判定地区。")
    regions = set(REGION_PATTERN.findall(html.unescape(body)))
    if len(regions) != 1:
        reason = "地区标记冲突" if regions else "未找到已知地区标记；Google 可能调整了页面格式"
        return PageEvidence("unknown", detail=reason + "。HTTP 200 不代表可正常对话。")
    region = regions.pop()
    if region == "CHN":
        return PageEvidence("chn", region, "Gemini 页面地区标记为 CHN。")
    return PageEvidence("candidate", region, "非 CHN 地区候选；未登录，未验证账号对话或生成能力。")
