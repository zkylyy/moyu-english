# -*- coding: utf-8 -*-
"""
词库读取（只读复用 D:\\单词\\Resources\\inami.db）+ 艾宾浩斯遗忘曲线调度引擎 + 打卡统计。
所有个人学习进度、AI 例句缓存与配置保存在本地 toastfish_plus.db，不改动原 ToastFish 数据库。
"""

import os
import sqlite3
import time
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Tuple

from phrases_builtin import BUILTIN_PHRASES

ORIGINAL_DB_PATH = r"D:\单词\Resources\inami.db"
APP_DIR = os.path.dirname(os.path.abspath(__file__))
LOCAL_DB_PATH = os.path.join(APP_DIR, "toastfish_plus.db")

WORDBOOKS = [
    ("PHRASES", "🔥 短句跟读（美股/职场/日常/雅思）"),
    ("IELTS_3", "🎯 雅思核心词库 (IELTS_3 · 3297词)"),
    ("BOOKMARKS", "⭐ 我的标记本（专项集中复习）"),
    ("CET6_3", "📘 六级核心词库 (CET6_3 · 2257词)"),
    ("CET4_3", "📗 四级核心词库 (CET4_3 · 2514词)"),
    ("TOEFL_2", "📙 托福词库 (TOEFL_2 · 7366词)"),
    ("KaoYan_2", "📕 考研词库 (KaoYan_2 · 4347词)"),
]

DEFAULT_CONFIG = {
    "book": "IELTS_3",
    "interval_sec": "120",       # 默认 2 分钟弹一条，可自由调 10~1800 秒
    "popup_duration": "12",      # 弹窗停留秒数（鼠标悬停会自动暂停倒计时）
    "accent": "2",               # 2=美音, 1=英音
    "auto_speak": "0",           # 默认工位静音，点击才播；回家可勾选自动朗读
    "auto_popup": "0",           # 默认不突然弹窗打扰，到点只亮 Note 琥珀色提醒点
    "muted": "0",                # 专注静音/暂停推送
    "ai_api_base": "https://generativelanguage.googleapis.com/v1beta/openai",
    "ai_api_key": "",
    "ai_model": "gemini-3.5-flash-lite",
    "ai_scene": "雅思6.5 + 美股/职场日常",
    "pos_x": "",
    "pos_y": "",
}


