"""Orrery: Claude, Codex ve Gemini projelerini canlı gezegen haritası olarak gösteren yerel sunucu.

Çalıştırma:  python server.py      (ya da start.bat'a çift tıkla)
Adres:       http://localhost:4747

Sadece Python standart kütüphanesi kullanır. Logları yalnızca okur, hiçbir şeyi değiştirmez.
"""
import glob
import hashlib
import sqlite3
import tempfile
import urllib.parse
import urllib.request
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("ORRERY_PORT", "4747"))
CODEX_HOME = os.environ.get("CODEX_HOME") or os.path.expanduser("~/.codex")
CLAUDE_HOME = os.environ.get("CLAUDE_HOME") or os.path.expanduser("~/.claude")
GEMINI_HOME = os.environ.get("GEMINI_HOME") or os.path.expanduser("~/.gemini")
USER_DIR = os.environ.get("ORRERY_HOME") or os.path.expanduser("~/.orrery")


def _cfg(name):
    """Kişisel ayar dosyası: önce ~/.orrery, yoksa programın klasörü."""
    p = os.path.join(USER_DIR, name)
    return p if os.path.exists(p) else os.path.join(HERE, name)


CACHE_FILE = _cfg("zst_cache.json")
CONFIG_FILE = _cfg("projects.json")
CHATS_FILE = _cfg("claude_chats.json")
TASK_DIR = os.path.join(USER_DIR, "tasks")
LINKS_FILE = os.path.join(USER_DIR, "chat_links.json")

LIVE_IDLE_SEC = 45           # görev bittiyse son kayıttan sonra bu kadar süre daha aktif görünür
LIVE_RUNNING_SEC = 30 * 60   # görev başlamış ama bitmemişse bu süre boyunca aktif sayılır
PATCH_RE = re.compile(r"\*\*\* (?:Update|Add|Delete) File: ([^\n\\\"]+)")
BAD_SEG = re.compile(r"^(work|outputs|output|\.\.|\$\{.*\}|[A-Za-z]:|Users|Documents|Desktop|" + re.escape(os.path.basename(os.path.expanduser("~"))) + r")$", re.I)


