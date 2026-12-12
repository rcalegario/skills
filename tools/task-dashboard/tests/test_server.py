"""dashboard.py: a GET-only server on 127.0.0.1."""
import json
import os
import threading
import urllib.error
import urllib.request

import pytest

import dashboard
from conftest import TOOL, write


@pytest.fixture
def server(home):
    srv = dashboard.make_server(str(home), 0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield "http://127.0.0.1:%d" % srv.server_address[1]
    srv.shutdown()
    srv.server_close()


def call(url, method="GET"):
    req = urllib.request.Request(url, method=method, data=b"x" if method in ("POST", "PUT", "PATCH") else None)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.headers.get("Content-Type"), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers.get("Content-Type"), exc.read()


def test_page_and_task_list(server):
    status, ctype, body = call(server + "/")
    assert status == 200 and ctype.startswith("text/html")
    status, ctype, body = call(server + "/api/tasks")
    assert status == 200 and ctype.startswith("application/json")
    data = json.loads(body)
    assert [t["id"] for t in data["tasks"]] == ["2026-11-10-1000-old", "2026-11-12-0900-alpha"]
    assert data["generated"]


def test_page_modules_have_their_types(server):
    for path, ctype in (("/static/style.css", "text/css"), ("/static/js/main.js", "text/javascript"),
                        ("/static/js/views/tasks.js", "text/javascript")):
        status, got, _ = call(server + path)
        assert status == 200 and got.startswith(ctype), path


def page_files():
    """Each text file of the page under static/, as (path, text)."""
    out = []
    for root, _, names in os.walk(os.path.join(TOOL, "static")):
        for name in names:
            if name.endswith((".js", ".css", ".html")):
                path = os.path.join(root, name)
                with open(path, encoding="utf-8") as fh:
                    out.append((os.path.relpath(path, TOOL).replace(os.sep, "/"), fh.read()))
    return out


def test_the_page_has_no_consolidate_step():
    files = page_files()
    assert "static/js/views/filter.js" in [path for path, _ in files]
    assert [path for path, text in files if "consolidate" in text] == []


def test_only_a_follow_up_is_called_one():
    files = dict(page_files())
    assert [path for path, text in files.items() if "Your follow-ups" in text] == []
    assert "Waiting on you<" in files["static/js/views/task/summary.js"]


def test_writes_are_refused(server, home):
    before = sorted(p.name for p in (home / "tasks" / "skills").iterdir())
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        for path in ("/", "/api/tasks"):
            assert call(server + path, method)[0] == 405
    assert sorted(p.name for p in (home / "tasks" / "skills").iterdir()) == before


def test_unknown_and_escaping_paths_are_404(server):
    for path in ("/nope", "/api/other", "/static/../dashboard.py", "/static/%2e%2e/dashboard.py",
                 "/static/missing.css", "/tasks/skills/2026-11-12-0900-alpha/acs.yaml"):
        assert call(server + path)[0] == 404, path


def test_task_route_gives_one_task(server):
    status, ctype, body = call(server + "/api/tasks/skills/2026-11-12-0900-alpha")
    assert status == 200 and ctype.startswith("application/json")
    assert json.loads(body)["row"]["id"] == "2026-11-12-0900-alpha"


def test_task_route_refuses_unknown_legacy_and_escaping(server):
    for path in ("/api/tasks/skills/nope", "/api/tasks/iac/2026-11-10-1000-old", "/api/tasks/skills",
                 "/api/tasks/skills/2026-11-12-0900-alpha/acs.yaml", "/api/tasks/skills/..",
                 "/api/tasks/../tasks/skills", "/api/tasks/skills/%2e%2e%2f..%2fiac"):
        assert call(server + path)[0] == 404, path


def test_binds_localhost_only(home):
    srv = dashboard.make_server(str(home), 0)
    try:
        assert srv.server_address[0] == "127.0.0.1"
    finally:
        srv.server_close()



def test_docs_route_serves_a_listed_doc(server, home):
    write(home, "tasks/skills/2026-11-12-0900-alpha/brief.md", "---\ndate: 2026-11-12\n---\n# Brief é\n")
    status, ctype, body = call(server + "/api/tasks/skills/2026-11-12-0900-alpha/docs/brief.md")
    assert status == 200 and ctype == "text/markdown; charset=utf-8"
    assert body.decode("utf-8") == "# Brief é\n"
    write(home, "tasks/skills/2026-11-12-0900-alpha/context/now.md", "# Now\n")
    assert call(server + "/api/tasks/skills/2026-11-12-0900-alpha/docs/context/now.md")[0] == 200


def test_docs_route_refuses_unlisted_paths(server, home):
    alpha = "tasks/skills/2026-11-12-0900-alpha/"
    write(home, alpha + "repos/skills/README.md", "# worktree\n")
    write(home, alpha + "notes.txt", "x\n")
    base = server + "/api/tasks/skills/2026-11-12-0900-alpha/docs/"
    for rel in ("acs.yaml", "notes.txt", "repos/skills/README.md", "missing.md", "../brief.md",
                "%2e%2e/%2e%2e/2026-11-10-1000-old/README.md", "context/../README.md", ""):
        assert call(base + rel)[0] == 404, rel
    for path in ("/api/tasks/iac/2026-11-10-1000-old/docs/README.md", "/api/tasks/skills/nope/docs/README.md",
                 "/api/tasks/skills/2026-11-12-0900-alpha/other/README.md"):
        assert call(server + path)[0] == 404, path
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        assert call(base + "README.md", method)[0] == 405


def hidden_edit(home):
    """Rename the alpha task to a title of the same length and put the old mtime back: the signature cannot see it."""
    path = home / "tasks" / "skills" / "2026-11-12-0900-alpha" / "README.md"
    st = path.stat()
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('"Alpha task"', '"Gamma task"'), encoding="utf-8", newline="\n")
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
    assert path.stat().st_size == st.st_size


def titles(server, query=""):
    return {t["id"]: t.get("title") for t in json.loads(call(server + "/api/tasks" + query)[2])["tasks"]}


def page_title(server, query=""):
    return json.loads(call(server + "/api/tasks/skills/2026-11-12-0900-alpha" + query)[2])["row"]["title"]


def test_full_flag_rereads_the_list(server, home):
    assert titles(server)["2026-11-12-0900-alpha"] == "Alpha task"
    hidden_edit(home)
    assert titles(server)["2026-11-12-0900-alpha"] == "Alpha task"
    assert titles(server, "?full=1")["2026-11-12-0900-alpha"] == "Gamma task"


def test_full_flag_rereads_the_task_page(server, home):
    assert page_title(server) == "Alpha task"
    hidden_edit(home)
    assert page_title(server) == "Alpha task"
    assert page_title(server, "?full=1") == "Gamma task"


def test_without_full_flag_the_cache_holds(server, home):
    titles(server)
    page_title(server)
    hidden_edit(home)
    for query in ("", "?full=0", "?full=yes", "?other=1"):
        assert titles(server, query)["2026-11-12-0900-alpha"] == "Alpha task", query
        assert page_title(server, query) == "Alpha task", query
