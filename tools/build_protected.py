#!/usr/bin/env python3
"""
Protected Build Pipeline for Cheating Mommy.

Stages source files into build/protected_stage/, performs AST docstring stripping
and rolling-XOR zlib string encryption, compiles core/server/vision/input/ui/device/launcher
modules to native Windows .pyd extensions via Cython + MSVC, protects web UI assets,
and invokes PyInstaller while preserving --noconsole / --console subsystems.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import json
import os
import random
import re
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

CYTHON_TARGETS: tuple[str, ...] = (
    "defaults.py",
    "core/config.py",
    "core/credentials.py",
    "core/context.py",
    "core/logger.py",
    "core/security.py",
    "core/_app_main.py",
    "server/prompts.py",
    "server/schemas.py",
    "server/client_cloud.py",
    "server/client_deepseek.py",
    "server/client_gemini.py",
    "server/engine.py",
    "vision/capture.py",
    "vision/matcher.py",
    "vision/mouse_clicker.py",
    "vision/mousemovement.py",
    "vision/normalizer.py",
    "vision/ocr_engine.py",
    "input/bindings.py",
    "input/click_tracker.py",
    "input/external_triggers.py",
    "input/listener.py",
    "input/typer.py",
    "ui/context_window.py",
    "ui/overlay.py",
    "ui/qr_popup.py",
    "ui/stealth.py",
    "ui/styles.py",
    "device/server.py",
    "launcher/api.py",
)

KEEP_RAW_ANNOTATIONS_TARGETS: set[str] = {
    "device/server.py",
    "launcher/api.py",
}

EXPLICIT_HIDDEN_IMPORTS: tuple[str, ...] = (
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "pynput.keyboard._win32",
    "pynput.mouse._win32",
    "google.genai",
    "google.genai.types",
    "PIL.Image",
    "PIL.ImageGrab",
    "PIL.ImageDraw",
    "PIL.ImageOps",
    "PIL.ImageEnhance",
    "ctypes.wintypes",
    "tkinter",
    "tkinter.font",
    "segno",
    "websockets",
    "http.server",
    "zlib",
    "base64",
    "getpass",
)

COPY_PACKAGES: tuple[str, ...] = (
    "core",
    "server",
    "device",
    "vision",
    "input",
    "ui",
    "launcher",
)

COPY_ROOT_FILES: tuple[str, ...] = (
    "defaults.py",
    "main.py",
    "mommy_tool.py",
    "app.txt",
    "icon.ico",
)


def _ignore_copy(_dir: str, names: list[str]) -> set[str]:
    """Filters out caches, local captures, logs, and sketches from staging copy."""
    ignored_names = {"__pycache__", "captures", "logs", "sketches", "server_2.py"}
    out = set()
    for name in names:
        if name in ignored_names or name.endswith((".pyc", ".pyo")):
            out.add(name)
    return out


def resolve_build_dev_key_hash(repo_root: Path) -> str:
    """Extracts the developer key matching APP_VERSION from dev_keys.json and returns its SHA-256 hash."""
    app_txt = repo_root / "app.txt"
    app_version = "2.1.0"
    if app_txt.is_file():
        for line in app_txt.read_text(encoding="utf-8").splitlines():
            raw = line.strip()
            if not raw or raw.startswith("#") or "=" not in raw:
                continue
            k, v = raw.split("=", 1)
            if k.strip().upper() == "APP_VERSION" and v.strip():
                app_version = v.strip()
                break

    dev_keys_file = repo_root / "dev_keys.json"
    if not dev_keys_file.is_file():
        dev_keys_file = repo_root / "dev_keys.txt"
    if not dev_keys_file.is_file():
        raise RuntimeError(f"Missing dev_keys.json; cannot resolve developer unlock key for version {app_version}.")

    raw_text = dev_keys_file.read_text(encoding="utf-8").strip()
    mapping: dict[str, str] = {}
    try:
        data = json.loads(raw_text)
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict):
                    ver = str(item.get("version", "")).strip()
                    key = str(item.get("key", "")).strip()
                    if ver and key:
                        mapping[ver] = key
        elif isinstance(data, dict):
            if "version" in data and "key" in data:
                ver = str(data.get("version", "")).strip()
                key = str(data.get("key", "")).strip()
                if ver and key:
                    mapping[ver] = key
            else:
                for k, v in data.items():
                    ver = str(k).strip()
                    key = str(v).strip()
                    if ver and key:
                        mapping[ver] = key
    except json.JSONDecodeError:
        pattern = re.compile(
            r"\{\s*['\"]?version['\"]?\s*:\s*(?:\{([^}]*)\}|['\"]([^'\"]*)['\"]|([^,\r\n}]+))\s*,\s*"
            r"['\"]?key['\"]?\s*:\s*(?:\{([^}]*)\}|['\"]([^'\"]*)['\"]|([^,\r\n}]+))\s*,?\s*\}",
            re.IGNORECASE | re.DOTALL,
        )
        for match in pattern.finditer(raw_text):
            ver = (match.group(1) or match.group(2) or match.group(3) or "").strip()
            key = (match.group(4) or match.group(5) or match.group(6) or "").strip()
            if ver and key:
                mapping[ver] = key

    base_version = app_version.split(" - ")[0].strip()
    matched_key = mapping.get(app_version) or mapping.get(base_version)
    if not matched_key:
        raise RuntimeError(f"No developer key entry found in {dev_keys_file.name} for version {app_version!r}.")

    dev_hash = hashlib.sha256(matched_key.encode("utf-8")).hexdigest().lower()
    print(f"      [Build] Loaded developer unlock key hash for version {app_version}", flush=True)
    return dev_hash


def stage_sources(repo_root: Path, stage_dir: Path, dev_key_hash: str = "") -> None:
    """Copies project source packages and entrypoints to a clean staging directory."""
    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    stage_dir.mkdir(parents=True, exist_ok=True)

    for pkg in COPY_PACKAGES:
        src = repo_root / pkg
        dst = stage_dir / pkg
        if src.is_dir():
            shutil.copytree(src, dst, ignore=_ignore_copy)

    for filename in COPY_ROOT_FILES:
        src = repo_root / filename
        if src.is_file():
            shutil.copy2(src, stage_dir / filename)

    # Never copy dev_keys files into staging
    (stage_dir / "dev_keys.json").unlink(missing_ok=True)
    (stage_dir / "dev_keys.txt").unlink(missing_ok=True)

    # Bake only the active version's SHA-256 hash into staged core/config.py
    if dev_key_hash:
        staged_cfg = stage_dir / "core" / "config.py"
        cfg_text = staged_cfg.read_text(encoding="utf-8")
        placeholder = 'BAKED_DEV_KEY_HASH: str = ""'
        if placeholder not in cfg_text:
            raise RuntimeError("Could not locate BAKED_DEV_KEY_HASH placeholder in staged core/config.py")
        staged_cfg.write_text(
            cfg_text.replace(placeholder, f'BAKED_DEV_KEY_HASH: str = "{dev_key_hash}"', 1),
            encoding="utf-8",
        )

    # Exclude cloud/host-only server files from desktop client builds
    for cloud_only in ("main.py", "requirements.txt", "deploy.md"):
        cloud_path = stage_dir / "server" / cloud_only
        if cloud_path.exists():
            cloud_path.unlink()

    # Ensure device package is recognized by Cython and PyInstaller
    device_init = stage_dir / "device" / "__init__.py"
    if device_init.parent.is_dir() and not device_init.exists():
        device_init.write_text("", encoding="utf-8")

    # Move main.py logic into core/_app_main.py so it compiles into a native .pyd
    stage_main = stage_dir / "main.py"
    app_main_dst = stage_dir / "core" / "_app_main.py"
    shutil.copy2(stage_main, app_main_dst)

    stage_main.write_text(
        "from __future__ import annotations\n"
        "import sys\n"
        "from core.security import enforce_runtime_security\n"
        "from core._app_main import main\n\n"
        "if __name__ == '__main__':\n"
        "    enforce_runtime_security()\n"
        "    sys.exit(main())\n",
        encoding="utf-8",
    )


def _is_importable_module(mod_name: str, stage_dir: Path) -> bool:
    """Returns True if mod_name corresponds to a real Python module or package."""
    if not mod_name or mod_name.startswith("__"):
        return False
    parts = mod_name.split(".")
    stage_pkg = stage_dir.joinpath(*parts)
    stage_py = stage_dir.joinpath(*parts[:-1], f"{parts[-1]}.py")
    if stage_pkg.is_dir() or stage_py.is_file():
        return True
    try:
        return importlib.util.find_spec(mod_name) is not None
    except (ModuleNotFoundError, ValueError, AttributeError):
        return False


def discover_hidden_imports(stage_dir: Path) -> list[str]:
    """Parses AST of staged .py files to collect all hidden imports needed by PyInstaller."""
    candidates: set[str] = set(EXPLICIT_HIDDEN_IMPORTS)

    for target in CYTHON_TARGETS:
        mod_name = target[:-3].replace("/", ".")
        candidates.add(mod_name)

    for py_path in stage_dir.rglob("*.py"):
        rel = py_path.relative_to(stage_dir)
        pkg_parts = list(rel.parts[:-1])
        try:
            tree = ast.parse(py_path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    candidates.add(alias.name)
                    candidates.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                if node.level > 0:
                    base_parts = pkg_parts[: len(pkg_parts) - node.level + 1]
                    base_mod = ".".join(p for p in base_parts if p)
                    full_base = f"{base_mod}.{node.module}" if (base_mod and node.module) else (base_mod or node.module or "")
                else:
                    full_base = node.module or ""

                if not full_base or full_base == "__future__":
                    continue
                candidates.add(full_base)
                candidates.add(full_base.split(".")[0])
                for alias in node.names:
                    if alias.name != "*":
                        candidates.add(f"{full_base}.{alias.name}")

    sys.path.insert(0, str(stage_dir))
    try:
        verified: list[str] = []
        for mod in sorted(candidates):
            if _is_importable_module(mod, stage_dir):
                verified.append(mod)
        return verified
    finally:
        if sys.path and sys.path[0] == str(stage_dir):
            sys.path.pop(0)


def _strip_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
    """Removes a leading string literal docstring statement from an AST body."""
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        trimmed = body[1:]
        return trimmed if trimmed else [ast.Pass()]
    return body


def _strip_future_annotations(body: list[ast.stmt]) -> list[ast.stmt]:
    """Removes 'from __future__ import annotations' nodes so runtime type objects persist."""
    cleaned: list[ast.stmt] = []
    for stmt in body:
        if isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__":
            remaining = [alias for alias in stmt.names if alias.name != "annotations"]
            if remaining:
                stmt.names = remaining
                cleaned.append(stmt)
            continue
        cleaned.append(stmt)
    return cleaned


class _StringEncryptor(ast.NodeTransformer):
    """AST transformer that strips docstrings and encrypts string constants via zlib + rolling XOR."""

    def __init__(self, key: int) -> None:
        super().__init__()
        self.key = key
        self._in_annotation = False
        self.encrypted_count = 0

    @staticmethod
    def _should_encrypt(text: str) -> bool:
        if len(text) < 3:
            return False
        if text.startswith("__") and text.endswith("__"):
            return False
        return True

    def _make_decrypt_call(self, text: str) -> ast.Call:
        compressed = zlib.compress(text.encode("utf-8"), level=9)
        masked = [
            ast.Constant(value=(byte ^ ((self.key + idx * 7) & 0xFF)))
            for idx, byte in enumerate(compressed)
        ]
        self.encrypted_count += 1
        return ast.Call(
            func=ast.Name(id="_cm_s", ctx=ast.Load()),
            args=[
                ast.Tuple(elts=masked, ctx=ast.Load()),
                ast.Constant(value=self.key),
            ],
            keywords=[],
        )

    def _visit_annotation(self, node: ast.AST | None) -> ast.AST | None:
        if node is None:
            return None
        prev = self._in_annotation
        self._in_annotation = True
        try:
            return self.visit(node)
        finally:
            self._in_annotation = prev

    def visit_Module(self, node: ast.Module) -> ast.Module:
        node.body = _strip_docstring(node.body)
        self.generic_visit(node)
        return node

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        node.body = _strip_docstring(node.body)
        self.generic_visit(node)
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        node.body = _strip_docstring(node.body)
        node.returns = self._visit_annotation(node.returns)
        node.args = self.visit(node.args)
        node.decorator_list = [self.visit(d) for d in node.decorator_list]
        node.body = [self.visit(s) for s in node.body]
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AsyncFunctionDef:
        node.body = _strip_docstring(node.body)
        node.returns = self._visit_annotation(node.returns)
        node.args = self.visit(node.args)
        node.decorator_list = [self.visit(d) for d in node.decorator_list]
        node.body = [self.visit(s) for s in node.body]
        return node

    def visit_arg(self, node: ast.arg) -> ast.arg:
        node.annotation = self._visit_annotation(node.annotation)
        return node

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AnnAssign:
        node.target = self.visit(node.target)
        node.annotation = self._visit_annotation(node.annotation)
        if node.value is not None:
            node.value = self.visit(node.value)
        return node

    def visit_FormattedValue(self, node: ast.FormattedValue) -> ast.FormattedValue:
        node.value = self.visit(node.value)
        # Do not alter format_spec literals
        return node

    def visit_JoinedStr(self, node: ast.JoinedStr) -> ast.JoinedStr:
        new_values: list[ast.expr] = []
        for item in node.values:
            if (
                not self._in_annotation
                and isinstance(item, ast.Constant)
                and isinstance(item.value, str)
                and self._should_encrypt(item.value)
            ):
                new_values.append(
                    ast.FormattedValue(
                        value=self._make_decrypt_call(item.value),
                        conversion=-1,
                        format_spec=None,
                    )
                )
            else:
                new_values.append(self.visit(item))
        node.values = new_values
        return node

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        if (
            not self._in_annotation
            and isinstance(node.value, str)
            and self._should_encrypt(node.value)
        ):
            return self._make_decrypt_call(node.value)
        return node


def _inject_string_decoder(tree: ast.Module) -> None:
    """Inserts the runtime string decoder helper right after any __future__ imports."""
    helper_src = (
        "import zlib as _cm_z\n"
        "def _cm_s(d, k):\n"
        "    b = bytearray(len(d))\n"
        "    for i, v in enumerate(d):\n"
        "        b[i] = v ^ ((k + i * 7) & 255)\n"
        "    return _cm_z.decompress(b).decode('utf-8')\n"
    )
    helper_stmts = ast.parse(helper_src).body
    insert_idx = 0
    for idx, stmt in enumerate(tree.body):
        if isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__":
            insert_idx = idx + 1
        else:
            break
    tree.body[insert_idx:insert_idx] = helper_stmts


def obfuscate_staged_python(stage_dir: Path, rng: random.Random) -> int:
    """Applies AST docstring removal and string encryption to all Cython target files."""
    total_encrypted = 0
    for rel_target in CYTHON_TARGETS:
        py_path = stage_dir / rel_target
        if not py_path.is_file():
            raise FileNotFoundError(f"Expected staged target missing: {py_path}")

        src = py_path.read_text(encoding="utf-8")
        tree = ast.parse(src, filename=str(py_path))

        if rel_target in KEEP_RAW_ANNOTATIONS_TARGETS:
            tree.body = _strip_future_annotations(tree.body)

        key = rng.randint(17, 241)
        encryptor = _StringEncryptor(key=key)
        tree = encryptor.visit(tree)

        if encryptor.encrypted_count > 0:
            _inject_string_decoder(tree)

        ast.fix_missing_locations(tree)
        transformed = ast.unparse(tree)
        compile(transformed, str(py_path), "exec")
        py_path.write_text(transformed + "\n", encoding="utf-8")
        total_encrypted += encryptor.encrypted_count

    return total_encrypted


def compile_cython_extensions(stage_dir: Path) -> None:
    """Compiles target modules to native .pyd binaries via Cython + MSVC and removes raw .py/.c."""
    setup_script = stage_dir / "_setup_cython.py"
    target_list_repr = repr(list(CYTHON_TARGETS))

    setup_code = (
        "from setuptools import Extension, setup\n"
        "from Cython.Build import cythonize\n\n"
        f"targets = {target_list_repr}\n"
        "extensions = [\n"
        "    Extension(t[:-3].replace('/', '.'), [t])\n"
        "    for t in targets\n"
        "]\n"
        "setup(\n"
        "    name='cm_protected',\n"
        "    ext_modules=cythonize(\n"
        "        extensions,\n"
        "        compiler_directives={\n"
        "            'language_level': '3',\n"
        "            'binding': True,\n"
        "            'emit_code_comments': False,\n"
        "            'always_allow_keywords': True,\n"
        "        },\n"
        "    ),\n"
        ")\n"
    )
    setup_script.write_text(setup_code, encoding="utf-8")

    cmd = [sys.executable, str(setup_script), "build_ext", "--inplace"]
    subprocess.run(cmd, cwd=str(stage_dir), check=True)

    # Remove setup script, Cython build artifacts, generated .c files, and original .py targets
    setup_script.unlink(missing_ok=True)
    cy_build_dir = stage_dir / "build"
    if cy_build_dir.exists():
        shutil.rmtree(cy_build_dir)

    for rel_target in CYTHON_TARGETS:
        py_path = stage_dir / rel_target
        c_path = py_path.with_suffix(".c")
        py_path.unlink(missing_ok=True)
        c_path.unlink(missing_ok=True)

        # Verify corresponding .pyd was built
        pyd_matches = list(py_path.parent.glob(f"{py_path.stem}*.pyd"))
        if not pyd_matches:
            raise RuntimeError(f"Expected compiled .pyd missing for {rel_target}")


def _strip_js_comments_preserve_code(js_text: str) -> str:
    """Lexes JS source to remove comments safely without corrupting strings, templates, or regexes."""
    out: list[str] = []
    n = len(js_text)
    i = 0
    last_sig = ""  # Last non-whitespace character or keyword hint

    def update_sig(ch: str) -> None:
        nonlocal last_sig
        if not ch.isspace():
            last_sig = ch

    while i < n:
        ch = js_text[i]
        nxt = js_text[i + 1] if i + 1 < n else ""

        # String literals or template literals
        if ch in ("'", '"', "`"):
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = js_text[i]
                out.append(c)
                if c == "\\" and i + 1 < n:
                    out.append(js_text[i + 1])
                    i += 2
                    continue
                if c == quote:
                    i += 1
                    break
                i += 1
            last_sig = quote
            continue

        # Comments starting with /
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and js_text[i] != "\n":
                i += 1
            continue

        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (js_text[i] == "*" and js_text[i + 1] == "/"):
                i += 1
            i += 2
            continue

        # Regex literal heuristic: follows operator/punctuation/return
        if ch == "/" and last_sig in ("", "(", "=", "[", ",", ":", ";", "!", "?", "{", "}", "&", "|", "~", "^", "+", "-", "*", "n"):
            # Confirm 'n' only triggers after 'return ' when applicable
            prev_word = "".join(out[-7:]).strip()
            if last_sig != "n" or prev_word.endswith("return"):
                out.append(ch)
                i += 1
                in_class = False
                while i < n:
                    c = js_text[i]
                    out.append(c)
                    if c == "\\" and i + 1 < n:
                        out.append(js_text[i + 1])
                        i += 2
                        continue
                    if c == "[":
                        in_class = True
                    elif c == "]":
                        in_class = False
                    elif c == "/" and not in_class:
                        i += 1
                        break
                    i += 1
                last_sig = ")"
                continue

        out.append(ch)
        update_sig(ch)
        i += 1

    # Collapse redundant leading/trailing spaces and blank lines while keeping newlines for ASI safety
    lines = [re.sub(r"[ \t]+", " ", line.strip()) for line in "".join(out).splitlines()]
    return "\n".join(line for line in lines if line)


def _strip_css_comments(css_text: str) -> str:
    """Removes CSS comments safely outside string literals and collapses blank lines."""
    out: list[str] = []
    n = len(css_text)
    i = 0
    while i < n:
        ch = css_text[i]
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = css_text[i]
                out.append(c)
                if c == "\\" and i + 1 < n:
                    out.append(css_text[i + 1])
                    i += 2
                    continue
                if c == quote:
                    i += 1
                    break
                i += 1
            continue
        if ch == "/" and i + 1 < n and css_text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (css_text[i] == "*" and css_text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1

    lines = [re.sub(r"[ \t]+", " ", line.strip()) for line in "".join(out).splitlines()]
    return "\n".join(line for line in lines if line)


def protect_web_assets(stage_dir: Path, dev_key_hash: str = "") -> None:
    """Adds runtime DevTools guard to app.js and minifies HTML/CSS/JS inside staged web dir."""
    web_dir = stage_dir / "launcher" / "web"
    if not web_dir.is_dir():
        return

    anti_devtools_js = (
        "(function(){"
        "document.addEventListener('contextmenu',function(e){e.preventDefault();});"
        "document.addEventListener('keydown',function(e){"
        "var k=(e.key||'').toLowerCase();"
        "if(k==='f12'||e.keyCode===123){e.preventDefault();return false;}"
        "if(e.ctrlKey&&e.shiftKey&&(k==='i'||k==='j'||k==='c')){e.preventDefault();return false;}"
        "if(e.ctrlKey&&k==='u'){e.preventDefault();return false;}"
        "});"
        "})();\n"
    )

    app_js = web_dir / "app.js"
    if app_js.is_file():
        js_src = app_js.read_text(encoding="utf-8")
        if dev_key_hash:
            js_src = js_src.replace("'__CM_DEV_KEY_HASH__'", f"'{dev_key_hash}'")
        stripped_js = _strip_js_comments_preserve_code(js_src)
        app_js.write_text(anti_devtools_js + stripped_js, encoding="utf-8")
        node_bin = shutil.which("node")
        if node_bin:
            subprocess.run([node_bin, "--check", str(app_js)], check=True)

    styles_css = web_dir / "styles.css"
    if styles_css.is_file():
        stripped_css = _strip_css_comments(styles_css.read_text(encoding="utf-8"))
        styles_css.write_text(stripped_css, encoding="utf-8")

    index_html = web_dir / "index.html"
    if index_html.is_file():
        html = index_html.read_text(encoding="utf-8")
        html = re.sub(r"<!--[\s\S]*?-->", "", html)
        lines = [re.sub(r"[ \t]+", " ", line.strip()) for line in html.splitlines()]
        index_html.write_text("\n".join(line for line in lines if line), encoding="utf-8")

    # Exclude internal DESIGN markdown from packaged launcher assets
    design_md = web_dir / "DESIGN.md"
    if design_md.is_file():
        design_md.unlink()


def build_executables(
    stage_dir: Path,
    dist_dir: Path,
    work_dir: Path,
    app_name: str,
    hidden_imports: list[str],
) -> None:
    """Runs PyInstaller against the protected staging tree for all 4 executables."""
    dist_dir.mkdir(parents=True, exist_ok=True)
    spec_dir = work_dir / "specs"
    spec_dir.mkdir(parents=True, exist_ok=True)

    hi_flags: list[str] = []
    for mod in hidden_imports:
        hi_flags.extend(["--hidden-import", mod])

    common = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--clean",
        "--noconfirm",
        "--paths",
        str(stage_dir),
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(work_dir),
        "--specpath",
        str(spec_dir),
    ]

    app_txt = str(stage_dir / "app.txt")
    main_ico = str(stage_dir / "icon.ico")
    launcher_ico = str(stage_dir / "launcher" / "launcher_icon.ico")
    launcher_web = str(stage_dir / "launcher" / "web")

    targets: list[tuple[str, list[str]]] = [
        (
            f"{app_name}.exe (GUI, --noconsole)",
            common
            + [
                "--noconsole",
                "--icon",
                main_ico,
                "--name",
                app_name,
                "--add-data",
                f"{app_txt};.",
            ]
            + hi_flags
            + ["main.py"],
        ),
        (
            f"{app_name}_console.exe (CLI, --console)",
            common
            + [
                "--console",
                "--icon",
                main_ico,
                "--name",
                f"{app_name}_console",
                "--add-data",
                f"{app_txt};.",
            ]
            + hi_flags
            + ["main.py"],
        ),
        (
            "Mommy Tool.exe (CLI, --console)",
            common
            + [
                "--console",
                "--icon",
                main_ico,
                "--name",
                "Mommy Tool",
                "--add-data",
                f"{app_txt};.",
            ]
            + hi_flags
            + ["mommy_tool.py"],
        ),
        (
            f"{app_name} Launcher.exe (GUI, --noconsole)",
            common
            + [
                "--noconsole",
                "--icon",
                launcher_ico,
                "--name",
                f"{app_name} Launcher",
                "--add-data",
                f"{launcher_web};launcher\\web",
                "--add-data",
                f"{launcher_ico};launcher",
                "--add-data",
                f"{app_txt};.",
            ]
            + hi_flags
            + [r"launcher\main.py"],
        ),
    ]

    for label, cmd in targets:
        print(f"\n[PyInstaller] Building {label}...", flush=True)
        subprocess.run(cmd, cwd=str(stage_dir), check=True)


def compile_update_credentials_tool(repo_root: Path, dev_key_hash: str) -> None:
    """Recompiles tools/update_credentials.exe with the active version's SHA-256 developer hash baked in."""
    gpp = shutil.which("g++")
    cpp_src = repo_root / "tools" / "update_credentials.cpp"
    out_exe = repo_root / "tools" / "update_credentials.exe"
    if not gpp or not cpp_src.is_file():
        return

    cmd = [
        gpp,
        "-std=c++17",
        "-O3",
        "-s",
        "-fvisibility=hidden",
        "-fno-ident",
        "-ffunction-sections",
        "-fdata-sections",
        "-Wl,--gc-sections",
        "-Wl,--strip-all",
        "-static",
        "-static-libgcc",
        "-static-libstdc++",
        f"-DBAKED_DEV_KEY_HASH={dev_key_hash}",
        "-o",
        str(out_exe),
        str(cpp_src),
        "-lcrypt32",
        "-ladvapi32",
    ]
    print("      [Build] Baking active developer key hash into tools/update_credentials.exe...", flush=True)
    subprocess.run(cmd, cwd=str(repo_root), check=True)