class SRSEngine:
    def __init__(self, local_db: str = LOCAL_DB_PATH, source_db: str = ORIGINAL_DB_PATH):
        self.local_db = local_db
        self.source_db = source_db
        self._init_local_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.local_db)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_local_db(self):
        with self._conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS config (
                    k TEXT PRIMARY KEY,
                    v TEXT
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS progress (
                    item_key TEXT PRIMARY KEY,
                    book TEXT NOT NULL,
                    word TEXT NOT NULL,
                    reps INTEGER DEFAULT 0,
                    ease REAL DEFAULT 2.5,
                    interval_sec REAL DEFAULT 0,
                    next_review REAL DEFAULT 0,
                    last_result TEXT DEFAULT '',
                    updated_at REAL DEFAULT 0
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS daily_stats (
                    day TEXT PRIMARY KEY,
                    reviewed INTEGER DEFAULT 0,
                    known INTEGER DEFAULT 0
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS ai_cache (
                    cache_key TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    created_at REAL DEFAULT 0
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS bookmarks (
                    item_key TEXT PRIMARY KEY,
                    book TEXT NOT NULL,
                    word TEXT NOT NULL,
                    created_at REAL DEFAULT 0
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS highlights (
                    item_key TEXT NOT NULL,
                    phrase TEXT NOT NULL,
                    created_at REAL DEFAULT 0,
                    PRIMARY KEY (item_key, phrase)
                )
            """)
            for k, v in DEFAULT_CONFIG.items():
                conn.execute("INSERT OR IGNORE INTO config(k, v) VALUES (?, ?)", (k, v))
            conn.commit()

    # ---------- 配置管理 ----------
    def get_config(self) -> Dict[str, str]:
        with self._conn() as conn:
            rows = conn.execute("SELECT k, v FROM config").fetchall()
        cfg = dict(DEFAULT_CONFIG)
        for r in rows:
            cfg[r["k"]] = r["v"]
        return cfg

    def set_config(self, key: str, value: str):
        with self._conn() as conn:
            conn.execute("INSERT OR REPLACE INTO config(k, v) VALUES (?, ?)", (key, str(value)))
            conn.commit()

    # ---------- AI 缓存 ----------
    def get_ai_cache(self, word: str, scene: str) -> Optional[str]:
        ck = f"{word.lower()}||{scene}"
        with self._conn() as conn:
            row = conn.execute("SELECT content FROM ai_cache WHERE cache_key=?", (ck,)).fetchone()
        return row["content"] if row else None

    def save_ai_cache(self, word: str, scene: str, content: str):
        ck = f"{word.lower()}||{scene}"
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO ai_cache(cache_key, content, created_at) VALUES (?, ?, ?)",
                (ck, content, time.time()),
            )
            conn.commit()

    # ---------- 划词高亮标记 + 本地秒查词 ----------
    def get_highlights(self, book: str, word: str) -> List[str]:
        ik = f"{book}::{word}"
        with self._conn() as conn:
            rows = conn.execute("SELECT phrase FROM highlights WHERE item_key=?", (ik,)).fetchall()
        return [r["phrase"] for r in rows]

    def toggle_highlight(self, book: str, word: str, phrase: str) -> bool:
        ik = f"{book}::{word}"
        phrase = phrase.strip()
        if not phrase:
            return False
        with self._conn() as conn:
            row = conn.execute(
                "SELECT 1 FROM highlights WHERE item_key=? AND phrase=?", (ik, phrase)
            ).fetchone()
            if row:
                conn.execute("DELETE FROM highlights WHERE item_key=? AND phrase=?", (ik, phrase))
                conn.commit()
                return False
            conn.execute(
                "INSERT OR REPLACE INTO highlights(item_key, phrase, created_at) VALUES (?, ?, ?)",
                (ik, phrase, time.time()),
            )
            conn.commit()
            return True

    def lookup_word_local(self, query: str) -> Optional[str]:
        """在本地 inami.db 全部英文词库中秒查选中单词/短语的音标与释义。"""
        q = query.strip().lower().strip(".,!?;:\"'()")
        if not q or not os.path.exists(self.source_db):
            return None
        conn = sqlite3.connect(f"file:{self.source_db}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            for tbl in ("IELTS_3", "CET4_3", "CET6_3", "TOEFL_2", "KaoYan_2", "GRE_2"):
                try:
                    row = conn.execute(
                        f'SELECT headWord, usphone, pos, tranCN FROM "{tbl}" WHERE lower(headWord)=? LIMIT 1',
                        (q,),
                    ).fetchone()
                    if row:
                        ph = f" /{row['usphone']}/" if row["usphone"] else ""
                        pos = f" ({row['pos']})" if row["pos"] else ""
                        return f"{row['headWord']}{ph}{pos}：{(row['tranCN'] or '').strip()}"
                except Exception:
                    continue
        finally:
            conn.close()
        return None

    # ---------- 标记 / 收藏生词本 ----------
    def is_bookmarked(self, book: str, word: str) -> bool:
        ik = f"{book}::{word}"
        with self._conn() as conn:
            row = conn.execute("SELECT 1 FROM bookmarks WHERE item_key=?", (ik,)).fetchone()
        return row is not None

    def toggle_bookmark(self, book: str, word: str) -> bool:
        ik = f"{book}::{word}"
        with self._conn() as conn:
            row = conn.execute("SELECT 1 FROM bookmarks WHERE item_key=?", (ik,)).fetchone()
            if row:
                conn.execute("DELETE FROM bookmarks WHERE item_key=?", (ik,))
                conn.commit()
                return False
            conn.execute(
                "INSERT OR REPLACE INTO bookmarks(item_key, book, word, created_at) VALUES (?, ?, ?, ?)",
                (ik, book, word, time.time()),
            )
            conn.commit()
            return True

    def list_bookmarks(self) -> List[Dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT book, word, created_at FROM bookmarks ORDER BY created_at DESC"
            ).fetchall()
        res = []
        for r in rows:
            detail = self._load_item_detail(r["book"], r["word"])
            if detail:
                detail["bookmarked_at"] = r["created_at"]
                res.append(detail)
        return res

    def export_bookmarks_md(self, out_path: str) -> int:
        items = self.list_bookmarks()
        cfg = self.get_config()
        scene = cfg.get("ai_scene", "雅思6.5 + 美股/职场日常")
        lines = [
            f"# ⭐ ToastFish Plus 标记生词本（共 {len(items)} 条）\n",
            f"导出时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}\n",
        ]
        for idx, it in enumerate(items, 1):
            ph = f" `{it['phonetic']}`" if it.get("phonetic") else ""
            lines.append(f"## {idx}. {it['word']}{ph}")
            lines.append(f"- **释义**：{it.get('tran_cn', '')}")
            if it.get("sentence"):
                lines.append(f"- **例句**：{it['sentence']}")
                if it.get("sentence_cn"):
                    lines.append(f"  - {it['sentence_cn']}")
            cached_ai = self.get_ai_cache(it["word"], scene)
            if cached_ai:
                ai_one_line = cached_ai.replace("\n", " | ")
                lines.append(f"- **AI 例句**：{ai_one_line}")
            lines.append("")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return len(items)

    # ---------- 获取下一个学习项（优先艾宾浩斯到期复习，其次新词） ----------
    def get_next_item(self, book: str) -> Dict:
        if book == "BOOKMARKS":
            return self._get_next_bookmark_item()

        now = time.time()
        with self._conn() as conn:
            due = conn.execute(
                """
                SELECT item_key, word, reps, last_result FROM progress
                WHERE book=? AND next_review > 0 AND next_review <= ?
                ORDER BY next_review ASC LIMIT 1
                """,
                (book, now),
            ).fetchone()

        if due:
            item = self._load_item_detail(book, due["word"])
            if item:
                item["is_review"] = True
                item["reps"] = due["reps"]
                return item

        # 没有到期复习项 -> 抽取一个未学过的新项
        with self._conn() as conn:
            learned = {
                r["word"]
                for r in conn.execute("SELECT word FROM progress WHERE book=?", (book,)).fetchall()
            }

        item = self._load_next_new_item(book, learned)
        if item:
            item["is_review"] = False
            item["reps"] = 0
            return item

        # 如果全部学完，则取最早下次复习的一条
        with self._conn() as conn:
            nxt = conn.execute(
                "SELECT word, reps FROM progress WHERE book=? ORDER BY next_review ASC LIMIT 1",
                (book,),
            ).fetchone()
        if nxt:
            item = self._load_item_detail(book, nxt["word"])
            if item:
                item["is_review"] = True
                item["reps"] = nxt["reps"]
                return item

        # 兜底
        return {
            "book": "PHRASES",
            "word": BUILTIN_PHRASES[0][0],
            "phonetic": "",
            "pos": BUILTIN_PHRASES[0][2],
            "tran_cn": BUILTIN_PHRASES[0][1],
            "tran_en": "",
            "sentence": BUILTIN_PHRASES[0][0],
            "sentence_cn": BUILTIN_PHRASES[0][1],
            "phrase": "",
            "phrase_cn": "",
            "tip": BUILTIN_PHRASES[0][3],
            "is_phrase": True,
            "is_review": False,
            "reps": 0,
        }

    def _get_next_bookmark_item(self) -> Dict:
        bms = self.list_bookmarks()
        if not bms:
            return {
                "book": "PHRASES",
                "word": "No bookmarks yet!",
                "phonetic": "",
                "pos": "提示",
                "tran_cn": "标记本还是空的哦～在其他词库点卡片上的「☆ 标记」就能收藏到这里！",
                "tran_en": "",
                "sentence": "",
                "sentence_cn": "",
                "phrase": "",
                "phrase_cn": "",
                "tip": "收藏难词/好句后，切回「⭐ 我的标记本」即可专项高频复习。",
                "is_phrase": True,
                "is_review": False,
                "reps": 0,
            }
        now = time.time()
        with self._conn() as conn:
            prog = {
                r["item_key"]: (r["next_review"], r["reps"])
                for r in conn.execute("SELECT item_key, next_review, reps FROM progress").fetchall()
            }
        # 优先选到期复习的，其次选还没复习过的，最后选最早下次复习的
        best = None
        best_score = None
        for it in bms:
            ik = f"{it['book']}::{it['word']}"
            if ik in prog:
                nr, reps = prog[ik]
                score = (0 if nr <= now else 2, nr)
                is_rev = True
            else:
                score = (1, -it.get("bookmarked_at", 0))
                reps = 0
                is_rev = False
            if best_score is None or score < best_score:
                best_score = score
                best = dict(it)
                best["is_review"] = is_rev
                best["reps"] = reps
        return best

    def _load_item_detail(self, book: str, word: str) -> Optional[Dict]:
        if book == "PHRASES":
            for text, cn, tag, tip in BUILTIN_PHRASES:
                if text == word:
                    return {
                        "book": "PHRASES",
                        "word": text,
                        "phonetic": "",
                        "pos": tag,
                        "tran_cn": cn,
                        "tran_en": "",
                        "sentence": text,
                        "sentence_cn": cn,
                        "phrase": "",
                        "phrase_cn": "",
                        "tip": tip,
                        "is_phrase": True,
                    }
            return None

        if not os.path.exists(self.source_db):
            return None

        conn = sqlite3.connect(f"file:{self.source_db}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                f'SELECT headWord, usphone, ukphone, tranCN, pos, tranOther, sentence, sentenceCN, phrase, phraseCN '
                f'FROM "{book}" WHERE headWord=? LIMIT 1',
                (word,),
            ).fetchone()
            return self._row_to_item(book, row) if row else None
        finally:
            conn.close()

    def _load_next_new_item(self, book: str, learned: set) -> Optional[Dict]:
        if book == "PHRASES":
            for text, cn, tag, tip in BUILTIN_PHRASES:
                if text not in learned:
                    return {
                        "book": "PHRASES",
                        "word": text,
                        "phonetic": "",
                        "pos": tag,
                        "tran_cn": cn,
                        "tran_en": "",
                        "sentence": text,
                        "sentence_cn": cn,
                        "phrase": "",
                        "phrase_cn": "",
                        "tip": tip,
                        "is_phrase": True,
                    }
            return None

        if not os.path.exists(self.source_db):
            return None

        conn = sqlite3.connect(f"file:{self.source_db}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                f'SELECT headWord, usphone, ukphone, tranCN, pos, tranOther, sentence, sentenceCN, phrase, phraseCN '
                f'FROM "{book}" ORDER BY wordRank ASC'
            ).fetchall()
            for r in rows:
                if r["headWord"] not in learned:
                    return self._row_to_item(book, r)
            return None
        finally:
            conn.close()

    def _row_to_item(self, book: str, r: sqlite3.Row) -> Dict:
        us = (r["usphone"] or "").strip()
        uk = (r["ukphone"] or "").strip()
        phonetic = f"/{us}/" if us else (f"/{uk}/" if uk else "")
        return {
            "book": book,
            "word": (r["headWord"] or "").strip(),
            "phonetic": phonetic,
            "pos": (r["pos"] or "").strip(),
            "tran_cn": (r["tranCN"] or "").strip(),
            "tran_en": (r["tranOther"] or "").strip(),
            "sentence": (r["sentence"] or "").strip(),
            "sentence_cn": (r["sentenceCN"] or "").strip(),
            "phrase": (r["phrase"] or "").strip(),
            "phrase_cn": (r["phraseCN"] or "").strip(),
            "tip": "",
            "is_phrase": False,
        }

    # ---------- 艾宾浩斯遗忘曲线更新 ----------
    def record_result(self, book: str, word: str, rating: str) -> str:
        """
        rating:
          - 'know'  : ✅ 认识（艾宾浩斯递增：1天 -> 3天 -> 7天 -> 15天 -> 30天+）
          - 'fuzzy' : 🤔 模糊（10 分钟后回弹复习）
          - 'forget': ❌ 不认识（3 分钟后高频回弹，重置记忆阶段）
        返回下一次复习的人类可读提示。
        """
        now = time.time()
        item_key = f"{book}::{word}"
        today = date.today().isoformat()

        with self._conn() as conn:
            row = conn.execute(
                "SELECT reps, ease, interval_sec FROM progress WHERE item_key=?",
                (item_key,),
            ).fetchone()
            reps = row["reps"] if row else 0
            ease = row["ease"] if row else 2.5
            prev_interval = row["interval_sec"] if row else 0

            if rating == "forget":
                reps = 0
                ease = max(1.3, ease - 0.2)
                interval_sec = 3 * 60  # 3 分钟后再弹
                hint = "3 分钟后再次回弹"
            elif rating == "fuzzy":
                reps = max(1, reps)
                ease = max(1.3, ease - 0.1)
                interval_sec = 10 * 60  # 10 分钟后再弹
                hint = "10 分钟后再次巩固"
            else:  # know
                reps += 1
                ease = min(3.0, ease + 0.1)
                if reps == 1:
                    interval_sec = 24 * 3600
                    hint = "1 天后复习"
                elif reps == 2:
                    interval_sec = 3 * 24 * 3600
                    hint = "3 天后复习"
                elif reps == 3:
                    interval_sec = 7 * 24 * 3600
                    hint = "7 天后复习"
                else:
                    days = max(14, round((prev_interval / 86400.0) * ease))
                    interval_sec = days * 86400
                    hint = f"{days} 天后复习"

            next_review = now + interval_sec
            conn.execute(
                """
                INSERT OR REPLACE INTO progress
                (item_key, book, word, reps, ease, interval_sec, next_review, last_result, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (item_key, book, word, reps, ease, interval_sec, next_review, rating, now),
            )
            conn.execute(
                """
                INSERT INTO daily_stats(day, reviewed, known) VALUES (?, 1, ?)
                ON CONFLICT(day) DO UPDATE SET
                    reviewed = reviewed + 1,
                    known = known + excluded.known
                """,
                (today, 1 if rating == "know" else 0),
            )
            conn.commit()
        return hint

    # ---------- 打卡与进度统计 ----------
    def get_stats(self, book: str) -> Dict[str, int]:
        today = date.today().isoformat()
        now = time.time()
        with self._conn() as conn:
            t_row = conn.execute(
                "SELECT reviewed, known FROM daily_stats WHERE day=?", (today,)
            ).fetchone()
            today_reviewed = t_row["reviewed"] if t_row else 0
            today_known = t_row["known"] if t_row else 0

            due_count = conn.execute(
                "SELECT count(*) FROM progress WHERE book=? AND next_review > 0 AND next_review <= ?",
                (book, now),
            ).fetchone()[0]

            mastered_count = conn.execute(
                "SELECT count(*) FROM progress WHERE book=? AND reps >= 2",
                (book,),
            ).fetchone()[0]

            days = [
                r["day"]
                for r in conn.execute("SELECT day FROM daily_stats WHERE reviewed > 0 ORDER BY day DESC").fetchall()
            ]

        streak = 0
        cur = date.today()
        day_set = set(days)
        if cur.isoformat() not in day_set:
            cur = cur - timedelta(days=1)
        while cur.isoformat() in day_set:
            streak += 1
            cur = cur - timedelta(days=1)

        return {
            "today_reviewed": today_reviewed,
            "today_known": today_known,
            "due_count": due_count,
            "mastered_count": mastered_count,
            "streak": streak,
        }
