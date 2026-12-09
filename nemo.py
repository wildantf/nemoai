#!/usr/bin/env python3
"""Nemo Agent v3.0: Always-On Split-Pane CLI dengan Estetika Antigravity, Live Steering & Skill Manager."""
import difflib, html, json, os, queue, re, shutil, signal, subprocess, sys, threading, time, urllib.request
from pathlib import Path
from openai import OpenAI

# Prompt_toolkit untuk Split-Pane TUI, Always-On Input, & Arrow-Key Menu
from prompt_toolkit import Application
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.document import Document
from prompt_toolkit.formatted_text import HTML, to_formatted_text
from prompt_toolkit.history import FileHistory
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import HSplit, Layout, Window
from prompt_toolkit.layout.controls import BufferControl, FormattedTextControl
from prompt_toolkit.layout.dimension import Dimension as D
from prompt_toolkit.layout.margins import ScrollbarMargin
from prompt_toolkit.styles import Style as PTStyle
from prompt_toolkit.widgets import Frame

# ==================== KONFIGURASI & PATH ====================
HOME = Path.home() / ".nemo-agent"
CFG = HOME / "config.json"
MODELS_CACHE = HOME / "models_cache.json"
SKILLS = HOME / "skills"
ROOT = Path.cwd().resolve()
MEMORY = HOME / "memory.md"
SESSIONS = HOME / "sessions"

DEFAULTS = {
    "api_key": "",
    "base_url": "https://integrate.api.nvidia.com/v1",
    "model": "nvidia/nemotron-3-ultra-550b-a55b",
    "theme": "antigravity",
    "show_thinking": True,
    "limit_mode": "ask",   # "ask" | "cooldown" | "switch"
    "agent_mode": "act",   # "act" | "plan"
    "cooldown_sec": 60,
    "max_steps": 60,
}

FALLBACK_PRESETS = [
    "nvidia/nemotron-3-ultra-550b-a55b",
    "nvidia/nemotron-3-super-120b-a12b",
    "nvidia/llama-3.3-nemotron-super-49b-v1",
    "nvidia/llama-3.1-nemotron-70b-instruct",
]

DEAD_MODELS = set()

STARTER = {
    "debugging": "Cari akar masalah bug\nReproduksi dulu, baca error lengkap, buat hipotesis, uji satu per satu, perbaiki akar masalah, jalankan ulang tes.",
    "code-review": "Review kode\nCek berurutan: kebenaran, keamanan, edge case, performa, keterbacaan. Sebutkan file dan baris.",
    "testing": "Menulis tes\nIkuti framework yang sudah ada. Tes perilaku, kasus batas, dan kasus gagal. Jalankan tesnya.",
    "planning": "Merencanakan fitur besar\nBaca kode terkait, tulis todo kecil, kerjakan bertahap, verifikasi tiap tahap.",
}

# ==================== SISTEM TEMA ANTIGRAVITY ====================
THEMES = {
    "antigravity": {
        "desc": "Sleek Dark & Indigo/Cyan (Default Antigravity)",
        "primary": "#7aa2f7",
        "secondary": "#bb9af7",
        "accent": "#2ac3de",
        "muted": "#565f89",
        "thinking": "#7dcfff",
        "border": "#3b4261",
        "success": "#9ece6a",
        "warning": "#e0af68",
        "error": "#f7768e",
        "bg_bar": "#1a1b26",
        "fg_bar": "#a9b1d6",
    },
    "emerald": {
        "desc": "Matrix / Terminal Emerald Minimalist",
        "primary": "#10b981",
        "secondary": "#34d399",
        "accent": "#6ee7b7",
        "muted": "#6b7280",
        "thinking": "#6ee7b7",
        "border": "#065f46",
        "success": "#34d399",
        "warning": "#fbbf24",
        "error": "#f87171",
        "bg_bar": "#064e3b",
        "fg_bar": "#ecfdf5",
    },
    "sunset": {
        "desc": "Warm Amber & Rose Neon",
        "primary": "#f59e0b",
        "secondary": "#f43f5e",
        "accent": "#fb7185",
        "muted": "#78716c",
        "thinking": "#fcd34d",
        "border": "#57534e",
        "success": "#4ade80",
        "warning": "#fb923c",
        "error": "#ef4444",
        "bg_bar": "#292524",
        "fg_bar": "#fafaf9",
    },
    "light": {
        "desc": "Clean Daylight (Untuk Terminal Terang)",
        "primary": "#2563eb",
        "secondary": "#7c3aed",
        "accent": "#0284c7",
        "muted": "#64748b",
        "thinking": "#475569",
        "border": "#cbd5e1",
        "success": "#16a34a",
        "warning": "#d97706",
        "error": "#dc2626",
        "bg_bar": "#e2e8f0",
        "fg_bar": "#1e293b",
    },
}

# ==================== STORAGE & MODEL DISCOVERY ====================
def load():
    cfg = dict(DEFAULTS)
    if CFG.exists():
        try:
            cfg.update(json.loads(CFG.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    if cfg.get("theme") not in THEMES:
        cfg["theme"] = "antigravity"
    return cfg

def save(cfg):
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = CFG.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, CFG)

def api_key(cfg):
    return cfg.get("api_key") or os.getenv("NVIDIA_API_KEY", "")

def get_valid_models(cfg, force_refresh=False):
    if not force_refresh and MODELS_CACHE.exists():
        try:
            cache = json.loads(MODELS_CACHE.read_text(encoding="utf-8"))
            if time.time() - cache.get("ts", 0) < 86400 and cache.get("models"):
                return [m for m in cache["models"] if m not in DEAD_MODELS]
        except Exception:
            pass

    key = api_key(cfg)
    if not key:
        return [m for m in FALLBACK_PRESETS if m not in DEAD_MODELS]

    try:
        client = OpenAI(base_url=cfg["base_url"], api_key=key)
        all_ids = [m.id for m in client.models.list()]
        nemotron = sorted(m for m in all_ids if "nemotron" in m.lower() and m not in DEAD_MODELS)
        if not nemotron:
            nemotron = sorted(m for m in all_ids if m not in DEAD_MODELS)[:25]
        if nemotron:
            HOME.mkdir(parents=True, exist_ok=True)
            MODELS_CACHE.write_text(json.dumps({"ts": time.time(), "models": nemotron}, indent=2), encoding="utf-8")
            return nemotron
    except Exception:
        pass

    return [m for m in FALLBACK_PRESETS if m not in DEAD_MODELS]

def init_skills():
    for name, body in STARTER.items():
        f = SKILLS / name / "SKILL.md"
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(body, encoding="utf-8")

def list_skills():
    SKILLS.mkdir(parents=True, exist_ok=True)
    items = []
    for f in sorted(SKILLS.glob("*/SKILL.md")):
        try:
            lines = f.read_text(encoding="utf-8").strip().splitlines()
            desc = lines[0] if lines else "(kosong)"
            items.append((f.parent.name, desc, f))
        except OSError:
            pass
    return items

def sanitize_skill_name(raw_name):
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", raw_name.strip().lower()).strip("-")
    return slug

# ==================== FILE, CLIPBOARD & SHELL HELPERS ====================
def safe(p):
    q = (ROOT / p).resolve()
    if q != ROOT and ROOT not in q.parents:
        raise ValueError("di luar folder proyek")
    return q

def files(pattern):
    skip = {".git", "node_modules", ".venv", "venv", "__pycache__"}
    for f in ROOT.glob(pattern):
        if f.is_file() and ROOT in f.resolve().parents and not skip & set(f.relative_to(ROOT).parts):
            yield f

def read_file(path):
    return safe(path).read_text(encoding="utf-8", errors="replace")

def glob_files(pattern):
    return "\n".join(str(f.relative_to(ROOT)) for f in files(pattern)) or "(kosong)"

def grep(regex, pattern="**/*"):
    rx, out = re.compile(regex), []
    if "/" not in pattern:
        pattern = "**/" + pattern
    for f in files(pattern):
        try:
            if f.stat().st_size > 2_000_000:
                continue
            data = f.read_bytes()
        except OSError:
            continue
        if b"\0" in data[:4096]:
            continue
        for n, line in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
            if rx.search(line):
                out.append(f"{f.relative_to(ROOT)}:{n}: {line[:200]}")
    return "\n".join(out[:200]) or "(tidak ada)"

def kill_proc(p):
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    else:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

def copy_to_clipboard(text):
    try:
        if sys.platform == "darwin":
            subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=True)
            return True
        elif os.name == "nt":
            subprocess.run(["clip"], input=text.encode("utf-16le"), check=True)
            return True
        else:
            for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
                if shutil.which(cmd[0]):
                    subprocess.run(cmd, input=text.encode("utf-8"), check=True)
                    return True
    except Exception:
        pass
    return False

