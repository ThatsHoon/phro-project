"""Run by pre-commit and by CI before a tag: checks that pyproject's version is not already tagged."""
import subprocess
import sys
import tomllib


def version():
    with open("pyproject.toml", "rb") as f:
        return tomllib.load(f)["project"]["version"]


def main():
    v = version()
    tags = subprocess.run(["git", "tag"], capture_output=True, text=True).stdout.split()
    if f"v{v}" in tags:
        print(f"version {v} is already tagged; bump pyproject.toml")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
