# -*- coding: utf-8 -*-
"""
build_site.py — Regenerate the hand-written text blocks of index.html from
profile.json, so the homepage text has a single editable source.

profile.json -> index.html blocks (between <!-- SITE:<NAME>:BEGIN/END --> markers):
  LEDE      hero lede paragraph             (site.hero_lede)
  PROFILE   portrait, bio, fact table       (site.photo / site.intro / site.facts)
  CAREER    career timeline + fellowships   (education / fellowships — shared with the CV)
  RESEARCH  research prose + skill chips    (site.research_paragraphs / skills / site.language_chips)
plus the "Updated YYYY.MM" stamp on the news panel (site.news_updated),
and llms-full.txt's Career block (between <!-- SITE:CAREER:BEGIN/END -->).

Text fields under "site" may contain inline HTML (<strong>, <a>, ...).
Education / fellowship fields are plain text (they are HTML-escaped).
A fact whose val_en is "@email" is rendered as mailto links from profile.email.

Usage:
  python tools/build_site.py
"""
import html
import io
import json
import os
import re
import sys

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILE_PATH = os.path.join(REPO_DIR, "profile.json")
INDEX_PATH = os.path.join(REPO_DIR, "index.html")
LLMS_PATH = os.path.join(REPO_DIR, "llms-full.txt")

esc = html.escape


def read_text(path):
    with io.open(path, "r", encoding="utf-8") as f:
        return f.read()


def write_text(path, text):
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def indent(lines, n):
    pad = " " * n
    return "\n".join((pad + l) if l else "" for l in lines)


def jp_span(text):
    return '<span class="jp">%s</span>' % text if text else ""


# ───────────────────────── index.html blocks ─────────────────────────

def gen_lede(site):
    lede = site["hero_lede"]
    return indent([
        '<p class="hero__lede" data-reveal>',
        "    " + lede["en"],
        "    " + jp_span(lede.get("jp", "")),
        "</p>",
    ], 12)


def email_links(emails):
    style = "color:var(--text); border-bottom:1px solid var(--border);"
    return " · ".join('<a href="mailto:%s" style="%s">%s</a>' % (esc(e), style, esc(e)) for e in emails)


def gen_profile(site, profile):
    photo = site["photo"]
    out = [
        '<div class="profile-snap__photo">',
        '    <img src="%s" alt="%s">' % (esc(photo["url"]), esc(profile["name"]["en"])),
        '    <span class="profile-snap__photo-caption">%s</span>' % photo.get("caption", ""),
        "</div>",
        "",
        '<div class="profile-snap__body">',
        "",
        '    <p class="profile-snap__intro">',
        "        " + site["intro"]["en"],
        "        " + jp_span(site["intro"].get("jp", "")),
        "    </p>",
        "",
        '    <ul class="fact-table">',
    ]
    for f in site["facts"]:
        val = f["val_en"]
        if val == "@email":
            val = email_links(profile.get("email", []))
        elif f.get("val_jp"):
            val += " " + jp_span(f["val_jp"])
        out += [
            "        <li>",
            '            <span class="key">%s <span class="key-jp">%s</span></span>' % (f["key_en"], f.get("key_jp", "")),
            '            <span class="val">%s</span>' % val,
            "        </li>",
        ]
    out += ["    </ul>", "", "</div>"]
    return indent(out, 12)


def career_li(period, en, jp, tag, now=False):
    now_html = ' <span class="now">Now</span>' if now else ""
    return [
        "<li>",
        '    <span class="career__period">%s%s</span>' % (esc(period), now_html),
        '    <span class="career__role">',
        '        <span class="en">%s</span>' % esc(en),
        '        <span class="jp">%s</span>' % esc(jp),
        "    </span>",
        '    <span class="career__tag">%s</span>' % esc(tag),
        "</li>",
    ]


def edu_en(e):
    if e.get("site_en"):
        return e["site_en"]
    inst = e.get("institution_en", "")
    return e["degree_en"] + (", " + inst if inst else "")


