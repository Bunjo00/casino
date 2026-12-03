"""🛠️ Bot logs in Discord: warnings and errors the bot prints also go to a logs channel (batched, every 20 seconds).

Pick the channel: /king here area:🛠️ Bot logs. LOG_EVERYTHING = True in settings.py sends every console line, not just the important ones.
"""
import asyncio
import builtins
import re
import time

_queue = []
_real_print = builtins.print
IMPORTANT = re.compile(r"(⚠️|❌|error|Error|ERROR|failed|couldn't|can't|Traceback|limit|refused|denied|🟢|🔴|online)", re.I)
SECRET = re.compile(r"([A-Za-z0-9_\-]{24,}\.[A-Za-z0-9_\-]{6,}\.[A-Za-z0-9_\-]{20,}|gsk_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,})")


def install(everything=False):
    """Copies printed lines into the queue (the console still gets them too)."""
    def print_and_log(*args, **kwargs):
        _real_print(*args, **kwargs)
        try:
            line = " ".join(str(a) for a in args).strip()
            if line and (everything or IMPORTANT.search(line)):
                _queue.append(f"{time.strftime('%H:%M:%S')} {SECRET.sub('[hidden]', line)}"[:400])
                del _queue[:-200]
        except Exception:
            pass
    builtins.print = print_and_log


async def flush_loop(get_channel):
    """get_channel() -> the logs channel (or None). Sends what's queued, in a few code blocks."""
    while True:
        await asyncio.sleep(20)
        if not _queue:
            continue
        channel = get_channel()
        if channel is None:
            _queue.clear()
            continue
        lines, _queue[:] = list(_queue), []
        chunk = ""
        for line in lines:
            if len(chunk) + len(line) > 1850:
                await _send(channel, chunk)
                chunk = ""
            chunk += line.replace("```", "'''") + "\n"
        if chunk:
            await _send(channel, chunk)


async def _send(channel, text):
    try:
        await channel.send(f"```\n{text}```")
    except Exception:
        pass
