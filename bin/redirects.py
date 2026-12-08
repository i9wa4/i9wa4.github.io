"""Generate, check and apply the redirect pages for pages that moved to the new site.

Everything comes from redirects/redirects.tsv:

    python3 bin/redirects.py gen              # rewrite redirects/stubs/ from the TSV
    python3 bin/redirects.py check            # fail if redirects/stubs/ differs from the TSV
    python3 bin/redirects.py apply _site      # copy the stubs into a site directory

Only the Python standard library is used.
"""

import html
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TSV = ROOT / "redirects" / "redirects.tsv"
STUBS = ROOT / "redirects" / "stubs"
NOT_FOUND = "404.html"
# Pages that were taken down on purpose: recorded here, but they get no redirect page
# and fall through to the 404 page.
REMOVED = "removed"


def load(path: Path = TSV) -> tuple[str, list[tuple[str, str, str]]]:
    """Return (origin, rows) where a row is (kind, old_path, new_path)."""
    origin = ""
    rows: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        if fields[0] == "@origin":
            origin = fields[1].rstrip("/")
            continue
        if len(fields) != 3:
            sys.exit(f"{path}:{number}: expected 3 tab-separated fields")
        kind, old_path, new_path = fields
        if old_path.startswith("/") or not old_path.endswith(".html"):
            sys.exit(f"{path}:{number}: old_path must be a relative .html file path")
        if kind == REMOVED:
            if new_path != "-":
                sys.exit(f"{path}:{number}: a removed row needs new_path '-'")
        elif not new_path.startswith("/"):
            sys.exit(f"{path}:{number}: new_path must start with /")
        if old_path in seen:
            sys.exit(f"{path}:{number}: duplicate old_path {old_path}")
        seen.add(old_path)
        rows.append((kind, old_path, new_path))
    if not origin.startswith("https://"):
        sys.exit(f"{path}: missing '@origin<TAB>https://...' line")
    return origin, rows


def stub(url: str) -> str:
    """One redirect page: meta refresh 0, canonical, and one English line with a link to the target (for a browser that does not follow the refresh)."""
    u = html.escape(url, quote=True)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Moved: {u}</title>
<meta http-equiv="refresh" content="0; url={u}">
<link rel="canonical" href="{u}">
<meta name="viewport" content="width=device-width, initial-scale=1">
</head>
<body>
<p>This page has moved to <a href="{u}">{u}</a>.</p>
</body>
</html>
"""


def not_found(origin: str, rows: list[tuple[str, str, str]]) -> str:
    """404 page: moved notice, plus a map that sends known old paths to their new page."""
    mapping = {f"/{old}": new for _, old, new in rows}
    # Escape "<" so no path can ever close the <script> element.
    data = json.dumps(mapping, ensure_ascii=False, indent=1, sort_keys=True).replace(
        "<", "\\u003c"
    )
    home = html.escape(origin + "/", quote=True)
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<title>404 Page Not Found</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body {{ font-family: sans-serif; line-height: 1.7; margin: 3rem auto; max-width: 40rem; padding: 0 1rem; }}
</style>
</head>
<body>
<h1>404 Page Not Found</h1>
<p>このサイトは <a href="{home}">{home}</a> に移転しました。</p>
<p>This site has moved to <a href="{home}">{home}</a>.
Slide and resume pages that used to be here redirect to the new site.
For articles, please open the new site above.</p>
<noscript><p>JavaScript is off, so old paths cannot be forwarded
automatically. Please open the new site above.</p></noscript>
<script>
(function () {{
  var origin = {json.dumps(origin)};
  var map = {data};
  var path = location.pathname.replace(/\\/index\\.html$/, "/");
  var bare = path.replace(/\\/$/, "");
  var keys = [
    path,
    bare + ".html",
    bare.replace(/\\.(md|pdf)$/, ".html"),
    bare + "/index.html"
  ];
  for (var i = 0; i < keys.length; i++) {{
    if (Object.prototype.hasOwnProperty.call(map, keys[i])) {{
      location.replace(origin + map[keys[i]]);
      return;
    }}
  }}
}})();
</script>
</body>
</html>
"""


def expected() -> dict[str, str]:
    """Map of path (relative to the site root) -> file content for every stub."""
    origin, rows = load()
    rows = [row for row in rows if row[0] != REMOVED]
    files = {old: stub(origin + new) for _, old, new in rows}
    files[NOT_FOUND] = not_found(origin, rows)
    return files


def gen() -> None:
    files = expected()
    for rel, text in files.items():
        target = STUBS / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    for existing in STUBS.rglob("*.html"):
        if str(existing.relative_to(STUBS)) not in files:
            existing.unlink()
    print(
        f"generated {len(files)} files ({len(files) - 1} redirect pages + {NOT_FOUND})"
    )


def check() -> None:
    files = expected()
    problems: list[str] = []
    on_disk = {str(p.relative_to(STUBS)) for p in STUBS.rglob("*") if p.is_file()}
    for rel in sorted(set(files) - on_disk):
        problems.append(f"missing stub: {rel}")
    for rel in sorted(on_disk - set(files)):
        problems.append(f"stub not in redirects.tsv: {rel}")
    for rel in sorted(set(files) & on_disk):
        if (STUBS / rel).read_text(encoding="utf-8") != files[rel]:
            problems.append(f"stub out of date: {rel}")
    if problems:
        print("\n".join(problems))
        sys.exit(f"{len(problems)} problem(s); run: python3 bin/redirects.py gen")
    print(f"ok: {len(files)} files match redirects/redirects.tsv")


def apply(dest: str) -> None:
    site = Path(dest)
    if not site.is_dir():
        sys.exit(f"not a directory: {dest}")
    count = 0
    for src in sorted(STUBS.rglob("*.html")):
        target = site / src.relative_to(STUBS)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
        count += 1
    print(f"applied {count} files to {dest}")


def main() -> None:
    args = sys.argv[1:]
    if args == ["gen"]:
        gen()
    elif args == ["check"]:
        check()
    elif len(args) == 2 and args[0] == "apply":
        apply(args[1])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
