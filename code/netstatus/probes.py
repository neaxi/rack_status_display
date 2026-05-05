"""
Reachability probes.

Currently exposes a single function: ping_host(). It shells out to the
system `ping` binary so we don't need CAP_NET_RAW or root.

References:
    ping(8): https://man7.org/linux/man-pages/man8/ping.8.html
"""
from __future__ import annotations

import logging
import subprocess

log = logging.getLogger(__name__)


def ping_host(target: str, timeout_s: float = 1.0) -> bool:
    """
    Send a single ICMP echo to `target` and return True iff a reply
    arrives within `timeout_s`.

    `target` may be an IPv4 address or a hostname; resolution is done
    by the OS via the ping binary.

    Any non-zero exit code, timeout, or unexpected exception is
    treated as "unreachable" (False) and logged. We never raise.
    """
    cmd: list[str] = [
        "ping",
        "-c", "1",                  # one echo request
        "-W", str(int(max(1, round(timeout_s)))),  # wait, integer seconds
        "-n",                       # numeric, skip reverse DNS noise
        target,
    ]

    # Hard cap on the subprocess itself in case ping ignores -W for
    # some reason (e.g. unresolvable hostname stalling resolver).
    hard_timeout: float = max(2.0, timeout_s + 2.0)

    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=hard_timeout,
            check=False,
        )
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        log.warning("ping %s timed out after %.1fs", target, hard_timeout)
        return False
    except FileNotFoundError:
        log.error("ping binary not found on PATH")
        return False
    except Exception as exc:  # noqa: BLE001 - last-resort guard
        log.exception("ping %s failed: %s", target, exc)
        return False
