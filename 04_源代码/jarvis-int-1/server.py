#!/usr/bin/env python3
"""Jarvis 聊天服务（集成轮 J1）：S2-6 底本 + 记忆模块（读 + 写）。

启动走 Core.boot()，配置用 config.live.yaml（live 三开关全开，模型
qwen2.5:0.5b 不变——已定聊天走 0.5b 快速档，7b 只用于拆任务 J2）。
config.yaml 保持 stub 出厂默认不动（冻结回归用）；本服务不改 core.py，
启动时把 Core.config_path 指到 config.live.yaml 再 boot()。

读路径：先经网关 memory-recall 取当前事实（只取 verified/provisional，
网关与 MemoryStore 的规则保证），再按与用户消息共享的 2 字子串过滤
（bigram，排除模板前缀“用户”，上限 5 条），注入 prompt。召回时
verified 优先于 provisional（网关返回按 created_at 排，不排序会
把 verified 挤出 5 条上限）。重叠度排序与 N-M 门控见 score_facts /
_has_uncovered_content（第五修复轮）。

聊天只走本地 Ollama（logical=local），不回落云端；Stub/降级一律 503，
不拿假回复冒充。服务层强制 model == "ollama-local"（S-1）：即使
Router 链被改，也绝不返回云端结果。

写路径：只从用户原话 extract_facts（不从模型回复里提，避免把模型
幻觉存成事实），经网关 memory-add（actor="chat"，证据强制
single_occurrence，状态上限 provisional）；写在回复生成之后，写失败
不影响已生成的回复（只在响应里如实报告 outcome）。疑问句不写
（S-3）：以 ? / ？结尾或含疑问词的消息跳过，不把“你住在哪里”
存成“用户住在哪里”。

线程安全（S-2）：EventLog/UsageLog 的追加是读-改-写序列，无锁，
多线程并发会互相覆盖检查点、导致链断；/chat 与 /health 的全部
数据访问共用一把全局锁串行化。

用量：Router 记 usage.jsonl（只记真实调用，不记 Stub/降级），
cost_usd 取 Router 返回的实际值；/health 的 ok 反映真实状态
（G-7：boot、core 检查、Ollama 探针、事件链、usage 审计任一
失败即 false）。

启动（N-2）：模块 import 时不 boot、不写真实事件链；main() 或
首次处理请求时才建栈。

用法：
  JARVIS_CHAT_PORT=8001 python3 server.py   # 默认 8000
  curl -s -X POST localhost:8001/chat -H 'Content-Type: application/json' \
    -d '{"message": "你好"}'
"""

from __future__ import annotations

import json
import math
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from core import Core  # noqa: E402
from gateway import Gateway  # noqa: E402
from memory import extract_facts  # noqa: E402
from router import Router  # noqa: E402
from usage import audit_usage_log  # noqa: E402

HOST = "127.0.0.1"
PORT = int(os.environ.get("JARVIS_CHAT_PORT", "8000"))
LIVE_CONFIG = HERE / "config.live.yaml"
MAX_RECALL = 5
# G-1：请求体上限 1MB，防超大 Content-Length 拖垮处理线程。
MAX_BODY_BYTES = 1_000_000
# C-3：413 时有界排空上限（测试体 1MB+1 全读掉；更大的声明长度
# 只读前 2MB 就关，避免被超大体拖住）。
_DRAIN_LIMIT = 2 * MAX_BODY_BYTES

# S-3：疑问词（与 ? / ？结尾并列，任一命中即按疑问句跳过写路径）。
# C-4（第二轮修复）：单字“几”“何”“哪”“谁”误伤太多——
# “我住在广州好几年了”（含“几）、“我喜欢任何水果”（含“何”）
# 都是真事实，却被单字词表拦掉；改成更具体的词（几个/几点/
# 如何/哪里/谁的……）。另补漏判：啥、怎样、咋、对不对、对吧、呢。
# 残留权衡（模板层面无法区分疑问语气与语气助词）：“不管怎样……”
# 含“怎样”、“我在广州呢”含“呢”、“任何时候”含“何时”会被当
# 疑问句跳过——宁可少存一条边缘事实，不存疑问句。
_QUESTION_WORDS = (
    "吗", "什么", "怎么", "多少", "是否", "是不是", "能不能", "可不可以",
    "哪里", "哪个", "哪些", "哪种", "哪天", "哪儿",
    "谁的", "是谁",
    "如何", "何时",
    "几个", "几点", "几号", "几岁", "几月",
    "啥", "怎样", "咋", "对不对", "对吧", "呢",
)

