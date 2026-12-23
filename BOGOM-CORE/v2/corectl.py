"""Executable local starting point for BOGOM CORE v2."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4

from capability_registry import Need, Provider, Registry
from core_version import CORE_VERSION, CORE_RELEASE
from dispatcher import DispatchError, LocalContext, dispatch
from local_execution import LocalGrant, OperationJournal, Receipt, execute_status

BASE = "core.status"
KNOWN_OPTIONAL = ("text.local", "vision.observe", "motion.actuate", "network.sync")


def startup(registry, *, required=(BASE,), optional=KNOWN_OPTIONAL, package=None):
    """Report facts about this installation and remain neutral at boot."""
    needed = frozenset(required)
    report = {}
    for cap in sorted(needed | set(optional)):
        result = registry.resolve(Need(cap), package=package)
        if result.binding is None:
            report[cap] = {"available": False,
                           "reasons": [{"provider": r.provider, "reason": r.reason}
                                       for r in result.rejected]}
        else:
            report[cap] = {"available": True, "provider": result.binding.provider.label}
    missing = sorted(cap for cap in needed if not report[cap]["available"])
    return {"core_version": CORE_VERSION, "core_release": CORE_RELEASE, "mode": "safe_mode" if missing else "ready",
            "identity": "neutral", "missing_required": missing, "capabilities": report}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["status"])
    parser.add_argument("--operation-id", default=None, metavar="UUID4")
    parser.add_argument("--journal", metavar="SQLITE_PATH",
                        help="record opt-in, local neutral operation receipts")
    parser.add_argument("--require", action="append", default=[], metavar="CAPABILITY")
    parser.add_argument("--inventory", action="store_true", help="show passive ADAPT inventory only")
    parser.add_argument("--self-model", action="store_true", help="describe this CORE invocation from available evidence")
    parser.add_argument("--virtual-marker-package", action="store_true",
                        help="verify the bundled synthetic VISION provider and its local weights")
    parser.add_argument("--disable-status", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.journal is not None:
        if args.inventory:
            parser.error("--inventory cannot be combined with --journal")
        if args.self_model:
            parser.error("--self-model cannot be combined with --journal")
        if args.virtual_marker_package:
            parser.error("--virtual-marker-package cannot be combined with --journal")
    if args.journal is not None and (not args.journal or args.journal == ":memory:"):
        parser.error("--journal requires a persistent file")
    # Fixed in-process provider only. Startup does not search for or start executables.
    providers = [Provider("builtin", Need(BASE), probe_ok=not args.disable_status)]
    optional = KNOWN_OPTIONAL
    package_scope = None
    if args.virtual_marker_package:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "BOGOM-PACKAGES"))
        from virtual_marker_package import CAPABILITY, MANIFEST, PACKAGE, inspect_package
        marker = inspect_package()
        providers.append(marker.provider())
        optional = (*optional, CAPABILITY)
        package_scope = PACKAGE
    registry = Registry(providers)
    report = startup(registry, required=(BASE, *args.require), optional=optional, package=package_scope)
    if args.virtual_marker_package:
        report["virtual_marker_package"] = {"manifest": MANIFEST, "resource_state": marker.resource_state,
                                            "permissions_granted": []}
    if args.inventory:
        from adapt_inventory import snapshot
        report["inventory"] = snapshot()
    if args.self_model:
        from self_model import describe
        report["self_model"] = describe(report, report.get("inventory"))
    # Status remains a read-only boot diagnostic when its provider is unavailable.
    origin = LocalContext("local", "corectl")
    try:
        accepted = dispatch(
            {"operation_id": str(uuid4()) if args.operation_id is None else args.operation_id,
             "operation": BASE, "target": "local"},
            origin=origin, registry=registry,
        )
    except DispatchError as exc:
        report["dispatch"] = {"accepted": False, "reason": str(exc)}
    else:
        report["dispatch"] = {"accepted": True, "operation_id": accepted.operation_id,
                              "operation": accepted.operation, "target": accepted.target}
        if args.journal is not None:
            # Required capabilities affect the returned status. They may not
            # change operation semantics for an already journaled request ID.
            if args.require:
                parser.error("--require cannot be combined with --journal")
            try:
                journal = OperationJournal(args.journal)
            except sqlite3.Error:
                receipt = Receipt("denied", "journal_unavailable")
            else:
                receipt = execute_status(
                    accepted, grant=LocalGrant(origin, frozenset({BASE})),
                    registry=registry, journal=journal, read_status=lambda: report["mode"],
                )
            report["execution"] = asdict(receipt)
    print(json.dumps(report, ensure_ascii=False))
    executed = args.journal is None or report.get("execution", {}).get("state") == "completed"
    return 0 if report["mode"] == "ready" and report["dispatch"]["accepted"] and executed else 2


if __name__ == "__main__":
    raise SystemExit(main())
