"""Create the Firestore TTL configuration suggested for this MVP.

Firestore TTL is configured via the ``gcloud firestore fields ttls update``
command at deploy time. This script exists as a convenience runner that
prints (or executes, with ``--apply``) the same gcloud command for the two
collections we age out: ``conversations`` and ``processed_messages``.

The ``expires_at`` field on each doc is what Firestore uses as the TTL cue.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from trauma_assessment.config import get_settings  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="run the gcloud commands")
    args = parser.parse_args()

    settings = get_settings()
    project = settings.gcp_project
    if not project:
        print("GCP_PROJECT is empty - set it in .env first", file=sys.stderr)
        return 2

    commands = [
        [
            "gcloud", "firestore", "fields", "ttls", "update", "expires_at",
            "--collection-group=conversations",
            f"--project={project}",
            "--enable-ttl",
        ],
        [
            "gcloud", "firestore", "fields", "ttls", "update", "expires_at",
            "--collection-group=processed_messages",
            f"--project={project}",
            "--enable-ttl",
        ],
        [
            "gcloud", "firestore", "fields", "ttls", "update", "expires_at",
            "--collection-group=turns",
            f"--project={project}",
            "--enable-ttl",
        ],
    ]

    for cmd in commands:
        print(" ".join(cmd))
        if args.apply:
            subprocess.run(cmd, check=False)

    if not args.apply:
        print("\nRe-run with --apply to execute.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