# S-2：/chat 与 /health 的数据访问共用一把锁。EventLog/UsageLog
# 的追加是读-改-写序列（读检查点→算哈希→追加→重写检查点），
# 无锁时并发请求会互相覆盖检查点、导致链断；MemoryStore 每次
# 调用新建 sqlite 连接，并发写仍可能争用。锁把整条 /chat 处理
# （召回→模型调用→写记忆→响应组装）串行化。
_CHAT_LOCK = threading.Lock()
# N-2：懒初始化建栈用的锁（双重检查）。
_STACK_LOCK = threading.Lock()

# N-2：import 时不建栈。首次处理请求或 main() 启动时才建。
CORE = CFG = MEMORY = ROUTER = GATEWAY = BOOT = None

# 召回过滤：跳过空白与标点构成的 bigram。
_SKIP_CHARS = set(" \t\r\n，。！？、；：,.!?;:'\"()[]{}<>【】「」『』《》·~`@#$%^&*+=|\\/")

# N-M（第五修复轮）：召回按重叠度排序 + 低重叠提问走“不知道”。
# 动机：bigram“任意共享即召回”会把全部“喜欢…”事实召进 prompt，
# 没教过的“我喜欢吃什么”只共享通用动词“喜欢”，0.5b 照样硬挑一条
# （绿茶）作答；prompt 侧 Q-C 修 2/3 但把“住在哪里”也答错 1/3，
# 故改在召回侧拦。
# 阈值 1.0（自然对数）：单个共享词须出现在至多约 37% 的事实里才算
# 证据（log(N/df) >= 1 当且仅当 df <= N/e）；校准见
# tests/test_int_1.py 的 N-M 用例（探针库、单事实库、双事实库、
# 全库同词库四组）。
OVERLAP_THRESHOLD = 1.0
# N-M 门控：提问里除疑问词/代词/标点外的内容字（_QUESTION_WORDS 的
# 全部单字 + 我/你 + _SKIP_CHARS）。覆盖检查见 _has_uncovered_content。
_GATE_IGNORE_CHARS = (
    set("".join(_QUESTION_WORDS)) | {"我", "你"} | _SKIP_CHARS
)


def build_stack():
    """Core.boot()（live 配置）+ Router + Gateway + MemoryStore。"""
    core = Core(HERE)
    core.config_path = LIVE_CONFIG
    boot = core.boot()
    cfg = core.config
    memory = core.memory
    router = Router(cfg, core.event_log, usage_log=core.usage_log)
    gateway = Gateway(cfg, core, memory, core.event_log)
    return core, cfg, memory, router, gateway, boot


def _ensure_stack():
    """N-2：首次调用时建栈（双重检查锁）；import 时不建栈、不写事件链。"""
    global CORE, CFG, MEMORY, ROUTER, GATEWAY, BOOT
    if BOOT is not None:
        return
    with _STACK_LOCK:
        if BOOT is not None:
            return
        CORE, CFG, MEMORY, ROUTER, GATEWAY, BOOT = build_stack()


def _is_question(message: str) -> bool:
    """S-3：疑问句判定。问号结尾，或含疑问词。"""
    text = message.strip()
    if text.endswith("?") or text.endswith("？"):
        return True
    return any(w in text for w in _QUESTION_WORDS)


def _message_bigrams(message: str) -> set[str]:
    """用户消息的 2 字子串集合（去重，排除模板前缀“用户”与含标点者）。"""
    out = set()
    for i in range(len(message) - 1):
        bg = message[i:i + 2]
        if bg == "用户":  # 提取模板前缀，所有事实都有，无区分度
            continue
        if any(c in _SKIP_CHARS for c in bg):
            continue
        out.add(bg)
    return out