def gen_career(profile):
    out = ["<!-- career timeline (newest first). First <li> is highlighted as \"current\". -->",
           '<ol class="career" data-reveal>']
    for e in profile["education"]:
        now = "present" in e["period"].lower()
        out += ["    " + l for l in career_li(e["period"], edu_en(e), e["degree_jp"], e.get("tag", ""), now)]
    out += ["</ol>", ""]
    fellows = profile.get("fellowships", [])
    if fellows:
        out += [
            '<div style="margin-top: 56px;">',
            '    <div class="chapter__num" style="margin-top: 0;" data-reveal>',
            "        <span>Fellowship</span>",
            '        <span class="jp">フェローシップ</span>',
            "    </div>",
            '    <ol class="career" data-reveal>',
        ]
        for f in fellows:
            out += ["        " + l for l in career_li(f["period"], f["name_en"], f["name_jp"], f.get("tag", "Fellow"))]
        out += ["    </ol>", "</div>"]
    return indent(out, 8)


SKILL_TIERS = [
    ("advanced", "Advanced", "熟練", ""),
    ("intermediate", "Intermediate", "中級", "tier-2"),
    ("beginner", "Beginner", "初級", "tier-3"),
]


def chips(items, cls):
    attr = ' class="%s"' % cls if cls else ""
    return "".join("<span%s>%s</span>" % (attr, esc(i)) for i in items)


def gen_research(site, profile):
    out = ['<div class="chapter__prose">']
    for p in site.get("research_paragraphs", []):
        out += ["    <p>", "        " + p["en"]]
        if p.get("jp"):
            out.append("        " + jp_span(p["jp"]))
        out.append("    </p>")
    out += ["</div>", "", "<div>"]
    skills = profile.get("skills", {})
    blocks = [(label, jp, skills.get(key, []), cls) for key, label, jp, cls in SKILL_TIERS]
    blocks.append(("Languages", "言語", site.get("language_chips", []), ""))
    for label, jp, items, cls in blocks:
        if not items:
            continue
        out += [
            '    <div class="skill-block">',
            '        <span class="skill-block__label">%s <span class="jp">%s</span></span>' % (label, jp),
            '        <div class="skill-chips">',
            "            " + chips(items, cls),
            "        </div>",
            "    </div>",
        ]
    out.append("</div>")
    return indent(out, 12)


# ───────────────────────── llms-full.txt block ─────────────────────────

def gen_llms_career(profile):
    out = []
    for e in profile["education"]:
        out.append("- %s: %s / %s" % (e["period"], edu_en(e), e["degree_jp"]))
    fellows = profile.get("fellowships", [])
    if fellows:
        out += ["", "### Fellowship", ""]
        for f in fellows:
            out.append("- %s: %s / %s" % (f["period"], f["name_en"], f["name_jp"]))
    return "\n".join(out)


# ───────────────────────── marker plumbing ─────────────────────────

def replace_block(text, name, body, path):
    pat = re.compile(r"(<!-- SITE:%s:BEGIN -->\n)(.*?)(\n[ \t]*<!-- SITE:%s:END -->)" % (name, name), re.S)
    if not pat.search(text):
        sys.exit("ERROR: SITE:%s markers not found in %s" % (name, os.path.basename(path)))
    return pat.sub(lambda m: m.group(1) + body + m.group(3), text, count=1)


def main():
    profile = json.loads(read_text(PROFILE_PATH))
    site = profile["site"]

    text = read_text(INDEX_PATH)
    text = replace_block(text, "LEDE", gen_lede(site), INDEX_PATH)
    text = replace_block(text, "PROFILE", gen_profile(site, profile), INDEX_PATH)
    text = replace_block(text, "CAREER", gen_career(profile), INDEX_PATH)
    text = replace_block(text, "RESEARCH", gen_research(site, profile), INDEX_PATH)
    if site.get("news_updated"):
        text = re.sub(r'(<span class="hero-news__updated">Updated )[^<]*(</span>)',
                      lambda m: m.group(1) + esc(site["news_updated"]) + m.group(2), text, count=1)
    write_text(INDEX_PATH, text)

    llms = read_text(LLMS_PATH)
    llms = replace_block(llms, "CAREER", gen_llms_career(profile), LLMS_PATH)
    write_text(LLMS_PATH, llms)
    print("OK: index.html + llms-full.txt regenerated from profile.json")


if __name__ == "__main__":
    main()