def iso_to_ts(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except Exception:
        return 0.0


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


# ---------------------------------------------------------------- session summaries
class Session:
    """Bir log dosyasının özeti. Satır satır beslenir, böylece büyüyen dosyalar artımlı okunur."""

    def __init__(self, agent, path):
        self.agent = agent
        self.path = path
        self.offset = 0
        self.rest = b""
        self.sid = None
        self.cwd = None
        self.first = None
        self.last = None
        self.turns = 0
        self.tokens = 0
        self.touched = {}
        self.running = False
        self.prompt = None
        self.last_prompt = None
        self.events = []
        self.hours = {}
        self.tokmarks = {}
        self.waiting = None  # ajan kullanıcıdan cevap bekliyorsa zaman damgası
        self.task_start = None
        self.task_edits0 = 0
        self.task_fails = 0
        self.fcmode = False
        self.parent = None   # alt ajansa ana oturumun kimliği
        self.nick = None
        self.role = None

    def _mark(self):
        if self.last:
            self.tokmarks[str(int(iso_to_ts(self.last) // 3600))] = self.tokens
            if len(self.tokmarks) > 220:
                for k in sorted(self.tokmarks, key=int)[:-200]:
                    del self.tokmarks[k]

    def tokens_since(self, ts):
        """Bu oturumun verilen zamandan sonra harcadığı token."""
        before = [v for h, v in self.tokmarks.items() if (int(h) + 1) * 3600 <= ts]
        after = [h for h in self.tokmarks if (int(h) + 1) * 3600 > ts]
        if not after:
            return 0
        return max(0, self.tokens - (max(before) if before else 0))

    def _ev(self, kind, text):
        self.events.append([self.last, kind, (text or "").strip().split("\n")[0][:140]])
        if self.last and kind != "stop":
            h = str(int(iso_to_ts(self.last) // 3600))
            self.hours[h] = self.hours.get(h, 0) + 1
        if len(self.events) > 500:
            del self.events[:-400]

    def to_dict(self):
        d = dict(self.__dict__)
        d.pop("rest", None)
        return d

    @classmethod
    def from_dict(cls, d):
        s = cls(d["agent"], d["path"])
        s.__dict__.update(d)
        s.rest = b""
        return s

    def _stamp(self, ts):
        if ts:
            self.first = self.first or ts
            self.last = ts

    def feed(self, raw):
        try:
            d = json.loads(raw)
        except Exception:
            return
        if self.agent == "codex":
            self._feed_codex(d)
        else:
            self._feed_claude(d)

    def _feed_codex(self, d):
        t = d.get("type")
        p = d.get("payload") or {}
        self._stamp(d.get("timestamp"))
        if t == "session_meta":
            if self.sid is None:  # alt ajan dosyaları ana oturumun geçmişini de içerebilir; ilk kayıt kendisidir
                self.sid = p.get("id")
                src = p.get("source")
                if isinstance(src, dict) and isinstance(src.get("subagent"), dict):
                    sp = src["subagent"].get("thread_spawn") or {}
                    self.parent = sp.get("parent_thread_id") or p.get("parent_thread_id")
                    self.nick = sp.get("agent_nickname") or p.get("agent_nickname")
                    self.role = (sp.get("agent_path") or "").rstrip("/").rsplit("/", 1)[-1] or None
            self.cwd = p.get("cwd") or self.cwd
        elif t == "turn_context":
            self.cwd = p.get("cwd") or self.cwd
        elif t == "event_msg":
            pt = p.get("type")
            if pt == "task_started":
                self.turns += 1
                self.running = True
                self.task_start = self.last
                self.task_edits0 = sum(self.touched.values())
                self.task_fails = 0
            elif pt in ("task_complete", "turn_aborted", "task_aborted"):
                self.running = False
                self._ev("done" if pt == "task_complete" else "stop", p.get("last_agent_message") or "")
            elif pt == "token_count":
                tt = ((p.get("info") or {}).get("total_token_usage") or {}).get("total_tokens")
                if tt:
                    self.tokens = tt
                    self._mark()
            elif pt == "item_completed":
                it = p.get("item") or {}
                if it.get("type") == "FileChange" and isinstance(it.get("changes"), dict):
                    if not self.fcmode:  # FileChange kayıtları varsa yama metnini saymayı bırak, çift sayılmasın
                        self.fcmode, self.touched = True, {}
                    for fp in it["changes"]:
                        self.touched[fp] = self.touched.get(fp, 0) + 1
                elif it.get("type") == "CommandExecution" and str(it.get("exit_code", "0")) not in ("0", "None"):
                    self.task_fails += 1
                if it.get("type") == "UserMessage":
                    self.waiting = None
                    for c in it.get("content") or []:
                        if c.get("type") == "text":
                            txt = (c.get("text") or "").strip()
                            if txt and not txt.startswith("# Files mentioned"):
                                self.prompt = self.prompt or txt[:120]
                                self.last_prompt = txt[:120]
                                self._ev("prompt", txt)
                            break
        elif t == "response_item" and p.get("type") in ("custom_tool_call", "function_call"):
            if p.get("name") in ("request_user_input_async", "request_user_input"):
                self.waiting = self.last
                self._ev("ask", "")
            inp = p.get("input") or p.get("arguments") or ""
            if isinstance(inp, str) and not self.fcmode:
                for m in PATCH_RE.finditer(inp):
                    fp = m.group(1).strip()
                    self.touched[fp] = self.touched.get(fp, 0) + 1

    def _feed_claude(self, d):
        t = d.get("type")
        if t not in ("user", "assistant"):
            return
        self._stamp(d.get("timestamp"))
        self.sid = d.get("sessionId") or self.sid
        self.cwd = d.get("cwd") or self.cwd
        msg = d.get("message") or {}
        content = msg.get("content")
        if t == "user":
            text = content if isinstance(content, str) else None
            if isinstance(content, list):
                if any(c.get("type") == "tool_result" for c in content if isinstance(c, dict)):
                    self.running = True
                    return
                for c in content:
                    if isinstance(c, dict) and c.get("type") == "text":
                        text = c.get("text")
                        break
            if text and not text.startswith("<"):
                self.turns += 1
                self.running = True
                self.prompt = self.prompt or text.strip()[:120]
                self.last_prompt = text.strip()[:120]
                self._ev("prompt", text)
        else:
            u = msg.get("usage") or {}
            self.tokens += sum(u.get(k) or 0 for k in ("input_tokens", "output_tokens",
                                                       "cache_read_input_tokens", "cache_creation_input_tokens"))
            self._mark()
            for c in content or []:
                if isinstance(c, dict) and c.get("type") == "tool_use" and c.get("name") in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
                    fp = (c.get("input") or {}).get("file_path") or (c.get("input") or {}).get("notebook_path")
                    if fp:
                        self.touched[fp] = self.touched.get(fp, 0) + 1
            self.running = msg.get("stop_reason") == "tool_use"
            if msg.get("stop_reason") == "end_turn":
                txt = next((c.get("text") for c in content or [] if isinstance(c, dict) and c.get("type") == "text"), "")
                self._ev("done", txt)

    def read_more(self):
        """Dosyanın yeni eklenen kısmını okur."""
        try:
            size = os.path.getsize(self.path)
        except OSError:
            return
        if size < self.offset:  # dosya baştan yazılmış
            self.__init__(self.agent, self.path)
        if size == self.offset:
            return
        with open(self.path, "rb") as f:
            f.seek(self.offset)
            chunk = f.read()
        self.offset += len(chunk)
        data = self.rest + chunk
        lines = data.split(b"\n")
        self.rest = lines.pop()
        for ln in lines:
            if ln.strip():
                self.feed(ln)

    def stuck_reason(self, now):
        """Görev sürüyor ama ilerleme yoksa nedenini döndürür."""
        if not self.running or not self.last or self.waiting:
            return None
        idle = now - iso_to_ts(self.last)
        if 8 * 60 < idle < LIVE_RUNNING_SEC:
            return f"{int(idle // 60)} dakikadır hiç kayıt yok"
        if self.task_start and now - iso_to_ts(self.task_start) > 25 * 60 and sum(self.touched.values()) == self.task_edits0 and idle < LIVE_RUNNING_SEC:
            return f"{int((now - iso_to_ts(self.task_start)) // 60)} dakikadır dosya değişmedi"
        if self.task_fails >= 8:
            return f"bu görevde {self.task_fails} komut hata verdi"
        return None

    def is_live(self, now):
        if not self.last:
            return False
        age = now - iso_to_ts(self.last)
        return age < LIVE_IDLE_SEC or (self.running and age < LIVE_RUNNING_SEC)


def decompress_lines(path):
    """.zst dosyasını satır satır açar: önce zstandard modülü, yoksa zstd programı."""
    try:
        import zstandard  # type: ignore
        with open(path, "rb") as f:
            reader = zstandard.ZstdDecompressor().stream_reader(f)
            buf = b""
            while True:
                chunk = reader.read(1 << 20)
                if not chunk:
                    break
                buf += chunk
                *lines, buf = buf.split(b"\n")
                yield from lines
            if buf:
                yield buf
        return
    except ImportError:
        pass
    exe = shutil.which("zstd")
    if not exe:
        raise RuntimeError("zstd yok")
    proc = subprocess.Popen([exe, "-dcq", path], stdout=subprocess.PIPE)
    yield from proc.stdout
    proc.wait()


# ---------------------------------------------------------------- Gemini (Antigravity + Gemini CLI)
FRAC_RE = re.compile(r"(\.\d{6})\d+")


def gem_time(v):
    """Antigravity zamanını ('2026-11-21 01:24:16.2831367+00:00') Codex'teki biçime çevirir."""
    if not v or str(v).startswith("0001-"):
        return None
    t = FRAC_RE.sub(r"\1", str(v).strip().replace(" ", "T", 1))
    try:
        d = datetime.fromisoformat(t.replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def uri_to_path(u):
    u = urllib.parse.unquote(u or "")
    if u.startswith("file://"):
        u = u[7:]
    if re.match(r"^/[A-Za-z]:", u):
        u = u[1:]
    return os.path.normpath(u) if u else None


def _sqlite_rows(path, sql):
    """Antigravity açıkken de okunabilsin diye salt okunur açar; olmazsa kopyasını okur."""
    try:
        con = sqlite3.connect("file:" + urllib.request.pathname2url(path) + "?mode=ro", uri=True, timeout=2)
        try:
            return con.execute(sql).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        tmp = tempfile.mkdtemp(prefix="orrery-")
        try:
            dst = os.path.join(tmp, "s.db")
            shutil.copy2(path, dst)
            for ext in ("-wal", "-shm"):
                if os.path.exists(path + ext):
                    shutil.copy2(path + ext, dst + ext)
            con = sqlite3.connect(dst)
            try:
                return con.execute(sql).fetchall()
            finally:
                con.close()
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


AG_COLS = ("conversation_id", "title", "preview", "step_count", "last_modified_time", "workspace_uris", "status",
           "source", "agent_name", "parent_conversation_id", "not_fully_idle", "killed", "last_user_input_time")


def antigravity_sessions(db):
    """Antigravity'nin konuşma özet tablosundan oturum özetleri üretir (IDE ve CLI)."""
    rows = _sqlite_rows(db, "select " + ",".join(AG_COLS) + " from conversation_summaries")
    out = []
    for r in rows:
        d = dict(zip(AG_COLS, r))
        last = gem_time(d["last_modified_time"])
        if not last:
            continue
        s = Session("gemini", db + "#" + d["conversation_id"])
        s.sid = d["conversation_id"]
        try:
            uris = json.loads(d["workspace_uris"] or "[]")
        except ValueError:
            uris = []
        s.cwd = uri_to_path(uris[0]) if uris else None
        title = (d["title"] or "").strip() or (d["preview"] or "").strip().split("\n")[0][:120]
        s.prompt = s.last_prompt = title or None
        s.turns = int(d["step_count"] or 0)
        status = (d["status"] or "").upper()
        killed = str(d["killed"]) in ("1", "True", "true")
        s.running = not killed and (("RUNNING" in status) or str(d["not_fully_idle"]) in ("1", "True", "true"))
        if d["parent_conversation_id"]:
            s.parent = d["parent_conversation_id"]
            s.nick = d["agent_name"] or "alt ajan"
            s.role = d["agent_name"] or ""
        asked = gem_time(d["last_user_input_time"])
        if asked and asked <= last:
            s.first = s.last = asked
            s._ev("prompt", title)
        s._stamp(last)
        if not s.running and last != asked:
            s._ev("stop" if killed else "done", title)
        if any(w in status for w in ("WAIT", "INPUT", "APPROV", "USER")):
            s.waiting = last
        s.first = s.first or last
        out.append(s)
    return out


def _gem_text(c):
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return " ".join(_gem_text(x) for x in c)
    if isinstance(c, dict):
        return c.get("text") or ""
    return ""


def gemini_cli_session(path, cwd):
    """Gemini CLI oturum dosyası (~/.gemini/tmp/<proje>/chats/session-*.json ya da .jsonl)."""
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    try:
        doc = json.loads(raw)
        msgs = (doc.get("messages") or []) if isinstance(doc, dict) else (doc if isinstance(doc, list) else [])
        meta = doc if isinstance(doc, dict) else {}
    except ValueError:
        meta, msgs = {}, []
        for ln in raw.splitlines():
            try:
                x = json.loads(ln)
            except ValueError:
                continue
            if isinstance(x, dict) and ("type" in x or "role" in x):
                msgs.append(x)
            elif isinstance(x, dict):
                meta.update(x)
    s = Session("gemini", path)
    s.sid = meta.get("sessionId") or os.path.splitext(os.path.basename(path))[0]
    s.cwd = cwd
    for m in msgs:
        if not isinstance(m, dict):
            continue
        ts = gem_time(m.get("timestamp"))
        s._stamp(ts)
        kind = (m.get("type") or m.get("role") or "").lower()
        tk = m.get("tokens") or {}
        if isinstance(tk, dict):
            s.tokens += int(tk.get("total") or (tk.get("input") or 0) + (tk.get("output") or 0) or 0)
        if kind == "user":
            txt = _gem_text(m.get("content")).strip()
            if txt:
                s.turns += 1
                s.prompt = s.prompt or txt[:200]
                s.last_prompt = txt[:200]
                s._ev("prompt", txt)
        for tc in m.get("toolCalls") or []:
            if not isinstance(tc, dict):
                continue
            a = tc.get("args") or {}
            fp = a.get("file_path") or a.get("absolute_path") or a.get("path")
            if fp and (tc.get("name") or "") in ("write_file", "replace", "edit", "edit_file", "write"):
                s.touched[fp] = s.touched.get(fp, 0) + 1
        s._mark()
    s.first = s.first or gem_time(meta.get("startTime"))
    s.last = s.last or gem_time(meta.get("lastUpdated"))
    return s if s.last else None


def gemini_cwd_map(known_cwds):
    """Gemini CLI klasör adlarını (proje adı ya da yolun SHA-256 özeti) proje yoluna çevirir."""
    m = {}
    pj = load_json(os.path.join(GEMINI_HOME, "projects.json"), {})
    for pth, slug in (pj.get("projects") or {}).items():
        m[slug] = pth
    for c in known_cwds:
        for v in {c, c.rstrip("\\/"), os.path.normpath(c)}:
            m.setdefault(hashlib.sha256(v.encode("utf-8")).hexdigest(), c)
    return m


# ---------------------------------------------------------------- scanner
class Scanner:
    def __init__(self):
        self.sessions = {}      # path -> Session
        self.cache = load_json(CACHE_FILE, {})
        self.skipped = 0
        self.lock = threading.Lock()
        self.state = None
        self.state_at = 0
        self.gem = {}           # kaynak dosya -> (damga, [Session])

    def _zst(self, path):
        rel = os.path.relpath(path, CODEX_HOME).replace("\\", "/")
        mt = int(os.path.getmtime(path))
        size = os.path.getsize(path)
        c = self.cache.get(rel)
        if c and (c.get("size") == size or c.get("mtime") == mt):
            s = Session.from_dict(c["s"])
            s.path = path
            return s
        s = Session("codex", path)
        try:
            for ln in decompress_lines(path):
                if ln.strip():
                    s.feed(ln)
        except Exception:
            self.skipped += 1
            return None
        self.cache[rel] = {"mtime": mt, "size": size, "s": s.to_dict()}
        return s

    def scan(self):
        files = []
        for pat in ("sessions/**/*.jsonl", "sessions/**/*.jsonl.zst", "archived_sessions/**/*.jsonl", "archived_sessions/**/*.jsonl.zst"):
            files += [("codex", f) for f in glob.glob(os.path.join(CODEX_HOME, pat), recursive=True)]
        files += [("claude", f) for f in glob.glob(os.path.join(CLAUDE_HOME, "projects", "*", "*.jsonl"))]
        files += [("claude", f) for f in glob.glob(os.path.join(CLAUDE_HOME, "projects", "*", "*", "subagents", "*.jsonl"))]
        seen = set()
        for agent, f in files:
            seen.add(f)
            s = self.sessions.get(f)
            try:
                if f.endswith(".zst"):
                    if s is None:
                        s = self._zst(f)
                        if s:
                            self.sessions[f] = s
                    continue
                if s is None:
                    s = self.sessions[f] = Session(agent, f)
                    if os.sep + "subagents" + os.sep in f:  # Claude Code alt ajanı
                        s.parent = os.path.basename(os.path.dirname(os.path.dirname(f)))
                        s.nick = os.path.splitext(os.path.basename(f))[0].replace("agent-", "")[:12]
                s.read_more()
            except OSError:
                # Codex bir oturumu açarken .zst dosyasını silip .jsonl yazabiliyor; bir sonraki taramada düzelir
                seen.discard(f)
        try:
            self._scan_gemini(seen)
        except Exception as e:  # Gemini okunamazsa diğer ajanlar etkilenmesin
            print("gemini okuma hatasi:", e)
        for f in list(self.sessions):
            if f not in seen:
                del self.sessions[f]

    def _scan_gemini(self, seen):
        srcs = []
        for sub in ("antigravity", "antigravity-cli"):
            db = os.path.join(GEMINI_HOME, sub, "conversation_summaries.db")
            if os.path.exists(db):
                srcs.append(("ag", db))
        cli = glob.glob(os.path.join(GEMINI_HOME, "tmp", "*", "chats", "session-*.json")) + \
            glob.glob(os.path.join(GEMINI_HOME, "tmp", "*", "chats", "session-*.jsonl"))
        srcs += [("cli", f) for f in cli]
        cmap = gemini_cwd_map({s.cwd for s in self.sessions.values() if s.cwd and s.agent != "gemini"}) if cli else {}
        for kind, f in srcs:
            stamp = tuple(os.path.getmtime(f + x) if os.path.exists(f + x) else 0 for x in ("", "-wal"))
            old = self.gem.get(f)
            if not old or old[0] != stamp:
                try:
                    if kind == "ag":
                        lst = antigravity_sessions(f)
                    else:
                        slot = os.path.basename(os.path.dirname(os.path.dirname(f)))
                        one = gemini_cli_session(f, cmap.get(slot))
                        lst = [one] if one else []
                except Exception as e:
                    print("gemini dosyasi okunamadi:", f, e)
                    lst = old[1] if old else []
                self.gem[f] = old = (stamp, lst)
            for s in old[1]:
                self.sessions[s.path] = s
                seen.add(s.path)

    def save_cache(self):
        try:
            with open(CACHE_FILE, "w", encoding="utf-8") as f:
                json.dump(self.cache, f, ensure_ascii=False)
        except OSError:
            pass

    def get_state(self):
        with self.lock:
            if self.state is None or time.time() - self.state_at > 2:
                try:
                    self.scan()
                except Exception as e:  # tarama hatası sayfayı düşürmesin
                    print("tarama hatasi:", e)
                self.state = build_state(list(self.sessions.values()), self.index())
                try:
                    attach_changes(self.state, list(self.sessions.values()))
                except Exception as e:
                    print("dosya izleme hatasi:", e)
                try:
                    attach_web(self.state)
                except Exception as e:
                    print("claude.ai hatasi:", e)
                self.state_at = time.time()
            return self.state

    def index(self):
        idx = {}
        try:
            with open(os.path.join(CODEX_HOME, "session_index.jsonl"), encoding="utf-8") as f:
                for ln in f:
                    try:
                        d = json.loads(ln)
                        idx[d["id"]] = d.get("thread_name")
                    except Exception:
                        pass
        except OSError:
            pass
        return idx


# ---------------------------------------------------------------- file changes (Claude ya da elle yapılan değişiklikler)
SKIP_DIRS = {"node_modules", "__pycache__", "venv", "dist", "build", "target", "vendor", "out", "coverage"}
SKIP_FILES = {"zst_cache.json", "_ornek_state.json"}


class FileWatch:
    """Proje klasörlerindeki dosya değişikliklerini izler. Codex'in yapmadığı değişiklikler Claude'a (ya da sana) yazılır."""

    def __init__(self):
        self.snap, self.changes, self.at = {}, {}, 0

    def _walk(self, root):
        out, n = {}, 0
        for dp, dns, fns in os.walk(root):
            dns[:] = [x for x in dns if x not in SKIP_DIRS and not x.startswith(".")]
            for f in fns:
                if f in SKIP_FILES or f.endswith((".pyc", ".log", ".tmp", ".lock", ".swp")) or f.startswith("~$"):
                    continue
                fp = os.path.join(dp, f)
                try:
                    out[os.path.relpath(fp, root)] = os.path.getmtime(fp)
                except OSError:
                    pass
                n += 1
                if n > 6000:
                    return out
        return out

    def scan(self, dirs):
        if time.time() - self.at < 8:
            return
        self.at = time.time()
        for d in dirs:
            try:
                files = self._walk(d)
            except Exception:
                continue
            prev = self.snap.get(d)
            ch = self.changes.setdefault(d, [])
            if prev is None:
                cut = time.time() - 12 * 3600
                ch += [[m, p] for p, m in files.items() if m > cut]
            else:
                ch += [[m, p] for p, m in files.items() if m > prev.get(p, 0) + 0.5]
            ch.sort()
            del ch[:-400]
            self.snap[d] = files


WATCH = FileWatch()


def attach_changes(state, sessions):
    now = time.time()
    spans = {}  # dosya -> Codex oturumlarının zaman aralıkları
    for s in sessions:
        if s.agent != "codex" or not s.last or not s.touched:
            continue
        a, b = iso_to_ts(s.first) - 120, iso_to_ts(s.last) + 120
        for fp in s.touched:
            k = os.path.normcase(os.path.normpath(fp if os.path.isabs(fp) else os.path.join(s.cwd or "", fp)))
            spans.setdefault(k, []).append((a, b))
    gspans = [(os.path.normcase(os.path.normpath(s.cwd)), iso_to_ts(s.first) - 60, iso_to_ts(s.last) + 120)
              for s in sessions if s.agent == "gemini" and s.cwd and s.last and s.first]
    dirs = [p["cwd"] for p in state["projects"] if p.get("cwd") and os.path.isdir(p["cwd"])]
    WATCH.scan(dirs)
    nowh = int(now // 3600)
    for p in state["projects"]:
        d = p.get("cwd")
        ch = WATCH.changes.get(d) if d else None
        p["changes"] = []
        if not ch:
            continue
        out = []
        for m, rel in reversed(ch[-120:]):
            k = os.path.normcase(os.path.normpath(os.path.join(d, rel)))
            who = "codex" if any(a <= m <= b for a, b in spans.get(k, [])) else \
                "gemini" if any(k.startswith(c) and a <= m <= b for c, a, b in gspans) else "claude"
            if out and out[-1]["f"] == rel.replace("\\", "/") and abs(iso_to_ts(out[-1]["d"]) - m) < 120:
                continue
            out.append({"d": datetime.fromtimestamp(m, timezone.utc).isoformat(), "f": rel.replace("\\", "/"), "who": who})
        p["changes"] = out[:20]
        cl = [c for c in out if c["who"] == "claude"]
        if not cl:
            continue
        latest = cl[0]
        if latest["d"] > p.get("last", ""):
            p["last"] = latest["d"]
        if now - iso_to_ts(latest["d"]) < 120 and not (p.get("live") and p["live"]["who"] == "codex"):
            p["live"] = {"who": "claude", "t": "dosya düzenliyor: " + latest["f"], "files": True}
        day = [c for c in cl if now - iso_to_ts(c["d"]) < 86400]
        if day:
            p["ev"] = ([{"d": day[0]["d"], "who": "claude", "t": f"{len(day)} dosya değişikliği (Codex dışı)"}] + p["ev"])[:8]
        seen_min = set()
        for c in day:
            b = nowh - int(iso_to_ts(c["d"]) // 3600)
            if 0 <= b < 24:
                state["activity"]["claude"][23 - b] += 1
            mn = c["d"][:16]
            if mn not in seen_min:
                seen_min.add(mn)
                state["feed"].append({"d": c["d"], "who": "claude", "kind": "edit", "t": c["f"], "proj": p["name"], "key": p["key"]})
                state["history"].append([c["d"], p["key"], "claude", "edit", c["f"][:80]])
    state["history"].sort()
    state["feed"].sort(key=lambda e: e["d"], reverse=True)
    del state["feed"][40:]


# ---------------------------------------------------------------- claude.ai (tarayıcı betiği ve elle işaretleme)
# claude.ai sohbetleri bilgisayarda kayıt bırakmaz. İki yol var: tarayıcı betiği (orrery.user.js) Claude yanıt
# yazarken nabız gönderir; ya da panelden "Claude ile çalışıyorum" denir.
WEB = {"chats": {}, "manual": {}, "events": [], "lock": threading.Lock()}
WEB_OPEN_SEC = 25      # bu kadar süredir nabız gelmiyorsa sekme kapalı sayılır
WEB_BUSY_TAIL = 90     # yanıt bittikten sonra bu kadar süre daha canlı görünür
MANUAL_SEC = 3 * 3600  # elle işaret en fazla bu kadar sürer


def _iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def web_beat(body):
    conv = str(body.get("conv") or "")[:80]
    if not conv:
        return
    now = time.time()
    busy = bool(body.get("busy"))
    title = (str(body.get("title") or "").strip() or "claude.ai")[:140]
    with WEB["lock"]:
        c = WEB["chats"].get(conv)
        if c is None:
            c = WEB["chats"][conv] = {"title": title, "url": str(body.get("url") or "")[:300], "busy": False, "busy_at": 0, "seen": now}
        if busy and not c["busy"]:
            WEB["events"].append([_iso(now), conv, "prompt", title])
        elif c["busy"] and not busy:
            WEB["events"].append([_iso(now), conv, "done", title])
        del WEB["events"][:-200]
        c.update(title=title, busy=busy, seen=now)
        if busy:
            c["busy_at"] = now


def web_manual(key, on, title=""):
    with WEB["lock"]:
        if on:
            WEB["manual"][key] = {"until": time.time() + MANUAL_SEC, "t": title, "since": time.time()}
            WEB["events"].append([_iso(time.time()), "manual:" + key, "prompt", title or "claude.ai"])
        else:
            if WEB["manual"].pop(key, None):
                WEB["events"].append([_iso(time.time()), "manual:" + key, "done", title or "claude.ai"])


def attach_web(state):
    now = time.time()
    links = load_json(LINKS_FILE, {})
    chats = load_json(CHATS_FILE, {})
    titles = {}
    for pname, lst in (chats.get("projects") or {}).items():
        for _d, t in lst:
            titles[t.strip().lower()] = pname
    byname = {p["name"]: p for p in state["projects"]}
    bykey = {p["key"]: p for p in state["projects"]}

    def proj_of(conv, title):
        if conv.startswith("manual:"):
            return bykey.get(conv[7:])
        if conv in links:
            return bykey.get(links[conv]) or byname.get(links[conv])
        pn = titles.get((title or "").strip().lower())
        return byname.get(pn) if pn else None

    web = []
    with WEB["lock"]:
        for conv, c in list(WEB["chats"].items()):
            if now - c["seen"] > 3600:
                del WEB["chats"][conv]
                continue
            open_ = now - c["seen"] < WEB_OPEN_SEC
            active = (c["busy"] and open_) or now - c["busy_at"] < WEB_BUSY_TAIL
            p = proj_of(conv, c["title"])
            if p is not None:
                if active and not p.get("live"):
                    p["live"] = {"who": "claude", "t": c["title"], "web": True}
                if c["busy_at"] and _iso(c["busy_at"]) > p.get("last", ""):
                    p["last"] = _iso(c["busy_at"])
            elif open_:
                web.append({"conv": conv, "title": c["title"], "busy": active, "url": c["url"]})
        for key, m in list(WEB["manual"].items()):
            if m["until"] < now:
                del WEB["manual"][key]
                continue
            p = bykey.get(key)
            if p is None:
                continue
            p["manual"] = True
            if not p.get("live"):
                p["live"] = {"who": "claude", "t": m["t"] or "claude.ai", "manual": True}
            p["last"] = max(p.get("last", ""), _iso(now))
        events = list(WEB["events"])
    nowh = int(now // 3600)
    for d, conv, kind, title in events:
        ts = iso_to_ts(d)
        if now - ts > 86400:
            continue
        p = proj_of(conv, title)
        state["feed"].append({"d": d, "who": "claude", "kind": kind, "t": title, "proj": p["name"] if p else "claude.ai", "key": p["key"] if p else None})
        if p:
            state["history"].append([d, p["key"], "claude", kind, title[:80]])
            p["ev"] = ([{"d": d, "who": "claude", "t": title}] + [e for e in p["ev"] if not (e["t"] == title and e["d"][:15] == d[:15])])[:8]
        if kind == "prompt":
            b = nowh - int(ts // 3600)
            if 0 <= b < 24:
                state["activity"]["claude"][23 - b] += 1
    state["claude_web"] = web
    state["history"].sort()
    state["feed"].sort(key=lambda e: e["d"], reverse=True)
    del state["feed"][40:]


# ---------------------------------------------------------------- git
GIT = shutil.which("git")
_git_cache = {}


def _run(args, cwd):
    kw = {"creationflags": 0x08000000} if sys.platform == "win32" else {}  # konsol penceresi açmasın
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=4, **kw)
    return r.stdout if r.returncode == 0 else None


def git_info(cwd):
    if not GIT or not cwd or not os.path.isdir(cwd):
        return None
    c = _git_cache.get(cwd)
    if c and time.time() - c[0] < 20:
        return c[1]
    info = None
    try:
        st = _run([GIT, "status", "--porcelain=v1", "-b"], cwd)
        if st is not None:
            lines = st.splitlines()
            head = lines[0][3:] if lines and lines[0].startswith("## ") else ""
            branch = head.split("...")[0].replace("No commits yet on ", "")
            ahead = re.search(r"ahead (\d+)", head)
            behind = re.search(r"behind (\d+)", head)
            info = {"branch": branch, "dirty": len(lines) - 1, "ahead": int(ahead.group(1)) if ahead else 0,
                    "behind": int(behind.group(1)) if behind else 0, "remote": "..." in head}
            lg = _run([GIT, "log", "-1", "--format=%cI%x09%s"], cwd)
            if lg and "\t" in lg:
                d, msg = lg.strip().split("\t", 1)
                info["last"] = datetime.fromisoformat(d).astimezone(timezone.utc).isoformat()
                info["msg"] = msg[:100]
    except Exception:
        info = None
    _git_cache[cwd] = (time.time(), info)
    return info


# ---------------------------------------------------------------- GitHub (gh CLI varsa)
GH = shutil.which("gh")
_gh_cache, _gh_want = {}, set()


def gh_info(cwd):
    if not GH or not cwd or not os.path.isdir(os.path.join(cwd, ".git")):
        return None
    _gh_want.add(cwd)
    return _gh_cache.get(cwd)


def _gh_loop():
    while True:
        for cwd in list(_gh_want):
            info = {}
            try:
                out = _run([GH, "pr", "list", "--state", "open", "--limit", "5", "--json", "number,title,isDraft,url,statusCheckRollup"], cwd)
                if out is not None:
                    prs = []
                    for pr in json.loads(out or "[]"):
                        checks = pr.get("statusCheckRollup") or []
                        concl = [(c.get("conclusion") or c.get("state") or "").upper() for c in checks]
                        ci = "fail" if any(c in ("FAILURE", "ERROR", "TIMED_OUT", "CANCELLED") for c in concl) else \
                             "pending" if any(c in ("", "PENDING", "IN_PROGRESS", "QUEUED") for c in concl) and concl else \
                             "ok" if concl else None
                        prs.append({"n": pr.get("number"), "t": (pr.get("title") or "")[:80], "draft": pr.get("isDraft"), "url": pr.get("url"), "ci": ci})
                    info["prs"] = prs
                out = _run([GH, "run", "list", "--limit", "1", "--json", "status,conclusion,name,createdAt,url"], cwd)
                if out:
                    r = (json.loads(out) or [None])[0]
                    if r:
                        info["run"] = {"name": r.get("name"), "status": r.get("status"), "conclusion": r.get("conclusion"), "d": r.get("createdAt"), "url": r.get("url")}
            except Exception:
                pass
            _gh_cache[cwd] = info or None
            time.sleep(1)
        time.sleep(90)


# ---------------------------------------------------------------- weekly report
def build_report(days=7):
    now = time.time()
    since = now - days * 86400
    st = SCANNER.get_state()
    rows = []
    sess = list(SCANNER.sessions.values())
    per = {}
    for s in sess:
        key = KEYMAP.get(s.path)
        if not key:
            continue
        r = per.setdefault(key, {"buckets": set(), "prompts": 0, "done": 0, "ask": 0, "tokens": 0, "edits": 0})
        r["tokens"] += s.tokens_since(since)
        recent = False
        for d, kind, _ in s.events:
            ts = iso_to_ts(d) if d else 0
            if ts >= since:
                recent = True
                r["buckets"].add(int(ts // 600))
                field = {"prompt": "prompts", "done": "done", "ask": "ask"}.get(kind)
                if field:
                    r[field] += 1
        if recent:
            r["edits"] += sum(s.touched.values())
    for p in st["projects"]:
        r = per.get(p["key"], {"buckets": set(), "prompts": 0, "done": 0, "ask": 0, "tokens": 0, "edits": 0})
        commits = None
        if p.get("cwd") and os.path.isdir(os.path.join(p["cwd"], ".git")) and GIT:
            try:
                out = _run([GIT, "rev-list", "--count", f"--since={days}.days", "HEAD"], p["cwd"])
                commits = int(out.strip()) if out and out.strip().isdigit() else None
            except Exception:
                commits = None
        ext = len([c for c in p.get("changes", []) if c["who"] == "claude" and iso_to_ts(c["d"]) >= since])
        mins = len(r["buckets"]) * 10
        if mins or commits or ext:
            rows.append({"name": p["name"], "key": p["key"], "minutes": mins, "prompts": r["prompts"], "done": r["done"], "ask": r["ask"],
                         "tokens": r["tokens"], "edits": r["edits"], "commits": commits, "claude_files": ext})
    rows.sort(key=lambda x: (x["minutes"], x["commits"] or 0), reverse=True)
    return {"days": days, "from": datetime.fromtimestamp(since, timezone.utc).isoformat(), "to": datetime.now(timezone.utc).isoformat(), "rows": rows}


# ---------------------------------------------------------------- grouping into projects
def project_key(cwd, aliases):
    c = (cwd or "").replace("/", "\\")
    segs = [x for x in c.split("\\") if x]
    for mark in ("work", "outputs"):
        if mark in segs[:-1]:
            name = segs[segs.index(mark) + 1]
            return aliases.get(name.lower(), name)
    if "proje" in segs[:-1]:
        name = segs[segs.index("proje") + 1]
        return aliases.get(name.lower(), name)
    if segs and segs[-1].lower() in aliases:
        return aliases[segs[-1].lower()]
    for k, v in aliases.items():
        if k.startswith("cwd:") and k[4:].lower() in c.lower():
            return v
    return None


KEYMAP = {}


def build_state(sessions, idx):
    now = time.time()
    midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    cfg = load_json(CONFIG_FILE, {})
    aliases = {k.lower(): v for k, v in (cfg.get("aliases") or {}).items()}
    min_edits = cfg.get("min_edits_for_planet", 50)
    chats = load_json(CHATS_FILE, {})

    groups, belt, evsrc = {}, [], []
    # aynı Codex oturumu hem .zst hem .jsonl olarak durabilir: en yenisini tut
    best = {}
    for s in sessions:
        if not s.last:
            continue
        k = (s.agent, os.path.basename(s.path).replace(".zst", ""))
        if k not in best or (best[k].last or "") < s.last:
            best[k] = s
    sidkey = {}
    ordered = sorted(best.values(), key=lambda s: s.parent is not None)  # önce ana oturumlar
    for s in ordered:
        name = idx.get(s.sid) if s.agent == "codex" else None
        title = (name or s.last_prompt or s.prompt or "Adsız oturum").strip().split("\n")[0][:70]
        edits = sum(s.touched.values())
        live = s.is_live(now)
        sub = s.parent is not None
        key = sidkey.get(s.parent) if sub else None
        key = key or project_key(s.cwd, aliases)
        if not key and (edits >= min_edits or live):
            key = "cwd:" + (s.cwd or s.path)
        if not sub and s.sid:
            sidkey[s.sid] = key
        item = {"s": s, "title": title, "edits": edits, "live": live, "sub": sub}
        KEYMAP[s.path] = key
        if key:
            groups.setdefault(key, []).append(item)
        elif not sub:
            belt.append({"d": s.last, "n": title, "who": s.agent, "ed": edits, "k": round(s.tokens / 1e6, 1)})
            evsrc.append((s, title, None))

    projects = []
    for key, items in groups.items():
        ss = [i["s"] for i in items]
        name = key
        if key.startswith("cwd:"):
            named = sorted(items, key=lambda i: i["s"].last, reverse=True)
            name = named[0]["title"]
        cwds = [s.cwd for s in ss if s.cwd]
        mods = {}
        for s in ss:
            for fp, n in s.touched.items():
                f = fp.replace("\\", "/")
                for c in cwds:
                    cc = c.replace("\\", "/").rstrip("/") + "/"
                    if f.lower().startswith(cc.lower()):
                        f = f[len(cc):]
                        break
                parts = [x for x in f.split("/") if x]
                parts = [x for x in parts[:-1] if not BAD_SEG.match(x)] + parts[-1:]
                m = parts[0] if len(parts) > 1 else "kök dizin"
                if BAD_SEG.match(m) or ":" in m:
                    continue
                mods[m] = mods.get(m, 0) + n
        live_items = sorted([i for i in items if i["live"]], key=lambda i: (not i["sub"], i["s"].last), reverse=True)
        live = None
        if live_items:
            li = live_items[0]
            nsub = sum(1 for i in live_items if i["sub"])
            if li["sub"]:
                live = {"who": li["s"].agent, "t": f'{li["s"].nick or "alt ajan"}: {li["s"].role or li["title"]}'}
            else:
                live = {"who": li["s"].agent, "t": li["s"].last_prompt or li["title"]}
            if nsub:
                live["subs"] = nsub
        waiting = None
        for i in sorted(items, key=lambda i: i["s"].last, reverse=True):
            w = i["s"].waiting
            if w and now - iso_to_ts(w) < 6 * 3600:
                waiting = {"who": i["s"].agent, "since": w, "t": (i["s"].nick + ": " if i["sub"] and i["s"].nick else "") + i["title"]}
                break
        stuck = None
        for i in items:
            r = i["s"].stuck_reason(now)
            if r:
                stuck = {"who": i["s"].agent, "t": r}
                break
        agents = [{"nick": i["s"].nick or "alt ajan", "role": i["s"].role or "", "who": i["s"].agent, "live": i["live"],
                   "d": i["s"].last, "turns": i["s"].turns, "k": round(i["s"].tokens / 1e6, 1), "t": i["title"]}
                  for i in sorted([i for i in items if i["sub"]], key=lambda i: (i["live"], i["s"].last), reverse=True)[:14]]
        items = [i for i in items if not i["sub"]] or items
        ss = [i["s"] for i in items]
        ev = [{"d": i["s"].last, "who": i["s"].agent,
               "t": i["title"] + (f" · {i['edits']} dosya" if i["edits"] else "") + f" · {i['s'].turns} tur"}
              for i in sorted(items, key=lambda i: i["s"].last, reverse=True)[:8]]
        for s in ss:
            evsrc.append((s, name, key))
        cx = [s for s in ss if s.agent == "codex"]
        cl = [s for s in ss if s.agent == "claude"]
        gm = [s for s in ss if s.agent == "gemini"]
        sess = [{"who": i["s"].agent, "t": i["title"], "d": i["s"].last, "live": i["live"], "turns": i["s"].turns,
                 "k": round(i["s"].tokens / 1e6, 1), "id": os.path.basename(i["s"].path).replace(".jsonl", "").replace(".zst", "")[-36:]}
                for i in sorted(items, key=lambda i: i["s"].last, reverse=True)[:10]]
        today = {"codex": sum(s.tokens_since(midnight) for s in cx), "claude": sum(s.tokens_since(midnight) for s in cl), "gemini": sum(s.tokens_since(midnight) for s in gm)}
        projects.append({"gh": gh_info(cwds[-1] if cwds else None), "waiting": waiting, "stuck": stuck, "agents": agents, "sessions": sess, "today": today, "git": git_info(cwds[-1] if cwds else None),
            "key": key, "name": name, "cwd": cwds[-1] if cwds else "",
            "codex": {"s": len(cx), "k": sum(s.tokens for s in cx), "e": sum(sum(s.touched.values()) for s in cx)},
            "claude": {"s": len(cl), "k": sum(s.tokens for s in cl), "e": sum(sum(s.touched.values()) for s in cl)},
            "gemini": {"s": len(gm), "k": sum(s.tokens for s in gm), "e": sum(sum(s.touched.values()) for s in gm)},
            "mods": sorted(mods.items(), key=lambda x: -x[1])[:6],
            "ev": ev, "live": live,
        })

    # claude.ai sohbetleri (elle eşlenmiş, claude_chats.json içinde düzenlenebilir)
    byname = {p["name"]: p for p in projects}
    for pname, lst in (chats.get("projects") or {}).items():
        p = byname.get(pname)
        if not p:
            pth = (chats.get("paths") or {}).get(pname)
            p = byname[pname] = {"key": "chat:" + pname, "name": pname, "cwd": pth or "claude.ai sohbeti", "git": git_info(pth),
                                 "codex": {"s": 0, "k": 0, "e": 0}, "claude": {"s": 0, "k": 0, "e": 0}, "gemini": {"s": 0, "k": 0, "e": 0},
                                 "mods": [], "ev": [], "live": None}
            projects.append(p)
        p["chats"] = len(lst)
        p.setdefault("sessions", [])
        p["ev"] += [{"d": d + ":00Z" if len(d) == 16 else d, "who": "claude", "t": t} for d, t in lst]
        p["ev"].sort(key=lambda e: e["d"], reverse=True)
        p["ev"] = p["ev"][:8]
    for d, t in chats.get("belt") or []:
        belt.append({"d": d + ":00Z" if len(d) == 16 else d, "n": t, "who": "claude", "ed": 0, "k": 0})
    tday = {"codex": 0, "claude": 0, "gemini": 0}
    for s in best.values():
        tday[s.agent] += s.tokens_since(midnight)
    for p in projects:
        p.setdefault("chats", 0)
        p.setdefault("sessions", [])
        p.setdefault("agents", [])
        p.setdefault("waiting", None)
        p.setdefault("stuck", None)
        p.setdefault("today", {"codex": 0, "claude": 0, "gemini": 0})
        p.setdefault("git", None)
        p.setdefault("gh", gh_info(p.get("cwd")) if p.get("cwd") and os.path.isdir(p.get("cwd") or "") else None)
        p["last"] = max([e["d"] for e in p["ev"]] or ["1970-01-01T00:00:00Z"])
    belt.sort(key=lambda b: b["d"], reverse=True)
    feed, act, hist = [], {"claude": [0] * 24, "codex": [0] * 24, "gemini": [0] * 24}, []
    for s, name, key in evsrc:
        for d, kind, text in s.events:
            if d:
                feed.append({"d": d, "who": s.agent, "kind": kind, "t": text, "proj": name, "key": key})
                if key and now - iso_to_ts(d) < 86400:
                    hist.append([d, key, s.agent, kind, text[:80]])
        nowh = int(now // 3600)
        for h, n in s.hours.items():
            b = nowh - int(h)
            if 0 <= b < 24:
                act[s.agent][23 - b] += n
    feed.sort(key=lambda e: e["d"], reverse=True)
    return {"now": datetime.now(timezone.utc).isoformat(), "projects": projects, "belt": belt, "feed": feed[:40], "activity": act, "today": tday, "history": sorted(hist)[-1500:],
            "sources": {"codex": os.path.isdir(CODEX_HOME), "claude_code": os.path.isdir(os.path.join(CLAUDE_HOME, "projects")), "gemini": os.path.isdir(GEMINI_HOME)}}


# ---------------------------------------------------------------- http
SCANNER = Scanner()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = self.path.split("?")[0]
        if self.headers.get("X-Orrery") != "1" or path not in ("/api/open", "/api/code", "/api/task", "/api/quit", "/api/web", "/api/manual", "/api/chatlink"):
            return self._send(403, b"no", "text/plain")
        if path == "/api/quit":
            self._send(200, b"ok", "text/plain")
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except Exception:
            body = {}
        if path == "/api/web":
            web_beat(body)
            return self._send(200, b"ok", "text/plain")
        if path in ("/api/manual", "/api/chatlink"):
            st = SCANNER.state or {}
            key = body.get("key")
            if key and not any(p["key"] == key for p in st.get("projects", [])):
                return self._send(404, b"proje yok", "text/plain")
            if path == "/api/manual":
                web_manual(key, bool(body.get("on")), str(body.get("t") or "")[:140])
            else:
                conv = str(body.get("conv") or "")[:80]
                links = load_json(LINKS_FILE, {})
                if key:
                    links[conv] = key
                else:
                    links.pop(conv, None)
                os.makedirs(USER_DIR, exist_ok=True)
                with open(LINKS_FILE, "w", encoding="utf-8") as f:
                    json.dump(links, f, ensure_ascii=False, indent=1)
            SCANNER.state_at = 0  # bir sonraki istekte hemen yansısın
            return self._send(200, b"ok", "text/plain")
        st = SCANNER.state or {}
        p = next((p for p in st.get("projects", []) if p["key"] == body.get("key")), None)
        cwd = p and p.get("cwd")
        if not cwd or not os.path.isdir(cwd):
            return self._send(404, b"klasor yok", "text/plain")
        if path == "/api/task":
            prompt = (body.get("prompt") or "").strip()
            codex = shutil.which("codex")
            if not prompt:
                return self._send(400, "Görev boş".encode("utf-8"), "text/plain; charset=utf-8")
            if not codex:
                return self._send(404, "Codex CLI bulunamadı. Kurmak için: npm i -g @openai/codex  ve sonra: codex login".encode("utf-8"), "text/plain; charset=utf-8")
            os.makedirs(TASK_DIR, exist_ok=True)
            log = open(os.path.join(TASK_DIR, time.strftime("%Y%m%d-%H%M%S") + ".log"), "w", encoding="utf-8")
            kw = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
            try:
                subprocess.Popen([codex, "exec", "--full-auto", prompt], cwd=cwd, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kw)
            except Exception as e:
                return self._send(500, str(e).encode("utf-8"), "text/plain; charset=utf-8")
            return self._send(200, b"ok", "text/plain")
        try:
            if path == "/api/open":
                if sys.platform == "win32":
                    os.startfile(cwd)  # type: ignore[attr-defined]
                else:
                    subprocess.Popen(["xdg-open", cwd])
            else:
                subprocess.Popen(["code", cwd], shell=(sys.platform == "win32"))
        except Exception as e:
            return self._send(500, str(e).encode("utf-8"), "text/plain")
        self._send(200, b"ok", "text/plain")

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/api/ping":
            return self._send(200, b"orrery", "text/plain")
        if path == "/api/report":
            body = json.dumps(build_report(), ensure_ascii=False).encode("utf-8")
            return self._send(200, body, "application/json; charset=utf-8")
        if path == "/api/state":
            body = json.dumps(SCANNER.get_state(), ensure_ascii=False).encode("utf-8")
            return self._send(200, body, "application/json; charset=utf-8")
        if path == "/":
            path = "/index.html"
        types = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".json": "application/json", ".jpg": "image/jpeg", ".png": "image/png"}
        if path == "/orrery.user.js":  # Tampermonkey bu adresi açınca kurulum ekranını gösterir
            with open(os.path.join(HERE, "orrery.user.js"), "rb") as f:
                return self._send(200, f.read().replace(b"__PORT__", str(PORT).encode()), types[".js"])
        full = os.path.normpath(os.path.join(HERE, path.lstrip("/")))
        ext = os.path.splitext(full)[1]
        if full.startswith(HERE) and ext in types and os.path.isfile(full) and not full.endswith(("projects.json", "zst_cache.json", "claude_chats.json")):
            with open(full, "rb") as f:
                return self._send(200, f.read(), types[ext])
        self._send(404, b"not found", "text/plain")


def main():
    if "--build-zst-cache" in sys.argv:
        SCANNER.scan()
        SCANNER.save_cache()
        print("cache:", len(SCANNER.cache), "skipped:", SCANNER.skipped)
        return
    if "--dump" in sys.argv:
        print(json.dumps(SCANNER.get_state(), ensure_ascii=False, indent=1)[:4000])
        return
    url = f"http://localhost:{PORT}"
    try:  # zaten çalışan bir Orrery varsa sadece tarayıcıyı aç
        import urllib.request
        if urllib.request.urlopen(url + "/api/ping", timeout=1).read() == b"orrery":
            print("Orrery zaten calisiyor:", url)
            if "--no-browser" not in sys.argv:
                webbrowser.open(url)
            return
    except Exception:
        pass
    if GH:
        threading.Thread(target=_gh_loop, daemon=True).start()
    print("Orrery loglari okuyor...")
    SCANNER.get_state()
    SCANNER.save_cache()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Orrery hazir: {url}  (kapatmak icin bu pencereyi kapat)")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    srv.serve_forever()


if __name__ == "__main__":
    main()
