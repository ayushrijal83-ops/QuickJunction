"""CI only: sign in to the installed TAVORA as the owner created by the
first-run wizard, and check the restaurant's name is in Settings."""

import http.cookiejar
import os
import re
import sys
import urllib.parse
import urllib.request

BASE = "http://localhost:5000"


class Local(http.cookiejar.DefaultCookiePolicy):
    """Browsers send Secure cookies to http://localhost; Python does not."""

    def return_ok_secure(self, cookie, request):
        return True


opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar(Local())))


def get(path, data=None):
    body = urllib.parse.urlencode(data).encode() if data else None
    request = urllib.request.Request(BASE + path, body, {"Referer": BASE + path})
    with opener.open(request, timeout=20) as response:
        return response.geturl(), response.read().decode("utf-8")


_, page = get("/login/admin")
token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page).group(1)
url, page = get("/login/admin", {"csrf_token": token, "username": os.environ["TAVORA_CI_OWNER"],
                                 "password": os.environ["TAVORA_CI_OWNER_PASSWORD"]})
if "/login" in url:
    sys.exit("the owner could not sign in")
url, page = get("/admin/settings/restaurant")
if os.environ["TAVORA_CI_RESTAURANT"] not in page or "/login" in url:
    sys.exit(f"the restaurant's name is not in Settings ({url})")
print("owner signed in; restaurant name shown in Settings")
