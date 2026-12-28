"""Record the baselines this project is verified against (plan Step 0, Section 4).

Writes baselines/provenance.json: the bdq repository commit, the SHA-256 of
every pinned input file, the Java reference runner jar and the tagged Java
library releases bundled in it, and the Java version. Re-run when a baseline
changes; ``--check`` reports a difference instead of writing.

Usage:
    python tools/pin_baselines.py --workarea .. [--check]
"""

import argparse
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "baselines" / "provenance.json"

BDQ_FILES = {
    "bdqtest_rdf": "tg2/_review/dist/bdqtest.ttl",
    "bdqval_rdf": "tg2/_review/dist/bdqval.ttl",
    "bdqffdq_rdf": "tg2/_review/dist/bdqffdq.ttl",
    "singlerecord_tests": "tg2/_review/dist/bdqtest_singlerecord_tests_current.csv",
    "multirecord_tests": "tg2/_review/dist/bdqtest_multirecord_tests_current.csv",
    "validation_data": "tg2/_review/docs/guide/implementers/TG2_test_validation_data.csv",
    "validation_data_nonprinting": (
        "tg2/_review/docs/guide/implementers/TG2_test_validation_data_nonprintingchars.csv"
    ),
    "implementers_guide": "tg2/_review/docs/guide/implementers/index.md",
}
JAVA_LIBRARIES = {
    "event_date_qc": "FilteredPush/event_date_qc",
    "sci_name_qc": "FilteredPush/sci_name_qc",
    "geo_ref_qc": "FilteredPush/geo_ref_qc",
    "rec_occur_qc": "FilteredPush/rec_occur_qc",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


def bundled_version(jar: Path, artifact: str) -> str:
    name = f"META-INF/maven/org.filteredpush/{artifact}/pom.properties"
    with zipfile.ZipFile(jar) as archive:
        for line in archive.read(name).decode().splitlines():
            if line.startswith("version="):
                return line.split("=", 1)[1]
    raise SystemExit(f"no version for {artifact} in {jar}")


def java_version() -> str:
    result = subprocess.run(["java", "-version"], capture_output=True, text=True)
    return result.stderr.splitlines()[0]


def build(workarea: Path) -> dict:
    bdq = workarea / "bdq"
    if git(bdq, "status", "--porcelain", "--", "tg2/_review"):
        raise SystemExit("bdq has uncommitted changes under tg2/_review; commit first")

    jars = sorted((workarea / "bdqtestrunner").glob("bdqtestrunner-*-executable.jar"))
    if len(jars) != 1:
        raise SystemExit(f"expected one runner jar, found {len(jars)}")
    jar = jars[0]

    libraries = {}
    for artifact, repository in JAVA_LIBRARIES.items():
        version = bundled_version(jar, artifact)
        repo = workarea / artifact
        libraries[artifact] = {
            "repository": f"https://github.com/{repository}",
            "version": version,
            "tag": f"v{version}",
            "commit": git(repo, "rev-parse", f"v{version}^{{commit}}"),
        }

    return {
        "bdq": {
            "repository": "https://github.com/tdwg/bdq",
            "branch": "master",
            "commit": git(bdq, "rev-parse", "HEAD"),
            "commit_date": git(bdq, "log", "-1", "--format=%cI"),
            "files": {
                key: {"path": path, "sha256": sha256(bdq / path)} for key, path in BDQ_FILES.items()
            },
        },
        "java_runner": {
            "repository": "https://github.com/FilteredPush/bdqtestrunner",
            "jar": jar.name,
            "sha256": sha256(jar),
            "java": java_version(),
            "bundled_libraries": libraries,
        },
        "authority_data": {"note": "Pinned in Steps 1c and 3 onward; none is needed yet."},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workarea", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)

    text = json.dumps(build(args.workarea), indent=2) + "\n"
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current != text:
            print(f"{OUTPUT} is out of date", file=sys.stderr)
            return 1
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
