"""Rebuild the self-updating parts of README.md.

Fills three marked regions:
  recent_prs   - my latest merged pull requests in other people's public repos
  br_pr_count  - how many of my pull requests Benchmark Radar has merged
  blog         - my latest blog posts, read from the blog's Atom feed

Standard library only. Set GITHUB_TOKEN to avoid the anonymous rate limit.
"""

import html
import json
import os
import pathlib
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

USER = "hxdflying"
FEED = "https://hxdflying.github.io/atom.xml"
BENCHMARK_RADAR = "ktwu01/benchmark-radar"
MAX_PRS = 6
MAX_POSTS = 4
SKIP_POST_TITLES = {"hello world"}

README = pathlib.Path(__file__).with_name("README.md")
ATOM = {"a": "http://www.w3.org/2005/Atom"}


def fetch(url, accept=None):
    headers = {"User-Agent": "profile-readme-builder"}
    if accept:
        headers["Accept"] = accept
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = "Bearer " + token
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as resp:
        return resp.read()


def search_merged_prs(extra, per_page):
    query = "author:%s type:pr is:merged is:public %s" % (USER, extra)
    url = "https://api.github.com/search/issues?" + urllib.parse.urlencode(
        {"q": query, "sort": "updated", "order": "desc", "per_page": per_page}
    )
    return json.loads(fetch(url, "application/vnd.github+json"))


def md_text(text):
    """Make untrusted text safe to place inside a Markdown link label."""
    text = html.escape(" ".join(text.split()), quote=False)
    return re.sub(r"([\\\[\]`*_|])", r"\\\1", text)


def recent_prs():
    items = search_merged_prs("-user:%s" % USER, 30)["items"]
    items.sort(key=lambda i: i["pull_request"]["merged_at"], reverse=True)
    lines = []
    for item in items[:MAX_PRS]:
        repo = item["repository_url"].split("/repos/")[1]
        lines.append(
            "- [%s](%s) <sub>%s · %s</sub>"
            % (md_text(item["title"]), item["html_url"], repo.split("/")[1], item["pull_request"]["merged_at"][:10])
        )
    return "\n".join(lines)


def benchmark_radar_count():
    return str(search_merged_prs("repo:%s" % BENCHMARK_RADAR, 1)["total_count"])


def blog_posts():
    root = ET.fromstring(fetch(FEED))
    posts = []
    for entry in root.findall("a:entry", ATOM):
        title = (entry.findtext("a:title", "", ATOM) or "").strip()
        link = entry.find("a:link", ATOM)
        published = entry.findtext("a:published", "", ATOM) or entry.findtext("a:updated", "", ATOM)
        if not title or link is None or title.lower() in SKIP_POST_TITLES:
            continue
        posts.append((published[:10], title, link.get("href")))
    posts.sort(reverse=True)
    return "\n".join("- [%s](%s) <sub>%s</sub>" % (md_text(t), u, d) for d, t, u in posts[:MAX_POSTS])


def replace_region(text, name, content, inline=False):
    pattern = re.compile(r"<!-- %s starts -->.*?<!-- %s ends -->" % (name, name), re.DOTALL)
    if not pattern.search(text):
        raise SystemExit("marker %r not found in README.md" % name)
    sep = "" if inline else "\n"
    block = "<!-- %s starts -->%s%s%s<!-- %s ends -->" % (name, sep, content, sep, name)
    return pattern.sub(lambda _: block, text)


def main():
    text = README.read_text(encoding="utf-8")
    new = text
    # Each source is independent: if one is down, keep that region as it was.
    for name, build, inline in (
        ("recent_prs", recent_prs, False),
        ("br_pr_count", benchmark_radar_count, True),
        ("blog", blog_posts, False),
    ):
        try:
            content = build()
        except Exception as exc:  # network or API failure
            print("skipped %s: %s" % (name, exc), file=sys.stderr)
            continue
        if content:
            new = replace_region(new, name, content, inline)
    if new != text:
        README.write_text(new, encoding="utf-8", newline="\n")
        print("README.md updated")
    else:
        print("README.md unchanged")


if __name__ == "__main__":
    main()
