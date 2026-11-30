"""Run a native MoonBit consumer against the distribution ZIP or the public registry."""
import argparse
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", action="store_true", help="use the published version instead of a local ZIP")
    args = parser.parse_args()
    manifest = (ROOT / "moon.mod").read_text(encoding="utf-8")
    module = re.search(r'^name = "([^"]+)"', manifest, re.M)[1]
    version = re.search(r'^version = "([^"]+)"', manifest, re.M)[1]
    with tempfile.TemporaryDirectory(prefix="moonpv-consumer-") as temp:
        work = Path(temp)
        consumer = work / "consumer"
        consumer.mkdir()
        if not args.registry:
            subprocess.run(["moon", "package", "--frozen"], cwd=ROOT, check=True)
            archive = ROOT / "_build/publish" / (module.replace("/", "-") + "-" + version + ".zip")
            with zipfile.ZipFile(archive) as bundle:
                required = {"moon.mod", "moon.pkg", "LICENSE", "README.md", "tests/fixtures/sunspec/LICENSE"}
                if not required.issubset(bundle.namelist()):
                    raise ValueError("Source package is missing its manifest, documentation or licenses")
                bundle.extractall(work / "library")
            (work / "moon.work").write_text('members = ["./library", "./consumer"]\n', encoding="utf-8")
        (consumer / "moon.mod").write_text(
            'name = "example/pvconsumer"\nversion = "0.1.0"\npreferred_target = "native"\n'
            f'import {{ "{module}@{version}" }}\n', encoding="utf-8")
        (consumer / "moon.pkg").write_text(f'import {{ "{module}" @pv }}\n'
                                           'pkgtype(kind: "executable")\n', encoding="utf-8")
        (consumer / "main.mbt").write_text('fn main {\n  match @pv.scaled_decimal(2301L, -1) {\n'
                                           '    Ok(v) => println(v)\n    Err(e) => abort(e)\n  }\n}\n', encoding="utf-8")
        result = subprocess.run(["moon", "run", ".", "--target", "native"], cwd=consumer,
                                stdout=subprocess.PIPE, text=True, encoding="utf-8", check=True)
        if result.stdout.strip() != "230.1":
            raise ValueError("Expected consumer to print 230.1, got " + result.stdout)
        source = "Mooncakes" if args.registry else "local distribution ZIP"
        print(f"PASS: {module}@{version} from {source}: 230.1")


if __name__ == "__main__":
    main()
