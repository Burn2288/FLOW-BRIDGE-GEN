"""Lint redacted LX results; never assign acceptance or authenticate evidence.

No network, database, environment credentials, artifact fetching or registry writes.
An accepted document is structurally reviewable, not an independently verified PASS.
"""
import argparse
import json
import re
from pathlib import Path


LX_CHECKS = {
    "LX01": {"signed_user", "own_data", "user_scope"},
    "LX02": {"signed_admin", "admin_origin", "current_authority"},
    "LX03": {"close_reopen", "no_command", "no_extra_action"},
    "LX04": {"expired_denied", "logout_denied", "fresh_launch"},
    "LX05": {"tamper_denied", "wrong_bot_denied", "expired_denied"},
    "LX06": {"replay_denied", "atomic_exchange"},
    "LX07": {"copy_before_consumption_denied", "copy_after_consumption_denied"},
    "LX08": {"unauthorized_denied", "user_to_admin_denied"},
    "LX09": {"revoked_session_denied", "stale_controls_denied", "both_clients"},
    "LX10": {"excluded_denied", "stale_callback_denied", "outage_denied", "data_preserved"},
    "LX11": {"native_comparison", "browser_without_proof_denied"},
    "LX12": {"persistent_keyboard", "one_two_labels", "current_authority", "safe_url"},
}
ACTORS = {
    "LX01": {"C", "D"}, "LX02": {"A", "B"}, "LX03": {"C"},
    "LX04": {"C"}, "LX05": {"C"}, "LX06": {"C"}, "LX07": {"C", "D"},
    "LX08": {"C", "E"}, "LX09": {"A", "B"}, "LX10": {"C", "D"},
    "LX11": {"C"}, "LX12": {"A", "B", "C"},
}
REPLY_CASES = {"LX01", "LX02", "LX03", "LX04", "LX12"}
KINDS = {"NATIVE", "SYNTHETIC", "ISOLATED", "CI", "HTTP"}
STATUSES = {"NOT_RUN", "BLOCKED", "OBSERVED", "FAIL", "PASS"}
FIELDS = {
    "case", "status", "classification", "runtime_head", "runtime_tree",
    "launch_mode", "actors", "client", "os", "clicks", "checks",
    "native_observed", "evidence_sha256",
}


def validate_result(document, *, runtime_head, runtime_tree):
    """Return constant diagnostics only, so rejected private input is not echoed.

    Exactly twelve records are required, including explicit NOT_RUN/BLOCKED rows.
    Checks are claims requiring artifact review; this function does not prove them.
    """
    errors = []
    sha = lambda value, size: isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{%d}" % size, value))
    if not sha(runtime_head, 40) or not sha(runtime_tree, 40):
        return ["expected runtime must use full SHA/TREE"]
    if not isinstance(document, dict) or set(document) != {"results"}:
        return ["expected only results envelope"]
    records = document["results"]
    if not isinstance(records, list) or len(records) != 12:
        return ["all twelve LX records required"]
    seen = set()
    for record in records:
        if not isinstance(record, dict) or set(record) != FIELDS:
            errors.append("record fields differ from safe schema")
            continue
        case = record["case"]
        if not isinstance(case, str) or case not in LX_CHECKS or case in seen:
            errors.append("unknown or duplicate LX case")
            continue
        seen.add(case)
        if record["runtime_head"] != runtime_head or record["runtime_tree"] != runtime_tree:
            errors.append(case + ": runtime mismatch")
        if record["classification"] not in tuple(KINDS) or record["status"] not in tuple(STATUSES):
            errors.append(case + ": invalid classification/status")
        if record["launch_mode"] not in ("reply", "inline", "native-negative", "browser-comparison", "none"):
            errors.append(case + ": invalid launch mode")
        actors, checks = record["actors"], record["checks"]
        actors_ok = isinstance(actors, list) and all(isinstance(a, str) and a in "ABCDE" and len(a) == 1 for a in actors)
        checks_ok = isinstance(checks, list) and all(isinstance(c, str) and c in LX_CHECKS[case] for c in checks)
        if not actors_ok or len(set(actors)) != len(actors):
            errors.append(case + ": only unique actor aliases allowed")
        if not checks_ok or len(set(checks)) != len(checks):
            errors.append(case + ": only unique case checks allowed")
        # Deliberately no URLs, free text notes, IDs, proofs or tokens in this format.
        for field in ("client", "os"):
            value = record[field]
            if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9 ._-]{0,79}", value):
                errors.append(case + ": invalid client/OS label")
        if type(record["clicks"]) is not int or not 0 <= record["clicks"] <= 20:
            errors.append(case + ": invalid click count")
        if type(record["native_observed"]) is not bool:
            errors.append(case + ": native observation must be boolean")
        digest = record["evidence_sha256"]
        if digest is not None and not sha(digest, 64):
            errors.append(case + ": artifact requires SHA256, never URL")
        if record["status"] == "PASS":
            if record["classification"] != "NATIVE" or record["native_observed"] is not True or digest is None:
                errors.append(case + ": PASS requires native observation and artifact digest")
            if not actors_ok or not ACTORS[case].issubset(actors):
                errors.append(case + ": required actors missing")
            if not checks_ok or set(checks) != LX_CHECKS[case]:
                errors.append(case + ": required checks missing")
            expected_mode = "reply" if case in REPLY_CASES else ("browser-comparison" if case == "LX11" else "native-negative")
            if record["launch_mode"] != expected_mode:
                errors.append(case + ": launch mode cannot close this case")
            if case in REPLY_CASES and (type(record["clicks"]) is not int or record["clicks"] != 1):
                errors.append(case + ": exactly one reply tap required")
            if any(not isinstance(record[f], str) or not re.search(r"[0-9]", record[f]) for f in ("client", "os")):
                errors.append(case + ": actual client/OS versions required")
    if seen != set(LX_CHECKS):
        errors.append("LX coverage incomplete")
    return errors


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result", type=Path)
    parser.add_argument("--runtime-head", required=True)
    parser.add_argument("--runtime-tree", required=True)
    args = parser.parse_args(argv)
    try:
        document = json.loads(args.result.read_text(encoding="utf-8"))
        errors = validate_result(document, runtime_head=args.runtime_head, runtime_tree=args.runtime_tree)
    except (OSError, ValueError, TypeError):
        errors = ["unreadable or invalid result document"]
    for error in errors:
        print(error)
    if not errors:
        print("STRUCTURALLY_VALID_ONLY: acceptance unchanged; review native artifacts separately")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
