# -*- coding: utf-8 -*-
"""
零依赖英语发音模块：
1. 优先调用有道词典在线真人 MP3 发音（支持美音 type=2 / 英音 type=1），缓存到 audio_cache/ 并通过 Windows 原生 winmm 播放。
2. 慢速模式或离线时，自动回退到 Windows 内置 System.Speech.Synthesis 语音引擎（可调语速）。
"""

import ctypes
import hashlib
import os
import subprocess
import threading
import urllib.parse
import urllib.request

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(APP_DIR, "audio_cache")
os.makedirs(CACHE_DIR, exist_ok=True)

_play_lock = threading.Lock()


def _mci_send(cmd: str):
    try:
        ctypes.windll.winmm.mciSendStringW(cmd, None, 0, None)
    except Exception:
        pass


def _play_mp3_file(path: str):
    alias = "tf_audio"
    with _play_lock:
        _mci_send(f"close {alias}")
        _mci_send(f'open "{path}" type mpegvideo alias {alias}')
        _mci_send(f"play {alias}")


def _speak_sapi(text: str, rate: int = 0):
    """使用 Windows 原生离线语音引擎朗读（rate: -10 到 10，慢速用 -3）。"""
    safe = text.replace("'", "''").replace("\n", " ").strip()
    if not safe:
        return
    ps_cmd = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.Rate = {rate}; "
        "foreach($v in $s.GetInstalledVoices()){ if($v.VoiceInfo.Culture.Name -like 'en-*'){ $s.SelectVoice($v.VoiceInfo.Name); break } }; "
        f"$s.Speak('{safe}')"
    )
    try:
        creationflags = 0x08000000  # CREATE_NO_WINDOW
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
            timeout=15,
        )
    except Exception:
        pass


def speak_async(text: str, accent: str = "2", slow: bool = False):
    """
    异步朗读英文单词或短句，绝不阻塞 UI。
    accent: '2'=美音, '1'=英音
    slow: True 则使用慢速跟读（SAPI Rate=-3）
    """
    text = (text or "").strip()
    if not text:
        return

    def _worker():
        if slow:
            _speak_sapi(text, rate=-3)
            return

        # 在线真人发音缓存（有道）
        key = hashlib.md5(f"{accent}:{text.lower()}".encode("utf-8")).hexdigest()
        mp3_path = os.path.join(CACHE_DIR, f"{key}.mp3")
        if not os.path.exists(mp3_path) or os.path.getsize(mp3_path) < 512:
            url = f"https://dict.youdao.com/dictvoice?audio={urllib.parse.quote(text)}&type={accent}"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=5) as resp:
                    data = resp.read()
                if len(data) > 512:
                    with open(mp3_path, "wb") as f:
                        f.write(data)
            except Exception:
                pass

        if os.path.exists(mp3_path) and os.path.getsize(mp3_path) > 512:
            _play_mp3_file(mp3_path)
        else:
            _speak_sapi(text, rate=0)

    threading.Thread(target=_worker, daemon=True).start()