def write_clean_default_config(repo_root: Path, dist_dir: Path) -> Path:
    """Writes a clean default config_default.json into dist/ for installer packaging."""
    repo_str = str(repo_root)
    if repo_str not in sys.path:
        sys.path.insert(0, repo_str)
    from core.config import default_config

    dist_dir.mkdir(parents=True, exist_ok=True)
    out_path = dist_dir / "config_default.json"
    out_path.write_text(json.dumps(default_config(), indent=2) + "\n", encoding="utf-8")
    print(f"      [Build] Exported clean installer defaults -> {out_path.name}", flush=True)
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Build hardened Cheating Mommy binaries.")
    parser.add_argument("--app-name", default="Cheating Mommy", help="Target application name.")
    parser.add_argument("--seed", type=int, default=None, help="Optional RNG seed for string masking.")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    stage_dir = repo_root / "build" / "protected_stage"
    dist_dir = repo_root / "dist"
    work_dir = repo_root / "build" / "pyi_work"

    print(f"[1/6] Staging sources to {stage_dir}...", flush=True)
    dev_key_hash = resolve_build_dev_key_hash(repo_root)
    compile_update_credentials_tool(repo_root, dev_key_hash)
    stage_sources(repo_root, stage_dir, dev_key_hash)

    print("[2/6] Discovering AST imports across staged modules...", flush=True)
    hidden_imports = discover_hidden_imports(stage_dir)
    print(f"      Collected {len(hidden_imports)} hidden imports.", flush=True)

    print("[3/6] Stripping docstrings & encrypting string literals via AST...", flush=True)
    rng = random.Random(args.seed)
    count = obfuscate_staged_python(stage_dir, rng)
    print(f"      Encrypted {count} string literals across {len(CYTHON_TARGETS)} modules.", flush=True)

    print("[4/6] Compiling target modules to native .pyd binaries (Cython + MSVC)...", flush=True)
    compile_cython_extensions(stage_dir)

    print("[5/6] Hardening and minifying launcher web assets...", flush=True)
    protect_web_assets(stage_dir, dev_key_hash)

    print("[6/6] Packaging executables via PyInstaller...", flush=True)
    build_executables(stage_dir, dist_dir, work_dir, args.app_name, hidden_imports)
    write_clean_default_config(repo_root, dist_dir)

    print("\n[OK] Protected build completed successfully!", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