def web_search(query):
    from ddgs import DDGS
    return json.dumps(list(DDGS().text(query, max_results=6)), ensure_ascii=False)

def use_skill(name):
    f = (SKILLS / name / "SKILL.md").resolve()
    if SKILLS.resolve() not in f.parents or not f.exists():
        return f"Skill '{name}' tidak ditemukan."
    return f.read_text(encoding="utf-8")

def memory():
    return MEMORY.read_text(encoding="utf-8") if MEMORY.exists() else ""

def new_id():
    return time.strftime("%Y%m%d-%H%M%S")

def save_session(sid, history):
    SESSIONS.mkdir(parents=True, exist_ok=True)
    title = next((m["content"] for m in history if m["role"] == "user"), "")[:60]
    f = SESSIONS / f"{sid}.json"
    f.write_text(json.dumps({"root": str(ROOT), "title": " ".join(title.split()), "history": history}), encoding="utf-8")
    os.chmod(f, 0o600)

def list_sessions():
    found = []
    for f in sorted(SESSIONS.glob("*.json"), reverse=True):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if data.get("root") == str(ROOT):
            found.append((f.stem, data))
    return found[:20]

def tool_schema(fn_name, desc, *params, optional=()):
    props = {p: {"type": "string"} for p in params + tuple(optional)}
    if "items" in props:
        props["items"] = {"type": "array", "items": {"type": "string"}}
    return {"type": "function", "function": {
        "name": fn_name, "description": desc,
        "parameters": {"type": "object", "properties": props, "required": list(params)}}}

TOOL_SCHEMAS = [
    tool_schema("read_file", "Baca file", "path"),
    tool_schema("write_file", "Buat/timpa file", "path", "content"),
    tool_schema("edit_file", "Ganti satu potongan teks unik", "path", "old", "new"),
    tool_schema("glob_files", "Cari file, mis. **/*.py", "pattern"),
    tool_schema("grep", "Cari regex di isi file", "regex", optional=("pattern",)),
    tool_schema("bash", "Jalankan perintah shell", "command"),
    tool_schema("web_search", "Cari di web", "query"),
    tool_schema("web_fetch", "Ambil isi halaman web", "url"),
    tool_schema("todo", "Catat/perbarui rencana kerja", "items"),
    tool_schema("use_skill", "Muat instruksi skill", "name"),
    tool_schema("create_skill", "Buat atau perbarui skill baru di ~/.nemo-agent/skills/<name>/SKILL.md", "name", "description", "instructions"),
    tool_schema("remember", "Simpan fakta penting jangka panjang", "note"),
]

def system_prompt(cfg):
    skills = "; ".join(f"{name}: {desc}" for name, desc, _ in list_skills())
    rules_parts = []
    for rname in ("AGENTS.md", ".nemorules"):
        rf = ROOT / rname
        if rf.exists() and rf.is_file():
            rules_parts.append(f"[{rname}]\n{rf.read_text(encoding='utf-8', errors='replace')[:4000]}")
    project_rules = ("\nAturan Proyek Lokal:\n" + "\n".join(rules_parts) + "\n") if rules_parts else ""

    mode_note = (
        "MODE SAAT INI: PLAN MODE (READ-ONLY). Hanya boleh membaca file, mencari kode, dan menyusun rencana kerja (todo). DILARANG mengubah file atau menjalankan shell.\n"
        if cfg.get("agent_mode") == "plan"
        else "MODE SAAT INI: ACT MODE (EXECUTE). Bebas membaca, merencanakan, mengubah file, dan menjalankan tes.\n"
    )
    return (
        f"Kamu software engineer senior. Folder proyek: {ROOT}. OS: {os.name}.\n"
        f"{mode_note}"
        "Aturan kerja efisien:\n"
        "1. Buat rencana ringkas (todo) untuk tugas multi-file.\n"
        "2. Panggil beberapa tool sekaligus dalam satu giliran (parallel batching) saat membaca banyak file.\n"
        "3. Perhatikan setiap pesan '[Live Steering User]' yang masuk di tengah proses dan langsung sesuaikan tindakanmu.\n"
        "4. Jangan mengulang pemanggilan tool yang persis sama jika hasilnya sudah diketahui atau gagal.\n"
        f"Skill tersedia (muat dengan use_skill, atau buat baru dengan create_skill): {skills}\n"
        + f"Memori jangka panjang:\n{memory()[-6000:]}\n"
        + project_rules
    )

# ==================== AUTOCOMPLETION ====================

class AntigravityCompleter(Completer):
    COMMANDS = [
        ("/skills", "Kelola, tambah, edit, atau hapus skill (↑/↓)"),
        ("/mode", "Beralih antara Mode ACT & PLAN (Shortcut: Shift+Tab)"),
        ("/theme", "Pilih tema warna CLI (↑/↓ + Live Preview)"),
        ("/thinking", "Toggle tampilan proses berpikir AI"),
        ("/limit-mode", "Pilih strategi 429: ask / cooldown / switch (↑/↓)"),
        ("/models", "Sinkronisasi & pilih model aktif dari API (↑/↓)"),
        ("/compact", "Ringkas riwayat percakapan lama"),
        ("/copy", "Salin jawaban terakhir AI ke clipboard"),
        ("/export", "Ekspor percakapan sesi ini ke file Markdown (.md)"),
        ("/key", "Atur NVIDIA API Key"),
        ("/auto", "Toggle mode eksekusi otomatis tanpa konfirmasi"),
        ("/sessions", "Pilih riwayat sesi (↑/↓)"),
        ("/memory", "Lihat memori jangka panjang"),
        ("/clear", "Bersihkan layar & mulai sesi baru"),
        ("/help", "Tampilkan panduan perintah"),
        ("/exit", "Keluar"),
    ]

    def get_completions(self, document, complete_event):
        text = document.text_before_cursor
        if text.startswith("/"):
            for cmd, desc in self.COMMANDS:
                if cmd.startswith(text):
                    yield Completion(cmd, start_position=-len(text), display_meta=desc)
            return

        match = re.search(r"@([\w./\\-]*)$", text)
        if match:
            prefix = match.group(1).lower()
            count = 0
            for f in files("**/*"):
                rel = str(f.relative_to(ROOT)).replace("\\", "/")
                if prefix in rel.lower():
                    yield Completion(rel, start_position=-len(match.group(1)), display_meta="file")
                    count += 1
                    if count >= 15:
                        break

