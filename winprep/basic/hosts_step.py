"""AI 服务域名的 hosts 绑定（内网域名，公网 DNS 没有记录）。"""

from __future__ import annotations

import locale
from pathlib import Path

from .constants import HOSTS_ENTRIES, HOSTS_PATH

_MARKER = "# WinPrep · AI 服务域名（内网地址，公网 DNS 无记录）"


def _active_part(line: str) -> tuple[list[str], str]:
    """返回一行里生效的部分（按空白切分）和被注释掉的后缀（# 或 ; 之后，原样保留）。"""
    code = line.split("#", 1)[0].split(";", 1)[0]
    return code.split(), line[len(code):]


def parse_hosts(text: str) -> dict[str, str]:
    """解析 hosts 文本，返回 域名（小写）→ IP；同名以最后一行为准。"""
    mapping: dict[str, str] = {}
    for line in text.splitlines():
        parts, _ = _active_part(line)
        if len(parts) >= 2:
            for host in parts[1:]:
                mapping[host.lower()] = parts[0]
    return mapping


class HostsStep:
    """预检只读 hosts 文件；执行时先备份，再写入缺失或不一致的绑定（需要管理员权限）。"""

    def __init__(self, entries=HOSTS_ENTRIES, hosts_path: Path | None = None):
        self.entries = [(ip, host) for ip, host in entries]
        self.path = Path(hosts_path) if hosts_path is not None else HOSTS_PATH
        self.backup_path = self.path.with_name(self.path.name + ".winprep.bak")

    # ------------------------------------------------------------------ 读取
    @staticmethod
    def _decode(data: bytes) -> tuple[str, str]:
        """返回 (文本, 编码)；带 BOM 的 UTF-8 原样保留，其余按 UTF-8 或系统编码读取。"""
        if data.startswith(b"\xef\xbb\xbf"):
            return data.decode("utf-8-sig"), "utf-8-sig"
        try:
            return data.decode("utf-8"), "utf-8"
        except UnicodeDecodeError:
            enc = locale.getpreferredencoding(False) or "mbcs"
            return data.decode(enc, errors="replace"), enc

    def _problems(self, mapping: dict[str, str]) -> tuple[list[str], list[str]]:
        """返回 (缺少的绑定, 不一致的绑定)。"""
        missing, mismatched = [], []
        for ip, host in self.entries:
            current = mapping.get(host.lower())
            if current is None:
                missing.append(f"{host} → {ip}")
            elif current != ip:
                mismatched.append(f"{host} 当前为 {current}，应为 {ip}")
        return missing, mismatched

    # ------------------------------------------------------------------ 预检
    def probe(self) -> tuple[bool, str]:
        try:
            text, _ = self._decode(self.path.read_bytes())
        except OSError as exc:
            return False, f"无法读取 hosts 文件：{exc}"
        missing, mismatched = self._problems(parse_hosts(text))
        parts = []
        if missing:
            parts.append("缺少绑定：" + "、".join(missing))
        if mismatched:
            parts.append("绑定不一致：" + "、".join(mismatched))
        if parts:
            return False, "hosts " + "；".join(parts)
        return True, "hosts 已绑定：" + "、".join(f"{host}={ip}" for ip, host in self.entries)

    # ------------------------------------------------------------------ 执行
    def apply(self) -> tuple[bool, str]:
        try:
            data = self.path.read_bytes()
            text, enc = self._decode(data)
        except OSError as exc:
            return False, f"无法读取 hosts 文件：{exc}"
        mapping = parse_hosts(text)
        missing, mismatched = self._problems(mapping)
        if not missing and not mismatched:
            return True, self.probe()[1]

        wanted = {host.lower(): ip for ip, host in self.entries}
        wrong = {host.lower() for ip, host in self.entries if mapping.get(host.lower()) not in (None, ip)}
        lines = text.splitlines()
        for idx, raw in enumerate(lines):
            # 绑错地址的旧行：只摘掉绑错的域名（同一行的其它域名保留）；整行都绑错则注释掉
            parts, comment = _active_part(raw)
            if len(parts) < 2 or not any(h.lower() in wrong for h in parts[1:]):
                continue
            kept = [h for h in parts[1:] if h.lower() not in wrong]
            if kept:
                rewritten = " ".join([parts[0]] + kept)
                lines[idx] = f"{rewritten} {comment.strip()}" if comment.strip() else rewritten
            else:
                lines[idx] = "# WinPrep 改绑：" + raw

        newline = "\r\n" if "\r\n" in text else "\n"
        body = newline.join(lines)
        if body and not body.endswith(("\n", "\r")):
            body += newline
        if _MARKER not in text:
            body += _MARKER + newline
        for ip, host in self.entries:
            if mapping.get(host.lower()) != ip:
                body += f"{ip} {host}" + newline

        try:
            self.backup_path.write_bytes(data)
        except OSError as exc:
            return False, f"无法备份 hosts 文件（未做任何修改）：{exc}"
        try:
            self.path.write_bytes(body.encode(enc, errors="replace"))
        except PermissionError:
            return False, "写入 hosts 失败：需要管理员权限，请以管理员身份运行 WinPrep 后重试（hosts 文件未被修改）"
        except OSError as exc:
            return False, f"写入 hosts 失败：{exc}（备份在 {self.backup_path.name}）"

        ok, detail = self.probe()
        return ok, f"已写入 hosts（备份：{self.backup_path.name}）；{detail}"
