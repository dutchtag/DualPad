"""Translation checks: every text in the code has an English and a Turkish translation with the
same {placeholders}, and no function hides the t() translation function behind a local variable."""

import ast
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from dualpad.core import i18n  # noqa: E402

SOURCE_DIRS = [os.path.join(ROOT, "dualpad", "core"), os.path.join(ROOT, "dualpad", "ui")]


def source_files():
    for d in SOURCE_DIRS:
        for f in sorted(os.listdir(d)):
            if f.endswith(".py") and not f.startswith("i18n_"):
                yield os.path.join(d, f)


def marked_texts():
    """All literal texts passed to t() or N_() anywhere in the code: {text: [file:line, ...]}."""
    found = {}
    for path in source_files():
        tree = ast.parse(_read(path))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("t", "N_")
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                found.setdefault(node.args[0].value, []).append(f"{os.path.basename(path)}:{node.lineno}")
    return found


def _read(path):
    with open(path, encoding="utf-8-sig") as fh:
        return fh.read()


def _own_scope(fn):
    """Nodes that belong to this function's own scope (not nested functions, lambdas or comprehensions)."""
    scoped = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp,
              ast.GeneratorExp)
    stack = list(ast.iter_child_nodes(fn))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, scoped):
            stack.extend(ast.iter_child_nodes(node))


def placeholders(s):
    return sorted(re.findall(r"\{(\w*)\}", s))


class TranslationTests(unittest.TestCase):
    def test_every_text_is_translated(self):
        table = i18n._load()
        missing = {k: v for k, v in marked_texts().items() if k not in table}
        self.assertFalse(missing, "Zonder vertaling:\n" + "\n".join(f"  {v[0]}: {k!r}" for k, v in
                                                                        sorted(missing.items(), key=lambda x: x[1])))

    def test_translations_are_complete_and_keep_placeholders(self):
        problems = []
        for nl, langs in i18n._load().items():
            for code in ("en", "tr"):
                txt = langs[code]
                if not txt or not txt.strip():
                    problems.append(f"{code} leeg: {nl!r}")
                elif placeholders(txt) != placeholders(nl):
                    problems.append(f"{code} placeholders {placeholders(txt)} != {placeholders(nl)}: {nl!r}")
        self.assertFalse(problems, "\n".join(problems))

    def test_no_duplicate_keys(self):
        from dualpad.core import i18n_core, i18n_solutions, i18n_ui
        seen, dupes = set(), []
        for mod in (i18n_core, i18n_ui, i18n_solutions):
            for nl, _en, _tr in mod.STRINGS:
                if nl in seen:
                    dupes.append(nl)
                seen.add(nl)
        self.assertFalse(dupes, f"Dubbele sleutels: {dupes}")

    def test_t_formats_and_falls_back(self):
        i18n.set_language("en")
        try:
            self.assertEqual(i18n.t("Nog niet in de tabel {x}", x=1), "Nog niet in de tabel 1")
        finally:
            i18n.set_language("nl")
            i18n.misses.clear()


class ShadowingTests(unittest.TestCase):
    def test_no_function_uses_t_as_local_variable(self):
        """`for t in …` or `t = …` inside a function that calls t() makes every t() call there crash."""
        problems = []
        for path in source_files():
            tree = ast.parse(_read(path))
            for fn in ast.walk(tree):
                if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                own = list(_own_scope(fn))
                calls_t = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "t"
                              for n in own)
                binds_t = any(isinstance(n, ast.Name) and n.id == "t" and isinstance(n.ctx, ast.Store)
                              for n in own) or any(a.arg == "t" for a in fn.args.args)
                if calls_t and binds_t:
                    problems.append(f"{os.path.basename(path)}:{fn.lineno} {fn.name}")
        self.assertFalse(problems, "t() verborgen door lokale variabele in: " + ", ".join(problems))

    def test_no_translation_at_import_time(self):
        """t() at module or class level runs once at import, so a language switch would not apply."""
        problems = []
        for path in source_files():
            tree = ast.parse(_read(path))
            parents = {}
            for node in ast.walk(tree):
                for ch in ast.iter_child_nodes(node):
                    parents[ch] = node
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "t":
                    p, inside = parents.get(node), False
                    while p is not None:
                        if isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                            # default argument values are evaluated at definition time
                            if isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
                                    node is d or node in ast.walk(d) for d in p.args.defaults):
                                break
                            inside = True
                            break
                        p = parents.get(p)
                    if not inside:
                        problems.append(f"{os.path.basename(path)}:{node.lineno}")
        self.assertFalse(problems, "t() buiten een functie (gebruik N_): " + ", ".join(problems))


if __name__ == "__main__":
    unittest.main()
