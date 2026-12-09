#!/usr/bin/env python3
"""把现有主题模板的样式和构图抽到 frontend/src/markup，供 React 运行时挂载。"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "templates"
OUT = ROOT / "frontend" / "src" / "markup"


def strip_blocks(html: str) -> str:
    html = re.sub(r"<script\b[^>]*>[\s\S]*?</script>", "", html, flags=re.I)
    html = re.sub(r"<style\b[^>]*>[\s\S]*?</style>", "", html, flags=re.I)
    html = re.sub(r"\{%\s*if error\s*%\}[\s\S]*?\{%\s*endif\s*%\}", "", html)
    html = re.sub(r"\{%[\s\S]*?%\}", "", html)
    html = re.sub(r"\{\{[\s\S]*?\}\}", "", html)
    return html


def styles_of(html: str) -> str:
    blocks = re.findall(r"<style\b[^>]*>([\s\S]*?)</style>", html, flags=re.I)
    return "\n".join(block.strip() for block in blocks if block.strip())


def body_of(html: str) -> tuple[dict, str]:
    match = re.search(r"<body\b([^>]*)>([\s\S]*)</body>", html, flags=re.I)
    if not match:
        raise SystemExit("missing body")
    attrs = {}
    for key, value in re.findall(r'([\w:-]+)\s*=\s*"([^"]*)"', match.group(1)):
        attrs[key] = value
    inner = strip_blocks(match.group(2))
    inner = inner.replace("{{ error }}", "")
    inner = re.sub(r"\n{3,}", "\n\n", inner).strip()
    return attrs, inner


def font_stylesheets(html: str) -> list[str]:
    hrefs = []
    for chunk in re.findall(r'<link\b[^>]*>', html, flags=re.I):
        href = quoted_attr(chunk, 'href')
        if 'fonts.googleapis.com/css' in href:
            hrefs.append(href)
    return hrefs


def external_scripts(html: str) -> list[str]:
    sources = []
    for attrs in re.findall(r'<script\b([^>]*)>', html, flags=re.I):
        src = quoted_attr(attrs, 'src')
        if not src or 'tv-remote.js' in src:
            continue
        filename = quoted_attr(src, 'filename')
        if filename:
            normalized = '/static/' + filename
            version_at = src.find('?v=')
            if version_at >= 0:
                tail = src[version_at:]
                for mark in ('"', "'"):
                    cut = tail.find(mark)
                    if cut >= 0:
                        tail = tail[:cut]
                normalized += tail
            sources.append(normalized)
        elif src.startswith('/static/'):
            sources.append(src)
    return sources


def quoted_attr(text: str, name: str) -> str:
    token = name + '='
    at = text.find(token)
    if at < 0:
        return ''
    rest = text[at + len(token):].lstrip()
    if not rest or rest[0] not in ('"', "'"):
        return ''
    quote = rest[0]
    end = rest.find(quote, 1)
    if end < 0:
        return ''
    return rest[1:end]


def inline_script(html: str) -> str:
    parts = []
    body_at = html.lower().find('<body')
    pattern = re.compile(r'<script\b([^>]*)>(.*?)</script>', re.I | re.S)
    for match in pattern.finditer(html):
        if match.start() < body_at:
            continue
        if quoted_attr(match.group(1), 'src'):
            continue
        cleaned = match.group(2).strip()
        if not cleaned:
            continue
        cleaned = cleaned.replace('{{ username | tojson }}', 'window.__FRAME_USER__')
        parts.append(cleaned)
    return '\n\n'.join(parts)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    behavior = ROOT / "frontend" / "src" / "behaviors" / "inline"
    behavior.mkdir(parents=True, exist_ok=True)
    attrs = {}
    fonts = {}
    externals = {}
    sources = [("home", TEMPLATES / "index.html")]
    for path in sorted(TEMPLATES.glob("style*.html")):
        theme_id = path.name.split("-", 1)[0]
        sources.append((theme_id, path))
    for theme_id, path in sources:
        text = path.read_text(encoding="utf-8")
        css = styles_of(text)
        body_attrs, html = body_of(text)
        (OUT / f"{theme_id}.css").write_text(css + "\n", encoding="utf-8")
        (OUT / f"{theme_id}.html").write_text(html + "\n", encoding="utf-8")
        if body_attrs:
            attrs[theme_id] = body_attrs
        fonts[theme_id] = font_stylesheets(text)
        externals[theme_id] = external_scripts(text)
        inline = inline_script(text)
        (behavior / f"{theme_id}.js").write_text(inline + "\n", encoding="utf-8")
    (OUT / "body-attrs.json").write_text(
        json.dumps(attrs, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (OUT / "fonts.json").write_text(
        json.dumps(fonts, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (OUT / "externals.json").write_text(
        json.dumps(externals, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"extracted {len(sources)} themes into {OUT}")


if __name__ == "__main__":
    main()