def score_facts(message: str, facts: list[dict]
                ) -> list[tuple[dict, float]]:
    """纯函数：给事实按与消息的重叠度打分并排序（高分在前）。

    先按 S-3 的 verified 优先排、按文本去重（C-5），再对每条事实
    算 idf 加权重叠分：score = sum(log(N/df(bg)))，对共享的每个
    bigram 求和；N 为去重后事实数，df(bg) 为含该 bigram 的事实数。
    通用动词（df 大）权重小、专指词（df 小）权重大；N=1 或全库同词
    时 idf 为 0，排序退化为 verified 优先 + 原顺序。
    只返回共享 >=1 个 bigram 的事实（不过滤其它；调用方截断）。
    同分时 verified 优先、同状态保持原顺序（stable）。
    """
    ranked = sorted(
        facts, key=lambda f: 0 if f.get("status") == "verified" else 1)
    # C-5：同一事实文本只留一条。重复陈述会产生多行相同文本的
    # 事实行，召回时占掉 5 条上限；去重保持 verified 优先的顺序
    # （同一文本有 verified 与 provisional 时留 verified）。
    seen: set[str] = set()
    deduped: list[dict] = []
    for f in ranked:
        text = f.get("text", "")
        if text in seen:
            continue
        seen.add(text)
        deduped.append(f)
    n = len(deduped)
    msg_bigrams = _message_bigrams(message)
    if n == 0 or not msg_bigrams:
        return []
    bigram_sets = [_message_bigrams(f.get("text", "")) for f in deduped]
    doc_freq: dict[str, int] = {}
    for bset in bigram_sets:
        for bg in bset:
            doc_freq[bg] = doc_freq.get(bg, 0) + 1
    scored: list[tuple[dict, float, int]] = []
    for idx, (f, bset) in enumerate(zip(deduped, bigram_sets)):
        shared = msg_bigrams & bset
        if not shared:
            continue
        score = sum(math.log(n / doc_freq[bg]) for bg in shared)
        scored.append((f, score, idx))
    scored.sort(key=lambda item: (
        -item[1],
        0 if item[0].get("status") == "verified" else 1,
        item[2]))
    return [(f, s) for f, s, _ in scored]


def filter_facts_by_bigrams(message: str, facts: list[dict],
                            limit: int = MAX_RECALL) -> list[dict]:
    """纯函数：按与消息共享的 2 字子串过滤事实（上限 limit 条）。

    S-3 附带：先按状态排 verified 在前（stable 排序，同状态保持
    网关返回顺序），再过滤截断——否则网关按 created_at 返回时，
    早建的 provisional 会把 verified 挤出 5 条上限。
    N-M（第五修复轮）：改按重叠度排序（score_facts）：共享词越专指
    分越高，同分时 verified 优先；只留共享 >=1 个 bigram 的事实。
    """
    return [f for f, _ in score_facts(message, facts)][:limit]


def _has_uncovered_content(message: str, facts: list[dict]) -> bool:
    """纯函数：N-M 门控的第二信号。提问里除疑问词/代词/标点外的
    内容字，是否有一个在全部事实文本里都不出现。

    只有重叠分和覆盖检查同时不通过才拦（见 do_POST）：单用重叠分
    会在 N=2 小库（log2 约 0.69 < 1.0）或全库同词（idf=0）时拦掉
    好问题（“我住在哪里”只有一个 verified 广州时分为 0）；单用
    覆盖检查会拦掉“住在哪个城市”（城市二字不在事实里）这类好问题。
    两信号同时不通过才说明：既无专指事实、提问又问到了库里完全
    没提到的内容——此时硬答必是瞎猜。
    """
    if not facts:
        return False
    known = "".join(f.get("text", "") for f in facts)
    for ch in message:
        if ch in _GATE_IGNORE_CHARS:
            continue
        if ch not in known:
            return True
    return False


def recall_scored(message: str
                  ) -> tuple[list[dict], float, list[dict]]:
    """经网关召回全部事实，返回（按重叠度排好的召回事实，最高分，
    全部事实）。最高分供 N-M 门控用；全部事实供覆盖检查用。"""
    out = GATEWAY.execute("memory-recall", {}, actor="chat")
    if not out.get("executed"):
        return [], 0.0, []
    facts = (out.get("result") or {}).get("facts") or []
    scored = score_facts(message, facts)
    best = scored[0][1] if scored else 0.0
    return [f for f, _ in scored][:MAX_RECALL], best, facts


def recall_facts(message: str) -> list[dict]:
    """经网关召回当前事实，再按共享 bigram 过滤（上限 5 条）。"""
    facts, _, _ = recall_scored(message)
    return facts


