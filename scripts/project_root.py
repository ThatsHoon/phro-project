"""The project a session belongs to, when it was opened in a subfolder or a git worktree of it. Standard library only."""
from pathlib import Path


def main_checkout(here):
    """The same folder in the repository's main checkout, or None when `here` is not in a linked worktree."""
    for folder in (here, *here.parents):
        link = folder / ".git"
        if link.is_dir():
            return None
        if not link.is_file():
            continue
        try:
            linked = folder / link.read_text(encoding="utf-8").partition("gitdir:")[2].strip()
            common = (linked / (linked / "commondir").read_text(encoding="utf-8").strip()).resolve()
        except (OSError, ValueError):
            continue
        return common.parent / here.relative_to(folder) if common.name == ".git" else None
    return None


def upward(here, cross_repositories):
    for folder in (here, *here.parents):
        yield folder
        if not cross_repositories and (folder / ".git").exists():
            return


def find(start, holds, cross_repositories=False):
    """The nearest folder at or above `start` that `holds` accepts, looking in the main checkout before the worktree.

    A folder with its own repository is another project, so the search ends there unless `cross_repositories` is set."""
    here = Path(start).resolve()
    for begin in (main_checkout(here), here):
        for folder in upward(begin, cross_repositories) if begin else ():
            if holds(folder):
                return folder
    return None
