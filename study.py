"""ExceptStudy: static counts for Python exception handlers. Python >= 3.11."""
import argparse
import ast
import csv
import hashlib
import io
import json
import platform
import sqlite3
import sysconfig
import tokenize
from pathlib import Path

PACKAGES = "asyncio concurrent email http logging multiprocessing unittest urllib".split()


def classify(expr):
    if expr is None:
        return "bare"
    if isinstance(expr, ast.Tuple):
        kinds = {classify(item) for item in expr.elts}
        for kind in ("base", "exception", "dynamic"):
            if kind in kinds:
                return kind
        return "other"
    if not isinstance(expr, (ast.Name, ast.Attribute)):
        return "dynamic"
    return {"Exception": "exception", "BaseException": "base",
            "builtins.Exception": "exception", "builtins.BaseException": "base"
            }.get(ast.unparse(expr), "other")


class Raises(ast.NodeVisitor):
    """Find raise statements owned by this handler only."""
    def __init__(self):
        self.lines = []

    def visit_Raise(self, node):
        self.lines.append(node.lineno)

    def visit_FunctionDef(self, node):
        pass

    visit_AsyncFunctionDef = visit_ClassDef = visit_ExceptHandler = visit_FunctionDef


class Scanner(ast.NodeVisitor):
    def __init__(self):
        self.scope = []
        self.star = False
        self.rows = []

    def visit_FunctionDef(self, node):
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    visit_AsyncFunctionDef = visit_ClassDef = visit_FunctionDef

    def visit_Try(self, node):
        old = self.star
        self.star = isinstance(node, ast.TryStar)
        self.generic_visit(node)
        self.star = old

    visit_TryStar = visit_Try

    def visit_ExceptHandler(self, node):
        kind = classify(node.type)
        raises = Raises()
        for stmt in node.body:
            raises.visit(stmt)
        self.rows.append(dict(
            line=node.lineno, end_line=node.end_lineno,
            scope=".".join(self.scope) or "<module>", star=int(self.star),
            caught=ast.unparse(node.type) if node.type else "<bare>",
            kind=kind, broad=int(kind in {"bare", "base", "exception"}),
            pass_only=int(all(isinstance(s, ast.Pass) for s in node.body)),
            has_raise=int(bool(raises.lines)),
            raise_lines=" ".join(map(str, sorted(raises.lines)))))
        self.generic_visit(node)


def scan(source):
    visitor = Scanner()
    visitor.visit(ast.parse(source))
    return visitor.rows


SUMMARY = """
SELECT f.pkg, count(distinct f.path) files, count(h.line) handlers,
 coalesce(sum(broad),0) broad_n, coalesce(sum(pass_only),0) pass_n,
 coalesce(sum(has_raise),0) raise_n, coalesce(sum(broad*pass_only),0) broad_pass,
 coalesce(sum(broad*has_raise),0) broad_raise,
 round(100.0*sum(broad)/count(h.line),2) broad_pct
FROM files f LEFT JOIN handlers h USING(path)
WHERE f.error='' GROUP BY f.pkg ORDER BY f.pkg
"""


class qwerty:
    """SQLite result database. Refresh both tables in a single transaction."""
    def __init__(self, out):
        self.out = out
        out.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(out / "qwerty.sqlite")
        self.db.execute("PRAGMA foreign_keys=ON")

    def build(self, root, packages):
        with self.db as db:
            db.execute("BEGIN")
            db.execute("DROP TABLE IF EXISTS handlers")
            db.execute("DROP TABLE IF EXISTS files")
            db.execute("""CREATE TABLE files(path TEXT PRIMARY KEY, pkg TEXT,
                       sha256 TEXT, error TEXT)""")
            db.execute("""CREATE TABLE handlers(path TEXT REFERENCES files(path),
                       line INTEGER, end_line INTEGER, scope TEXT, star INTEGER,
                       caught TEXT, kind TEXT, broad INTEGER, pass_only INTEGER,
                       has_raise INTEGER, raise_lines TEXT, PRIMARY KEY(path,line))""")
            for pkg in sorted(set(packages)):
                paths = sorted((root / pkg).rglob("*.py"))
                if not paths:
                    raise ValueError(f"No Python files in {pkg}")
                for path in paths:
                    name = path.relative_to(root).as_posix()
                    digest = error = ""
                    rows = []
                    try:
                        data = path.read_bytes()
                        digest = hashlib.sha256(data).hexdigest()
                        encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
                        rows = scan(data.decode(encoding))
                    except (SyntaxError, UnicodeError, OSError, RecursionError) as exc:
                        error = str(exc)
                    db.execute("INSERT INTO files VALUES(?,?,?,?)", (name,pkg,digest,error))
                    for row in rows:
                        db.execute("""INSERT INTO handlers VALUES(:path,:line,:end_line,
                            :scope,:star,:caught,:kind,:broad,:pass_only,:has_raise,
                            :raise_lines)""", dict(row, path=name))

    def export(self):
        for name, sql in [
            ("files","SELECT * FROM files ORDER BY path"),
            ("handlers","SELECT * FROM handlers ORDER BY path,line"),
            ("summary",SUMMARY)]:
            cursor = self.db.execute(sql)
            with (self.out / (name+".csv")).open("w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow([c[0] for c in cursor.description])
                writer.writerows(cursor)
        errors = self.db.execute("SELECT count(*) FROM files WHERE error<>''").fetchone()[0]
        meta = dict(python=platform.python_version(), implementation=platform.python_implementation(),
                    sqlite=sqlite3.sqlite_version, errors=errors)
        (self.out/"run.json").write_text(json.dumps(meta,indent=2), encoding="utf8")
        return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(sysconfig.get_path("stdlib")))
    parser.add_argument("--packages", nargs="+", default=PACKAGES)
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args()
    if any(not pkg.isidentifier() for pkg in args.packages):
        parser.error("Use immediate package names under --root")
    store = qwerty(args.out)
    try:
        store.build(args.root, args.packages)
        errors = store.export()
        for row in store.db.execute(SUMMARY):
            print(*row)
        print("Errors:",errors)
        return int(bool(errors))
    finally:
        store.db.close()


if __name__ == "__main__":
    raise SystemExit(main())