def build_prompt(message: str, facts: list[dict]) -> str:
    """提问走 V10（已知事实 + 问 + 只根据已知事实回答：）；陈述句走
    S-C（已知事实 + 用户说 + 请简短回应：）。

    0.5b 是补全式小模型：指令式提示（“仅作参考、不要编造”+“用户：”）
    会被它当成对话续写而原样复述问题；“问：…答：”收尾才能稳定
    引导它用已知事实作答（2026-12-01 实测三格式对比）。
    第三修复轮（2026-12-01）：光“答：”收尾不够——“我住在哪里”
    会被先验带偏答“北京”（BUG-1，三轮对 1 错 2）。实测 10 种
    prompt 变体（每种 4 问 x 3 次）：胜出的是“只根据已知事实
    回答：”作结尾——12/12 全对、回复最短（2–14 tokens，直接
    答“广州”）；“根据已知事实回答：”（V6）也 12/12，但真服务
    确认 21 轮里仍出 1 次北京（“住在哪里”5/6）；“事实放问题
    后”（V2）也 12/12 但回复长达 183 tokens；重复事实（V1）
    仍 10/12、仍出北京。结尾的“只根据已知事实”让模型只输出
    事实内容，不按先验自由发挥。残留：4 条同动词事实同被召回
    时（如 4 条“喜欢”），模型可能只取第一条作答（“喜欢吃
    什么”1/3 取了绿茶）——属 bigram 过召回（9.4 观察 4），
    留待召回侧改进，不属 prompt 问题。
    第四修复轮（2026-12-01）：提问与陈述句必须分流。陈述句走
    V10 的“问 + 只根据已知事实回答”会被当问题验事实——陈述的
    内容不在事实列表里时，模型以“不在已知事实里”作否定回答
    （BUG-4：“我喜欢看《仙界闭关小能手》”→“我不喜欢看……”；
    扫荡对照组 S-CTRL 18 轮翻 3 次）。实测 8 种陈述句变体
    （每种 6 句 x 3 次 = 144 轮）：胜出的是 S-C“已知事实 +
    用户说 + 请简短回应：”——18/18 全过、0 翻转、回复 7–39 字、
    逐字复述用户原话；无事实时退化为“用户说 + 请简短回应：”，
    同样短答（“今天天气真好！”7 字，BUG-3 长文顺带改善）。
    其余变体皆有毛病：不带事实的“简短回应：”会把剧名/手机当
    话题写描述（S-A T5 长达 169 字）；光“回应：”会长篇元评论
    （S-D T5 102–111 字）；“附和”（S-G）偶发第一人称夹带与
    漏复述；不带事实的“用户说 + 简短回应”（S-E）会把陈述句
    反问回去（“您喜欢喝绿茶吗？”）与身份错乱（“我在广州”）。
    提问分支保持 V10 不动（BUG-1/BUG-2 已钉住）。
    """
    if _is_question(message):
        if not facts:
            return message
        known = "；".join(f["text"] for f in facts)
        return f"已知事实：{known}。\n问：{message}\n只根据已知事实回答："
    if not facts:
        return f"用户说：{message}\n请简短回应："
    known = "；".join(f["text"] for f in facts)
    return f"已知事实：{known}。\n用户说：{message}\n请简短回应："


def _find_existing_fact(text: str) -> dict | None:
    """C-5 写侧去重：按精确文本在当前事实里找已存在的一条。

    经网关 memory-recall（无 query）取全部当前事实（verified +
    provisional，按 created_at 排）；只比文本，不比类型——同一模板
    提同一文本时类型必然相同。召回失败（executed False）时返回
    None，调用方按老路走 memory-add，不因一次读失败丢写入。
    """
    out = GATEWAY.execute("memory-recall", {}, actor="chat")
    if not out.get("executed"):
        return None
    for fact in (out.get("result") or {}).get("facts") or []:
        if fact.get("text") == text:
            return fact
    return None