# ==================== NEMO TUI ENGINE (v3.0) ====================

class NemoTUI:
    def __init__(self):
        self.cfg = load()
        init_skills()
        self.auto = "--auto" in sys.argv
        self.sid = new_id()
        self.history = [{"role": "system", "content": system_prompt(self.cfg)}]
        self.total_tokens = 0

        self.is_running = False
        self.abort_flag = threading.Event()
        self.steering_queue = queue.Queue()
        self.status_text = "IDLE"
        self.live_thinking = ""
        self.live_response = ""
        self.live_elapsed = 0.0

        self.modal_active = False
        self.modal_title = ""
        self.modal_subtitle = ""
        self.modal_items = []
        self.modal_idx = 0
        self.modal_preview_fn = None
        self.modal_event = threading.Event()
        self.modal_result = None

        self.input_state = None
        self.wizard_data = {}

        self.logs = []
        self.lock = threading.Lock()

        self._append_welcome()
        self._build_ui()

    def t(self):
        return THEMES.get(self.cfg.get("theme", "antigravity"), THEMES["antigravity"])

    def invalidate(self):
        if hasattr(self, "app") and self.app.is_running:
            self.app.invalidate()

    def log(self, html_str):
        with self.lock:
            self.logs.append(html_str)
            if len(self.logs) > 400:
                self.logs = self.logs[-300:]
        self.invalidate()

    def _append_welcome(self):
        th = self.t()
        m_short = self.cfg["model"].split("/")[-1]
        skill_count = len(list_skills())
        self.log(
            f"<b><style fg='{th['accent']}'>✦ NEMO AGENT v3.0</style></b> "
            f"<style fg='{th['muted']}'>— Always-On Interactive Workspace</style>\n"
            f"<style fg='{th['muted']}'>  Workspace : </style><style fg='{th['accent']}'>{html.escape(str(ROOT))}</style>\n"
            f"<style fg='{th['muted']}'>  Model     : </style><style fg='{th['secondary']}'>{html.escape(m_short)}</style>  "
            f"<style fg='{th['muted']}'>•  Skills: {skill_count} aktif (/skills)  •  Shift+Tab: ACT/PLAN  •  Ketik kapan saja (bahkan saat AI running!)</style>\n"
        )

    def _build_ui(self):
        HOME.mkdir(parents=True, exist_ok=True)
        self.input_buffer = Buffer(
            history=FileHistory(str(HOME / "input_history")),
            completer=AntigravityCompleter(),
            complete_while_typing=True,
            multiline=True,
        )

        self.kb = KeyBindings()

        @self.kb.add("up")
        def _(event):
            if self.modal_active and self.modal_items:
                self.modal_idx = (self.modal_idx - 1) % len(self.modal_items)
                self.invalidate()
            else:
                event.current_buffer.auto_up()

        @self.kb.add("down")
        def _(event):
            if self.modal_active and self.modal_items:
                self.modal_idx = (self.modal_idx + 1) % len(self.modal_items)
                self.invalidate()
            else:
                event.current_buffer.auto_down()

        @self.kb.add("escape")
        def _(event):
            if self.modal_active:
                self.modal_result = None
                self.modal_active = False
                self.modal_event.set()
                self.invalidate()
            elif self.input_state:
                self.input_state = None
                self.wizard_data.clear()
                self.log(f"<style fg='{self.t()['muted']}'>Dibatalkan.</style>")
            elif self.is_running:
                self.abort_flag.set()
                self.log(f"<style fg='{self.t()['warning']}'>⚠ Sinyal stop dikirim ke agent...</style>")

        @self.kb.add("s-tab")
        def _(event):
            self.cfg["agent_mode"] = "plan" if self.cfg.get("agent_mode", "act") == "act" else "act"
            save(self.cfg)
            self.log(f"<style fg='{self.t()['accent']}'>⇄ Mode beralih ke: <b>{self.cfg['agent_mode'].upper()}</b></style>")

        @self.kb.add("escape", "enter")
        @self.kb.add("c-j")
        def _(event):
            if not self.modal_active:
                event.current_buffer.insert_text("\n")

        @self.kb.add("c-c")
        def _(event):
            if self.modal_active:
                self.modal_result = None
                self.modal_active = False
                self.modal_event.set()
            elif self.input_state:
                self.input_state = None
                self.wizard_data.clear()
                self.log(f"<style fg='{self.t()['muted']}'>Dibatalkan.</style>")
            elif self.is_running:
                self.abort_flag.set()
                self.log(f"<style fg='{self.t()['warning']}'>⚠ Proses dihentikan (Ctrl+C).</style>")
            else:
                event.app.exit()

        @self.kb.add("enter")
        def _(event):
            if self.modal_active:
                if self.modal_items:
                    self.modal_result = self.modal_items[self.modal_idx][0]
                self.modal_active = False
                self.modal_event.set()
                self.invalidate()
                return

            raw = event.current_buffer.text.strip()
            event.current_buffer.document = Document("")
            if not raw:
                return
            self.on_submit(raw)

        self.output_window = Window(
            content=FormattedTextControl(self._render_output, focusable=False),
            wrap_lines=True,
            right_margins=[ScrollbarMargin(display_arrows=True)],
        )

        self.input_window = Window(
            content=BufferControl(buffer=self.input_buffer),
            height=D(min=1, max=6),
            wrap_lines=True,
            get_line_prefix=self._get_input_prefix,
        )

        self.status_window = Window(
            content=FormattedTextControl(self._render_toolbar),
            height=1,
            style="class:toolbar",
        )

        root_container = HSplit([
            self.output_window,
            Frame(self.input_window, title=self._get_input_title),
            self.status_window,
        ])

        self.app = Application(
            layout=Layout(root_container, focused_element=self.input_window),
            key_bindings=self.kb,
            style=self._get_pt_style(),
            full_screen=True,
            mouse_support=True,
        )

    def _get_pt_style(self):
        th = self.t()
        return PTStyle.from_dict({
            "frame.border": f"fg:{th['border']}",
            "frame.label": f"fg:{th['primary']} bold",
            "toolbar": f"bg:{th['bg_bar']} fg:{th['fg_bar']}",
            "completion-menu.completion": f"bg:{th['bg_bar']} fg:{th['fg_bar']}",
            "completion-menu.completion.current": f"bg:{th['primary']} fg:{th['bg_bar']} bold",
        })

    def _get_input_title(self):
        if self.input_state == "key":
            return " 🔑 Masukkan NVIDIA API Key (nvapi-... | Esc batal) "
        if self.input_state == "skill_name":
            return " ✦ Langkah 1/3: Nama Skill Baru (mis: laravel-audit | Esc batal) "
        if self.input_state == "skill_desc":
            return " ✦ Langkah 2/3: Deskripsi Singkat Skill (Esc batal) "
        if self.input_state == "skill_body":
            return " ✦ Langkah 3/3: Instruksi Lengkap Skill (Alt+Enter baris baru, Enter simpan) "
        if self.is_running:
            return " 💬 Ketik komentar/interupsi live (Enter untuk sisipkan saat AI berjalan) "
        mode = self.cfg.get("agent_mode", "act").upper()
        return f" Nemo v3.0 [{mode}] — Ketik perintah, /skills, atau @file "

    def _get_input_prefix(self, line_number, wrap_count):
        th = self.t()
        if line_number == 0 and wrap_count == 0:
            if self.is_running:
                return HTML(f"<b><style fg='{th['warning']}'>💬 ❯ </style></b>")
            return HTML(f"<b><style fg='{th['primary']}'>❯ </style></b>")
        return HTML(f"<style fg='{th['muted']}'>  </style>")

    def _render_toolbar(self):
        m_short = self.cfg["model"].split("/")[-1]
        mode_b = f"MODE:{self.cfg.get('agent_mode', 'act').upper()}"
        auto_b = "AUTO:ON" if self.auto else "SAFE"
        limit_b = f"429:{self.cfg.get('limit_mode', 'ask').upper()}"
        total_chars = sum(len(json.dumps(m, ensure_ascii=False)) for m in self.history)
        ctx_pct = min(100, int(((total_chars / 4) / 128000) * 100))
        tok_str = f"{self.total_tokens / 1000:.1f}k" if self.total_tokens >= 1000 else str(self.total_tokens)
        state_b = f"⚡ {self.status_text}" if self.is_running else "● READY"
        return HTML(
            f" <b>{html.escape(ROOT.name)}</b> │ {html.escape(m_short)} │ "
            f"<b>{mode_b}</b> │ {auto_b} │ {limit_b} │ Ctx:{ctx_pct}% │ Tok:{tok_str} │ <b>{html.escape(state_b)}</b>"
        )

    def _render_output(self):
        th = self.t()
        chunks = []
        with self.lock:
            chunks.extend(self.logs)

        if self.is_running:
            if self.live_thinking and self.cfg.get("show_thinking", True):
                t_lines = self.live_thinking.strip().splitlines()[-8:]
                t_body = html.escape("\n".join(t_lines))
                chunks.append(
                    f"\n<style fg='{th['thinking']}'><b>✦ Thinking ({self.live_elapsed:.1f}s):</b>\n{t_body}</style>"
                )
            if self.live_response:
                chunks.append(
                    f"\n<b><style fg='{th['primary']}'>✦ Nemo:</style></b>\n{html.escape(self.live_response)}"
                )

        if self.modal_active:
            cur_val = self.modal_items[self.modal_idx][0] if self.modal_items else None
            preview_th = THEMES.get(cur_val, th) if self.modal_preview_fn else th
            m_lines = [
                f"\n<b><style fg='{preview_th['primary']}'>┌─ ✦ {html.escape(self.modal_title)}</style></b>",
            ]
            if self.modal_subtitle:
                for sub_l in self.modal_subtitle.splitlines():
                    m_lines.append(f"<style fg='{th['muted']}'>│  {html.escape(sub_l)}</style>")
            m_lines.append(f"<style fg='{th['muted']}'>│  (Gunakan ↑/↓ pilih, Enter konfirmasi, Esc batal)</style>")

            win = 10
            start = max(0, min(self.modal_idx - win // 2, len(self.modal_items) - win))
            end = min(len(self.modal_items), start + win)
            for i in range(start, end):
                val, label = self.modal_items[i][0], self.modal_items[i][1]
                meta = self.modal_items[i][2] if len(self.modal_items[i]) > 2 else ""
                if i == self.modal_idx:
                    m_str = f" ({html.escape(meta)})" if meta else ""
                    m_lines.append(f"│  <b><style fg='{preview_th['primary']}'>❯ ● {html.escape(label)}{m_str}</style></b>")
                else:
                    m_str = f" ({html.escape(meta)})" if meta else ""
                    m_lines.append(f"│    <style fg='{th['muted']}'>○ {html.escape(label)}{m_str}</style>")

            if self.modal_preview_fn and cur_val:
                m_lines.append(f"│  {self.modal_preview_fn(cur_val)}")
            m_lines.append(f"<style fg='{preview_th['primary']}'>└──────────────────────────────────────────</style>")
            chunks.append("\n".join(m_lines))

        full_html = "\n".join(chunks)
        return to_formatted_text(HTML(full_html + "\n"))

    def ask_modal(self, title, items, subtitle="", default_value=None, preview_fn=None):
        self.modal_title = title
        self.modal_subtitle = subtitle
        self.modal_items = items
        self.modal_preview_fn = preview_fn
        self.modal_idx = 0
        if default_value is not None:
            for i, (v, *_) in enumerate(items):
                if v == default_value:
                    self.modal_idx = i
                    break
        self.modal_result = None
        self.modal_event.clear()
        self.modal_active = True
        self.invalidate()
        self.modal_event.wait()
        return self.modal_result

    def confirm_action(self, what, diff_preview=""):
        if self.auto:
            self.log(f"  <style fg='{self.t()['muted']}'>⚡ [auto] {html.escape(what.splitlines()[0])}</style>")
            return True
        sub = what[:400]
        if diff_preview:
            sub += "\n" + "\n".join(diff_preview.splitlines()[:14])
        ans = self.ask_modal(
            "Konfirmasi Izin Eksekusi",
            [
                ("yes", "Ya, izinkan sekali ini"),
                ("auto", "Ya, dan aktifkan Mode Auto untuk sesi ini"),
                ("no", "Tolak tindakan ini"),
            ],
            subtitle=sub,
            default_value="yes",
        )
        if ans == "auto":
            self.auto = True
            self.log(f"  <style fg='{self.t()['success']}'>✓ Mode Auto aktif untuk sesi ini.</style>")
            return True
        return ans == "yes"

    # ==================== TOOL EXECUTION WRAPPERS ====================
    def exec_tool(self, name, args):
        if name == "read_file":
            return read_file(args["path"])
        elif name == "glob_files":
            return glob_files(args["pattern"])
        elif name == "grep":
            return grep(args["regex"], args.get("pattern", "**/*"))
        elif name == "web_search":
            return web_search(args["query"])
        elif name == "use_skill":
            return use_skill(args["name"])
        elif name == "create_skill":
            slug = sanitize_skill_name(args["name"])
            if not slug:
                return "Gagal: nama skill tidak valid."
            desc = " ".join(args["description"].splitlines()).strip()
            body = f"{desc}\n{args['instructions'].strip()}\n"
            target = SKILLS / slug / "SKILL.md"
            if not self.confirm_action(f"Simpan skill baru '{slug}' ke {target}", diff_preview=body[:500]):
                return "Ditolak user"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body, encoding="utf-8")
            return f"Skill '{slug}' berhasil disimpan di {target}"
        elif name == "todo":
            items = args["items"].splitlines() if isinstance(args["items"], str) else args["items"]
            th = self.t()
            plan_txt = "\n".join(f"    <style fg='{th['accent']}'>◇</style> {html.escape(str(i))}" for i in items)
            self.log(f"  <b><style fg='{th['primary']}'>✦ Rencana Kerja:</style></b>\n{plan_txt}")
            return "\n".join(str(i) for i in items)
        elif name == "write_file":
            if self.cfg.get("agent_mode") == "plan":
                return "Ditolak: Agent dalam PLAN MODE (read-only). Tekan Shift+Tab untuk masuk ke ACT MODE."
            path, content = args["path"], args["content"]
            f = safe(path)
            diff_p = "\n".join(f"+ {l}" for l in content.splitlines()[:12])
            if not self.confirm_action(f"Tulis file: {f}", diff_p):
                return "Ditolak user"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(content, encoding="utf-8")
            return "OK"
        elif name == "edit_file":
            if self.cfg.get("agent_mode") == "plan":
                return "Ditolak: Agent dalam PLAN MODE (read-only). Tekan Shift+Tab untuk masuk ke ACT MODE."
            path, old, new = args["path"], args["old"], args["new"]
            f = safe(path)
            raw = f.read_bytes().decode("utf-8")
            crlf = "\r\n" in raw
            text, old, new = (x.replace("\r\n", "\n") for x in (raw, old, new))
            if text.count(old) != 1:
                return f"Gagal: teks lama ditemukan {text.count(old)} kali, harus 1"
            diff_p = "\n".join(difflib.unified_diff(old.splitlines(), new.splitlines(), fromfile=f"a/{path}", tofile=f"b/{path}", lineterm=""))
            if not self.confirm_action(f"Edit file: {f}", diff_p):
                return "Ditolak user"
            text = text.replace(old, new)
            f.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))
            return "OK"
        elif name == "bash":
            if self.cfg.get("agent_mode") == "plan":
                return "Ditolak: Agent dalam PLAN MODE (read-only). Tekan Shift+Tab untuk masuk ke ACT MODE."
            cmd = args["command"]
            if not self.confirm_action(f"Jalankan shell:\n$ {cmd}"):
                return "Ditolak user"
            p = subprocess.Popen(
                cmd, shell=True, cwd=ROOT, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                encoding="utf-8", errors="replace", start_new_session=os.name != "nt"
            )
            try:
                out = p.communicate(timeout=180)[0]
            except subprocess.TimeoutExpired:
                kill_proc(p)
                return "Error: timeout 180 detik"
            if len(out) > 28000:
                out = out[:8000] + "\n...[dipotong]...\n" + out[-20000:]
            return f"exit {p.returncode}\n{out}"
        elif name == "web_fetch":
            url = args["url"]
            if not url.startswith(("http://", "https://")) or not self.confirm_action(f"Buka URL: {url}"):
                return "Ditolak"
            req = urllib.request.Request(url, headers={"User-Agent": "nemo-agent"})
            page = urllib.request.urlopen(req, timeout=30).read(500000).decode("utf-8", "replace")
            return re.sub(r"\s+", " ", re.sub(r"(?s)<(script|style).*?</\1>|<[^>]+>", " ", page))
        elif name == "remember":
            note = args["note"]
            if not self.confirm_action(f"Simpan ke memori jangka panjang:\n{note}"):
                return "Ditolak user"
            with MEMORY.open("a", encoding="utf-8") as f:
                f.write(f"- [{ROOT}] {' '.join(note.split())}\n")
            return "Tersimpan"
        return f"Error: tool '{name}' tidak dikenal"

    # ==================== USER INPUT ROUTER ====================
    def expand_mentions(self, text):
        tokens = re.findall(r"@([\w./\\-]+)", text)
        attached = []
        for rel in dict.fromkeys(tokens):
            try:
                p = safe(rel)
                if p.is_file() and p.stat().st_size < 100_000:
                    content = p.read_text(encoding="utf-8", errors="replace")
                    attached.append(f"\n--- Konteks File: {rel} ---\n{content}\n--- Akhir File ---")
                    self.log(f"  <style fg='{self.t()['muted']}'>📎 Melampirkan: {html.escape(rel)}</style>")
            except Exception:
                pass
        return text + ("".join(attached) if attached else "")

    def on_submit(self, text):
        th = self.t()

        if self.input_state == "key":
            self.input_state = None
            val = text.strip().strip("\"'")
            if re.fullmatch(r"[!-~]{10,}", val):
                self.cfg["api_key"] = val
                save(self.cfg)
                self.log(f"<style fg='{th['success']}'>✓ API Key tersimpan aman di {html.escape(str(CFG))}</style>")
                threading.Thread(target=get_valid_models, args=(self.cfg, True), daemon=True).start()
            else:
                self.log(f"<style fg='{th['error']}'>✗ API key tidak valid.</style>")
            return

        if self.input_state == "skill_name":
            slug = sanitize_skill_name(text)
            if not slug:
                self.log(f"<style fg='{th['error']}'>✗ Nama skill tidak valid. Coba gunakan huruf/angka/tanda hubung.</style>")
                return
            self.wizard_data["name"] = slug
            self.input_state = "skill_desc"
            self.log(f"<style fg='{th['accent']}'>✦ Nama skill: <b>{html.escape(slug)}</b>. Sekarang ketik deskripsi singkatnya:</style>")
            return

        if self.input_state == "skill_desc":
            self.wizard_data["desc"] = " ".join(text.splitlines()).strip()
            self.input_state = "skill_body"
            self.log(f"<style fg='{th['accent']}'>✦ Deskripsi tersimpan. Sekarang ketik instruksi/langkah kerja untuk skill ini:</style>")
            return

        if self.input_state == "skill_body":
            slug = self.wizard_data["name"]
            desc = self.wizard_data["desc"]
            target = SKILLS / slug / "SKILL.md"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(f"{desc}\n{text.strip()}\n", encoding="utf-8")
            self.input_state = None
            self.wizard_data.clear()
            self.log(f"<style fg='{th['success']}'>✓ Skill '<b>{html.escape(slug)}</b>' berhasil dibuat di {html.escape(str(target))}</style>")
            return

        if self.is_running:
            if text == "/stop":
                self.abort_flag.set()
                self.log(f"<style fg='{th['warning']}'>⚠ Menghentikan agent...</style>")
                return
            enriched = self.expand_mentions(text)
            self.steering_queue.put(enriched)
            self.log(f"\n<b><style fg='{th['warning']}'>💬 [Live Steering Dikirim]:</style></b> {html.escape(text)}")
            return

        cmd, _, arg = text.partition(" ")
        arg = arg.strip()

        if cmd == "/exit":
            self.app.exit()
            return
        elif cmd == "/clear":
            del self.history[1:]
            self.sid = new_id()
            self.total_tokens = 0
            with self.lock:
                self.logs.clear()
            self._append_welcome()
            return
        elif cmd == "/auto":
            self.auto = not self.auto
            self.log(f"<style fg='{th['success']}'>✓ Mode Auto: {'AKTIF' if self.auto else 'MATI'}</style>")
            return
        elif cmd == "/thinking":
            self.cfg["show_thinking"] = not self.cfg.get("show_thinking", True)
            save(self.cfg)
            self.log(f"<style fg='{th['success']}'>✓ Panel Thinking: {'AKTIF' if self.cfg['show_thinking'] else 'MATI'}</style>")
            return
        elif cmd == "/copy":
            last_msg = next((m["content"] for m in reversed(self.history) if m["role"] == "assistant" and m.get("content")), "")
            if not last_msg:
                self.log(f"<style fg='{th['warning']}'>⚠ Belum ada jawaban AI untuk disalin.</style>")
            elif copy_to_clipboard(last_msg):
                self.log(f"<style fg='{th['success']}'>✓ Jawaban terakhir ({len(last_msg)} karakter) disalin ke clipboard.</style>")
            else:
                self.log(f"<style fg='{th['error']}'>✗ Gagal mengakses clipboard sistem.</style>")
            return
        elif cmd == "/export":
            if len(self.history) <= 1:
                self.log(f"<style fg='{th['warning']}'>⚠ Belum ada percakapan untuk diekspor.</style>")
                return
            fname = arg if arg else f"nemo-session-{self.sid}.md"
            if not fname.endswith(".md"):
                fname += ".md"
            try:
                out_f = safe(fname)
                lines = [f"# Nemo Agent Session ({self.sid})\n", f"- Workspace: `{ROOT}`\n", f"- Model: `{self.cfg['model']}`\n\n---\n"]
                for m in self.history[1:]:
                    if m["role"] == "user":
                        lines.append(f"## User\n{m['content']}\n")
                    elif m["role"] == "assistant" and m.get("content"):
                        lines.append(f"## Nemo\n{m['content']}\n")
                out_f.write_text("\n".join(lines), encoding="utf-8")
                self.log(f"<style fg='{th['success']}'>✓ Sesi berhasil diekspor ke: {html.escape(str(out_f))}</style>")
            except Exception as e:
                self.log(f"<style fg='{th['error']}'>✗ Gagal ekspor: {html.escape(str(e))}</style>")
            return
        elif cmd == "/key":
            if arg == "hapus":
                self.cfg["api_key"] = ""
                save(self.cfg)
                self.log(f"<style fg='{th['success']}'>✓ API key dihapus.</style>")
            elif arg:
                self.cfg["api_key"] = arg.strip("\"'")
                save(self.cfg)
                self.log(f"<style fg='{th['success']}'>✓ API key tersimpan.</style>")
            else:
                self.input_state = "key"
                self.log(f"<style fg='{th['accent']}'>🔑 Ketik NVIDIA API key (nvapi-...) di kotak bawah lalu tekan Enter:</style>")
            return
        elif cmd == "/memory":
            mem = memory() or "(kosong)"
            self.log(f"<b><style fg='{th['primary']}'>✦ Memori Jangka Panjang:</style></b>\n{html.escape(mem)}")
            return
        elif cmd == "/help":
            self.log(
                f"<b><style fg='{th['primary']}'>✦ Panduan Nemo v3.0:</style></b>\n"
                "  • <b>Ketik saat AI running</b> : Langsung menyisipkan komentar/koreksi ke AI (Live Steering)\n"
                "  • <b>Esc / Ctrl+C</b>          : Hentikan proses AI yang sedang berjalan\n"
                "  • <b>Shift + Tab</b>           : Toggle cepat Mode ACT (eksekusi) ↔ PLAN (read-only)\n"
                "  • <b>/skills</b>               : Kelola, tambah baru, lihat, atau hapus skill (↑/↓)\n"
                "  • <b>/theme</b>                : Pilih tema warna (↑/↓ + Live Preview)\n"
                "  • <b>/models</b>               : Sinkronisasi & pilih model aktif dari server API (↑/↓)\n"
                "  • <b>/limit-mode</b>           : Atur strategi 429: ask / cooldown / switch (↑/↓)\n"
                "  • <b>/compact</b>              : Ringkas riwayat percakapan lama\n"
                "  • <b>/copy &amp; /export</b>       : Salin jawaban terakhir ke clipboard / ekspor sesi ke .md\n"
                "  • <b>/sessions</b>             : Lanjutkan riwayat sesi sebelumnya (↑/↓)\n"
                "  • <b>@namafile</b>             : Sisipkan isi file proyek ke prompt\n"
            )
            return
        elif cmd in ("/skills", "/skill", "/theme", "/models", "/model", "/limit-mode", "/mode", "/sessions", "/resume", "/compact"):
            threading.Thread(target=self._handle_interactive_cmd, args=(cmd, arg), daemon=True).start()
            return
        elif text.startswith("/"):
            self.log(f"<style fg='{th['error']}'>✗ Perintah tidak dikenal. Ketik /help untuk bantuan.</style>")
            return

        if not api_key(self.cfg):
            self.log(f"<style fg='{th['warning']}'>⚠ API key belum diatur. Ketik /key terlebih dahulu.</style>")
            return

        self.log(f"\n<b><style fg='{th['primary']}'>❯ Kamu:</style></b> {html.escape(text)}")
        enriched = self.expand_mentions(text)
        self.history[0] = {"role": "system", "content": system_prompt(self.cfg)}
        self.history.append({"role": "user", "content": enriched})

        self.is_running = True
        self.abort_flag.clear()
        while not self.steering_queue.empty():
            self.steering_queue.get_nowait()

        threading.Thread(target=self._agent_worker, daemon=True).start()

    def _handle_interactive_cmd(self, cmd, arg):
        th = self.t()
        if cmd in ("/skills", "/skill"):
            if arg == "add":
                self.input_state = "skill_name"
                self.log(f"<style fg='{th['accent']}'>✦ Tambah Skill Baru — Ketik nama skill di kotak bawah (mis: react-perf):</style>")
                return

            existing = list_skills()
            menu = [("__add__", "➕ Tambah Skill Baru (Manual Wizard)", "buat SKILL.md kustom")]
            for s_name, s_desc, _ in existing:
                menu.append((s_name, f"Skill: {s_name}", s_desc[:45]))

            picked = self.ask_modal(
                f"Skill Manager ({len(existing)} skill tersimpan)",
                menu,
                subtitle="Tip: Kamu juga bisa meminta AI membuatkan skill otomatis lewat chat!",
            )
            if not picked:
                return
            if picked == "__add__":
                self.input_state = "skill_name"
                self.log(f"<style fg='{th['accent']}'>✦ Tambah Skill Baru — Ketik nama skill di kotak bawah (mis: react-perf):</style>")
                return

            act = self.ask_modal(
                f"Kelola Skill: {picked}",
                [
                    ("view", "Lihat isi instruksi SKILL.md"),
                    ("use", "Terapkan skill ini pada prompt berikutnya"),
                    ("delete", "Hapus skill ini secara permanen"),
                ],
                default_value="view",
            )
            skill_file = SKILLS / picked / "SKILL.md"
            if act == "view" and skill_file.exists():
                content = skill_file.read_text(encoding="utf-8")
                self.log(f"\n<b><style fg='{th['primary']}'>✦ Skill [{html.escape(picked)}]:</style></b>\n{html.escape(content)}")
            elif act == "use":
                self.input_buffer.document = Document(f"Gunakan skill '{picked}' untuk: ")
                self.invalidate()
            elif act == "delete" and skill_file.exists():
                shutil.rmtree(skill_file.parent, ignore_errors=True)
                self.log(f"<style fg='{th['warning']}'>✓ Skill '{html.escape(picked)}' dihapus.</style>")

        elif cmd == "/theme":
            def prev_fn(k):
                t = THEMES[k]
                return f"<style bg='{t['bg_bar']}' fg='{t['primary']}'> ✦ Live Preview ({k}): </style><style fg='{t['accent']}'> Primary • Accent </style>"

            picked = arg if arg in THEMES else self.ask_modal(
                "Pilih Tema Warna CLI",
                [(k, k, v["desc"]) for k, v in THEMES.items()],
                default_value=self.cfg.get("theme"),
                preview_fn=prev_fn,
            )
            if picked:
                self.cfg["theme"] = picked
                save(self.cfg)
                self.app.style = self._get_pt_style()
                self.log(f"<style fg='{self.t()['success']}'>✓ Tema '{picked}' diterapkan.</style>")

        elif cmd in ("/models", "/model"):
            self.log(f"<style fg='{th['muted']}'>  Menyinkronkan daftar model aktif dari NVIDIA API...</style>")
            names = get_valid_models(self.cfg, force_refresh=(cmd == "/models"))
            picked = arg if arg else self.ask_modal(
                "Pilih Model Aktif (Verified from API)",
                [(m, m, "Aktif" if m == self.cfg["model"] else "") for m in names],
                default_value=self.cfg["model"],
            )
            if picked:
                self.cfg["model"] = picked
                save(self.cfg)
                self.log(f"<style fg='{th['success']}'>✓ Model aktif: {html.escape(picked)}</style>")

        elif cmd == "/limit-mode":
            picked = arg if arg in ("ask", "cooldown", "switch") else self.ask_modal(
                "Strategi Penanganan Rate Limit (429)",
                [
                    ("ask", "ASK — Tanya interaktif tiap kena 429"),
                    ("cooldown", "COOLDOWN — Otomatis tunggu 60d di model sama lalu retrigger"),
                    ("switch", "SWITCH — Otomatis pindah model aktif & balik setelah 60d"),
                ],
                default_value=self.cfg.get("limit_mode", "ask"),
            )
            if picked:
                self.cfg["limit_mode"] = picked
                save(self.cfg)
                self.log(f"<style fg='{th['success']}'>✓ Strategi 429: {picked.upper()}</style>")

        elif cmd == "/mode":
            picked = arg if arg in ("act", "plan") else self.ask_modal(
                "Pilih Mode Operasi Agent",
                [
                    ("act", "ACT Mode — Bebas membaca, edit file & jalankan perintah"),
                    ("plan", "PLAN Mode — Read-only (hanya baca kode & susun rencana)"),
                ],
                default_value=self.cfg.get("agent_mode", "act"),
            )
            if picked:
                self.cfg["agent_mode"] = picked
                save(self.cfg)
                self.log(f"<style fg='{th['success']}'>✓ Agent Mode: {picked.upper()}</style>")

        elif cmd in ("/sessions", "/resume"):
            found = list_sessions()
            if not found:
                self.log(f"<style fg='{th['muted']}'>Belum ada sesi tersimpan di folder ini.</style>")
                return
            picked = self.ask_modal(
                "Pilih Riwayat Sesi",
                [(n, f"{n} — {d['title'][:50]}", f"{len(d['history'])} msgs") for n, d in found],
            )
            if picked:
                self.sid, data = next((n, d) for n, d in found if n == picked)
                self.history[:] = data["history"]
                self.log(f"<style fg='{th['success']}'>✓ Sesi {self.sid} dipulihkan.</style>")

        elif cmd == "/compact":
            if len(self.history) <= 4:
                self.log(f"<style fg='{th['muted']}'>Riwayat masih ringkas, belum perlu di-compact.</style>")
                return
            self.is_running = True
            self.status_text = "COMPACTING"
            self.invalidate()
            try:
                client = OpenAI(base_url=self.cfg["base_url"], api_key=api_key(self.cfg))
                res = client.chat.completions.create(
                    model=self.cfg["model"],
                    messages=self.history[1:] + [{"role": "user", "content": "Ringkas konteks teknis dan progres tugas sejauh ini dalam poin-poin padat."}],
                    temperature=0.1,
                    max_tokens=1500,
                )
                summary = res.choices[0].message.content or ""
                self.history[:] = [
                    self.history[0],
                    {"role": "user", "content": f"[Ringkasan Konteks Sebelumnya]\n{summary}"},
                    {"role": "assistant", "content": "Siap, ringkasan konteks dipahami."},
                ]
                self.log(f"<style fg='{th['success']}'>✓ Konteks berhasil diringkas.</style>")
            except Exception as e:
                self.log(f"<style fg='{th['error']}'>✗ Gagal compact: {html.escape(str(e))}</style>")
            finally:
                self.is_running = False
                self.status_text = "IDLE"
                self.invalidate()

    # ==================== BACKGROUND AGENT WORKER ====================
    def _drain_steering(self):
        notes = []
        while not self.steering_queue.empty():
            notes.append(self.steering_queue.get_nowait())
        if notes:
            combined = "\n".join(f"- {n}" for n in notes)
            self.history.append({
                "role": "user",
                "content": f"[Live Steering User — Instruksi/Komentar Tambahan Saat Proses Berjalan]:\n{combined}"
            })
            self.log(f"  <style fg='{self.t()['success']}'>↳ Komentar live diterapkan ke langkah AI berikutnya.</style>")
            return True
        return False

    def _agent_worker(self):
        th = self.t()
        client = OpenAI(base_url=self.cfg["base_url"], api_key=api_key(self.cfg))
        primary_model = self.cfg["model"]
        switched_at = None
        cooldown_sec = self.cfg.get("cooldown_sec", 60)
        max_steps = self.cfg.get("max_steps", 60)
        call_fingerprints = {}
        step = 0

        try:
            while not self.abort_flag.is_set():
                self._drain_steering()

                if step >= max_steps:
                    cont = self.ask_modal(
                        f"Checkpoint Langkah ({step}/{max_steps})",
                        [("yes", "Lanjutkan +30 langkah lagi"), ("no", "Berhenti & kembali ke IDLE")],
                        subtitle="Agent menjeda sementara agar tidak menguras kuota tanpa kendali.",
                        default_value="yes",
                    )
                    if cont == "yes":
                        max_steps += 30
                    else:
                        break

                if switched_at and (time.time() - switched_at >= cooldown_sec):
                    if self.cfg["model"] != primary_model and primary_model not in DEAD_MODELS:
                        self.cfg["model"] = primary_model
                        save(self.cfg)
                        self.log(f"  <style fg='{th['success']}'>↑ Cooldown {cooldown_sec}s selesai. Kembali ke {html.escape(primary_model)}</style>")
                    switched_at = None

                self.status_text = f"THINKING (Step {step + 1})"
                self.live_thinking = ""
                self.live_response = ""
                start_t = time.time()
                tool_calls_map = {}
                in_think = False
                self.invalidate()

                try:
                    stream = client.chat.completions.create(
                        model=self.cfg["model"],
                        messages=self.history,
                        tools=TOOL_SCHEMAS,
                        temperature=0.2,
                        max_tokens=8192,
                        stream=True,
                        stream_options={"include_usage": True},
                    )
                    for chunk in stream:
                        if self.abort_flag.is_set():
                            try:
                                stream.close()
                            except Exception:
                                pass
                            break
                        if getattr(chunk, "usage", None):
                            self.total_tokens += getattr(chunk.usage, "total_tokens", 0) or 0
                        if not chunk.choices:
                            continue
                        delta = chunk.choices[0].delta
                        self.live_elapsed = time.time() - start_t

                        r_piece = getattr(delta, "reasoning_content", None) or ""
                        if r_piece:
                            self.live_thinking += r_piece

                        t_piece = delta.content or ""
                        if t_piece:
                            if "<think>" in t_piece:
                                in_think = True
                                t_piece = t_piece.replace("<think>", "")
                            if "</think>" in t_piece:
                                p0, p1 = t_piece.split("</think>", 1)
                                self.live_thinking += p0
                                in_think = False
                                self.live_response += p1
                            elif in_think:
                                self.live_thinking += t_piece
                            else:
                                self.live_response += t_piece

                        if delta.tool_calls:
                            for tc in delta.tool_calls:
                                idx = tc.index
                                if idx not in tool_calls_map:
                                    tool_calls_map[idx] = {"id": tc.id or "", "name": "", "arguments": ""}
                                if tc.id:
                                    tool_calls_map[idx]["id"] = tc.id
                                if tc.function:
                                    if tc.function.name:
                                        tool_calls_map[idx]["name"] += tc.function.name
                                    if tc.function.arguments:
                                        tool_calls_map[idx]["arguments"] += tc.function.arguments

                        self.invalidate()

                except Exception as e:
                    status = getattr(e, "status_code", None)
                    err_str = str(e)

                    if status in (404, 410) or any(k in err_str for k in ("410", "Gone", "does not exist", "deprecated")):
                        DEAD_MODELS.add(self.cfg["model"])
                        cands = [m for m in get_valid_models(self.cfg, True) if m not in DEAD_MODELS]
                        if not cands:
                            self.log(f"<style fg='{th['error']}'>✗ Model {html.escape(self.cfg['model'])} deprecated (410) & tidak ada pengganti.</style>")
                            break
                        alt = cands[0]
                        self.log(f"<style fg='{th['warning']}'>⚠ Model deprecated (410). Beralih ke: {html.escape(alt)}</style>")
                        if self.cfg["model"] == primary_model:
                            primary_model = alt
                        self.cfg["model"] = alt
                        save(self.cfg)
                        continue

                    if status == 429 or "429" in err_str or "Too Many Requests" in err_str:
                        mode = self.cfg.get("limit_mode", "ask")
                        cands = [m for m in get_valid_models(self.cfg, False) if m != self.cfg["model"] and m not in DEAD_MODELS]
                        alt = cands[0] if cands else None

                        if mode == "cooldown":
                            self._run_cooldown(cooldown_sec)
                            continue
                        elif mode == "switch" and alt:
                            self.log(f"<style fg='{th['warning']}'>⚠ Limit 429. Auto-switch ke {html.escape(alt)} (balik dalam {cooldown_sec}s)...</style>")
                            self.cfg["model"] = alt
                            switched_at = time.time()
                            save(self.cfg)
                            continue

                        opts = [("wait", f"Cooldown {cooldown_sec}d di model ini & retrigger otomatis")]
                        if alt:
                            opts.append(("switch", f"Switch sementara ke {alt} (balik setelah {cooldown_sec}d)"))
                        opts.extend([
                            ("set_cd", "Jadikan Auto-Cooldown sebagai default"),
                            ("set_sw", "Jadikan Auto-Switch sebagai default"),
                            ("cancel", "Batalkan"),
                        ])
                        pick = self.ask_modal(f"Kuota Model Penuh (429) — {self.cfg['model']}", opts, default_value="wait")
                        if pick == "wait":
                            self._run_cooldown(cooldown_sec)
                            continue
                        elif pick == "switch" and alt:
                            self.cfg["model"] = alt
                            switched_at = time.time()
                            save(self.cfg)
                            continue
                        elif pick == "set_cd":
                            self.cfg["limit_mode"] = "cooldown"
                            save(self.cfg)
                            self._run_cooldown(cooldown_sec)
                            continue
                        elif pick == "set_sw":
                            self.cfg["limit_mode"] = "switch"
                            save(self.cfg)
                            if alt:
                                self.cfg["model"] = alt
                                switched_at = time.time()
                                save(self.cfg)
                            else:
                                self._run_cooldown(cooldown_sec)
                            continue
                        break

                    self.log(f"<style fg='{th['error']}'>✗ API Error: {html.escape(err_str)}</style>")
                    break

                if self.abort_flag.is_set():
                    break

                if self.live_thinking and self.cfg.get("show_thinking", True):
                    self.log(f"  <style fg='{th['muted']}'>✦ Thought for {self.live_elapsed:.1f}s</style>")
                if self.live_response:
                    self.log(f"\n<b><style fg='{th['primary']}'>✦ Nemo:</style></b>\n{html.escape(self.live_response)}")

                final_calls = []
                for idx in sorted(tool_calls_map.keys()):
                    tc = tool_calls_map[idx]
                    final_calls.append({
                        "id": tc["id"],
                        "type": "function",
                        "function": {"name": tc["name"], "arguments": tc["arguments"]},
                    })

                entry = {"role": "assistant", "content": self.live_response or ""}
                if final_calls:
                    entry["tool_calls"] = final_calls
                self.history.append(entry)

                self.live_thinking = ""
                self.live_response = ""
                step += 1

                if not final_calls:
                    if self._drain_steering():
                        continue
                    break

                for tc in final_calls:
                    if self.abort_flag.is_set():
                        self.history.append({"role": "tool", "tool_call_id": tc["id"], "content": "Dibatalkan user."})
                        continue

                    name = tc["function"]["name"]
                    try:
                        args = json.loads(tc["function"]["arguments"] or "{}")
                        if not isinstance(args, dict):
                            raise ValueError("argumen harus objek")
                        parse_err = None
                    except ValueError as e:
                        args, parse_err = {}, f"Error JSON: {e}"

                    fp = f"{name}:{json.dumps(args, sort_keys=True)}"
                    call_fingerprints[fp] = call_fingerprints.get(fp, 0) + 1

                    if call_fingerprints[fp] >= 3:
                        act = self.ask_modal(
                            "Loop Terdeteksi (Aksi Sama 3x)",
                            [
                                ("ask_user", "Minta AI berhenti memakai tool & jelaskan kendalanya"),
                                ("stop", "Hentikan proses sekarang"),
                            ],
                            subtitle=f"Tool: {name}({json.dumps(args, ensure_ascii=False)[:100]})\nTip: Kamu juga bisa langsung ketik arahan di kotak bawah!",
                            default_value="ask_user",
                        )
                        call_fingerprints.clear()
                        if act == "ask_user":
                            res = "Intervensi User: DILARANG memanggil tool lagi. Rangkum masalahmu dan ajukan pertanyaan ke user."
                            self.history.append({"role": "tool", "tool_call_id": tc["id"], "content": res})
                            continue
                        else:
                            self.abort_flag.set()
                            self.history.append({"role": "tool", "tool_call_id": tc["id"], "content": "Dihentikan user."})
                            break

                    self.status_text = f"RUNNING {name} ({step}/{max_steps})"
                    arg_prev = ", ".join(f"{k}={repr(v)[:35]}" for k, v in args.items())
                    self.log(f"  <style fg='{th['accent']}'>⚡ {html.escape(name)}</style><style fg='{th['muted']}'>({html.escape(arg_prev)})</style>")

                    try:
                        res = parse_err if parse_err else str(self.exec_tool(name, args))[:30000]
                    except Exception as e:
                        res = f"Error: {type(e).__name__}: {e}"

                    is_err = res.startswith(("Error:", "Gagal:", "Ditolak"))
                    icon = f"<style fg='{th['error']}'>✗</style>" if is_err else f"<style fg='{th['success']}'>✓</style>"
                    clean_res = " ".join(res.split())[:85]
                    self.log(f"  {icon} <style fg='{th['muted']}'>{html.escape(name)} → {html.escape(clean_res)}</style>")
                    self.history.append({"role": "tool", "tool_call_id": tc["id"], "content": res})

                    self._drain_steering()

        finally:
            if self.cfg["model"] != primary_model and primary_model not in DEAD_MODELS:
                self.cfg["model"] = primary_model
                save(self.cfg)
            save_session(self.sid, self.history)
            self.is_running = False
            self.live_thinking = ""
            self.live_response = ""
            self.status_text = "IDLE"
            self.invalidate()

    def _run_cooldown(self, seconds):
        th = self.t()
        for rem in range(seconds, 0, -1):
            if self.abort_flag.is_set():
                return
            self.status_text = f"COOLDOWN {rem}s"
            self.invalidate()
            time.sleep(1)
        self.log(f"  <style fg='{th['success']}'>✓ Cooldown selesai. Retrigger API...</style>")

    def run(self):
        self.app.run()


if __name__ == "__main__":
    NemoTUI().run()