def store_from_message(message: str) -> dict | None:
    """只从用户原话提事实，经网关写入（actor=chat，状态上限 provisional）。

    S-3：疑问句直接跳过（不写），不把“你住在哪里”存成事实。
    G-3：evidence_grade 在服务层写死 single_occurrence，不采信
    提取器自报的等级（网关对非 user actor 也会再强制一次）。
    C-5 写侧：同文本事实已在库里（verified 或 provisional）就不再
    重复写，返回 decision="duplicate"（executed=False）；第三修复轮
    只改了召回过滤，写侧没拦，同一句话说两遍库里会留两行（虚拟机
    测试 20:41 轮：绿茶 2 行）。
    无可提事实返回 None；提到的事实进隔离区时如实返回 quarantined，
    由调用方原样报告，不静默丢弃。
    """
    if _is_question(message):
        return None
    found = extract_facts(message, source="chat")
    if not found:
        return None
    f = found[0]
    # C-5 写侧去重：同文本已在库里就不重复写（verified 优先：已有
    # verified 时返回 verified，已有 provisional 时返回 provisional）。
    existing = _find_existing_fact(f["text"])
    if existing is not None:
        return {"decision": "duplicate",
                "status": existing.get("status"),
                "id": existing.get("id"),
                "reason": "already_exists",
                "executed": False}
    out = GATEWAY.execute("memory-add", {
        "text": f["text"], "type": f["fact_type"],
        "confidence": f["confidence"],
        "evidence_grade": "single_occurrence",
        "source": "chat",
    }, actor="chat")
    result = out.get("result") or {}
    return {"decision": result.get("decision"),
            "status": result.get("status"),
            "id": result.get("id"),
            "reason": result.get("reason"),
            "executed": bool(out.get("executed"))}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # 不打访问日志到 stdout
        pass

    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_413_and_drain(self, length: int) -> None:
        """C-3：先发 413（带 Connection: close），再有界读掉请求体。

        不读体就关连接时，socket 里剩未读数据、内核发 RST，客户端
        拿到的是 BrokenPipeError/ConnectionResetError 而不是 413
        （Claude 沙箱复现）。先回 413 再排空，收完后干净关连接。
        length < 0 是非法头、无体可读，只发 413。排空时给 socket
        设 5 秒超时，慢客户端拖不住处理线程。
        """
        self.close_connection = True
        body = json.dumps({"error": "body_too_large"},
                          ensure_ascii=False).encode("utf-8")
        self.send_response(413)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()
        if length <= 0:
            return
        to_read = min(length, _DRAIN_LIMIT)
        try:
            self.connection.settimeout(5)
            while to_read > 0:
                chunk = self.rfile.read(min(65536, to_read))
                if not chunk:
                    break
                to_read -= len(chunk)
        except (OSError, ValueError):
            pass
        finally:
            try:
                self.connection.settimeout(None)
            except OSError:
                pass

    def do_GET(self):
        if self.path == "/health":
            _ensure_stack()
            # S-2：/health 的读与 /chat 的写共用同一把锁，读到的一定
            # 是写完的完整状态，不会在追加中途读到半截日志。
            with _CHAT_LOCK:
                probe = ROUTER.probe_all()
                ollama = probe.get("ollama-local", {})
                # G-7：probe_all 不触发 Gemini 外呼（GeminiAdapter.probe
                # 只读环境变量、不发请求，adapters.py 已核实）；Ollama
                # 探针只调本地 /api/tags。
                ollama_ok = bool(ollama.get("ok")) and bool(
                    ollama.get("model_present", True))
                event = CORE.event_log.verify()
                usage = audit_usage_log(CORE.usage_log.path)
                core_health = CORE.health()
                # C-1：全新启动、还没有真实调用时 usage.jsonl 不存在，
                # 审计报 log_missing；这不是失败，只说明“尚无调用”。
                # 只有 log_missing 这一条 issue 时不计入 ok 的失败项；
                # 其他审计问题仍按失败处理。usage_audit 原样报告，
                # 不改口径。
                usage_ok = bool(usage.get("ok")) or usage.get(
                    "issues") == ["log_missing"]
                # G-7：ok 反映真实状态——boot、core 检查、Ollama 探针、
                # 事件链、usage 审计任一失败即 false。
                ok = (
                    BOOT.get("status") == "ok"
                    and all(core_health.get("checks", {}).values())
                    and ollama_ok
                    and bool(event.get("ok"))
                    and usage_ok
                )
                self._send(200, {
                    "ok": ok,
                    "router_mode": ROUTER.router_mode,
                    "boot": {"status": BOOT.get("status"),
                             "steps": BOOT.get("steps"),
                             "tasks": BOOT.get("tasks")},
                    "core": core_health,
                    "ollama_local": ollama,
                    "memory": {"by_status": MEMORY.count_by_status(),
                               "quarantine": len(MEMORY.list_quarantine())},
                    "event_log": event,
                    "usage_audit": {"ok": usage["ok"],
                                    "issues": usage["issues"],
                                    "total": usage["total"]},
                    "gemini_key_set": bool(os.environ.get("GEMINI_API_KEY")),
                })
            return
        self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/chat":
            self._send(404, {"error": "not_found"})
            return
        # G-1：Content-Length 上下限。非法值报 400；超过上限报 413，
        # 不读 body、不让超大请求拖垮处理线程。
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._send(400, {"error": "bad_content_length"})
            return
        if length < 0 or length > MAX_BODY_BYTES:
            self._send_413_and_drain(length)
            return
        try:
            raw = self.rfile.read(length).decode("utf-8") if length else ""
            data = json.loads(raw) if raw else {}
        except (ValueError, UnicodeDecodeError):
            self._send(400, {"error": "bad_json"})
            return
        # G-1：非对象 JSON（[]、null、"x"、123）没有 .get，旧代码在
        # 这里抛 AttributeError、处理线程直接崩溃。先校验再取字段。
        if not isinstance(data, dict):
            self._send(400, {"error": "bad_json"})
            return
        message = str(data.get("message") or "").strip()
        if not message:
            self._send(400, {"error": "empty_message"})
            return
        _ensure_stack()
        # S-2：整条 /chat 处理（召回→模型调用→写记忆→响应组装）
        # 持同一把全局锁串行化，日志与库的读-改-写不被并发打断。
        with _CHAT_LOCK:
            # 读路径：召回 → 注入 prompt。
            facts, best_score, all_facts = recall_scored(message)
            # N-M 门控（第五修复轮）：提问且召回了事实、但最高分低于
            # 阈值、且提问问到了库里完全没提到的内容时，不硬答：
            # 直接回“不知道”，不调模型、不注入、不写记忆。
            # 两信号须同时不通过（见 _has_uncovered_content）；
            # 召回为空时走老路原样透传（通用提问靠模型自己答）。
            if (_is_question(message) and facts
                    and best_score < OVERLAP_THRESHOLD
                    and _has_uncovered_content(message, all_facts)):
                self._send(200, {
                    "reply": "不知道",
                    "model": "none",
                    "tokens_in": 0,
                    "tokens_out": 0,
                    "latency_ms": 0,
                    "cost_usd": 0.0,
                    "memory_recalled": [],
                    "memory_write": None,
                    "memory_gate": "no_relevant_fact",
                })
                return
            prompt = build_prompt(message, facts)
            try:
                result = ROUTER.complete("local", prompt)
            except Exception as exc:  # Router 本身不抛，但兜底
                self._send(500, {"error": "router_error", "detail": str(exc)})
                return
            model = str(result.get("model") or "")
            # S-1：诚实关。只认本地模型：Stub 假回复、降级模板、任何
            # 云端结果一律不返回，报 503；不写记忆。local 的切换链
            # 本是 [ollama-local, stub-local]（router.py chain_for
            # 已核实，Gemini 不在链里），这里是服务层的第二道锁。
            if result.get("degraded") or model != "ollama-local":
                self._send(503, {
                    "error": "model_unavailable",
                    "model": model,
                    "degraded": bool(result.get("degraded")),
                    "detail": "Ollama 本地模型不可用，未返回假回复",
                })
                return
            # 写路径：回复已生成后再写；写失败只报告，不影响回复。
            try:
                write_outcome = store_from_message(message)
            except Exception as exc:  # 写路径异常不污染回复
                print(f"[chat-write-error] {exc}", file=sys.stderr, flush=True)
                write_outcome = {"decision": "error", "reason": str(exc),
                                 "executed": False}
            try:
                cost = float(result.get("cost_usd") or 0.0)
            except (TypeError, ValueError):
                cost = 0.0
            self._send(200, {
                "reply": str(result.get("content") or ""),
                "model": model,
                "tokens_in": int(result.get("tokens_in") or 0),
                "tokens_out": int(result.get("tokens_out") or 0),
                "latency_ms": int(result.get("latency_ms") or 0),
                "cost_usd": cost,
                "memory_recalled": [f["text"] for f in facts],
                "memory_write": write_outcome,
            })


def main() -> int:
    _ensure_stack()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"jarvis-int-1 chat listening on http://{HOST}:{PORT}"
          f" (boot={BOOT.get('status')}, router_mode={ROUTER.router_mode})",
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
