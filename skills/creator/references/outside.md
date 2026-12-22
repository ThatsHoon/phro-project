# Reading an outside repository before an install

Used by `place.md` step 3. Write no brief file; tell the user what you found.

## Read

Take `owner/repo` from the link. Before any GitHub call, follow the account rules in the user's CLAUDE.md, if any.

Read in parallel:

```bash
gh repo view OWNER/REPO --json description,primaryLanguage,languages,stargazerCount,forkCount,createdAt,pushedAt,licenseInfo,repositoryTopics,isFork,isArchived,homepageUrl,owner
gh api repos/OWNER/REPO/readme -H "Accept: application/vnd.github.raw" | head -c 25000
gh api repos/OWNER/REPO/contents --jq '.[].name'
gh api repos/OWNER/REPO/releases/latest --jq '.tag_name+" "+.published_at'
```

If the README is in another language, find an English one (README_EN.md and the like) in the listing and read it too.

If the quick start runs a script or a package hook (`install.sh`, `setup.sh`, `postinstall`, `curl | sh`), read that file before recommending the install: what it downloads, what it installs, whether it needs root, where it sends anything. This step is not optional. If the file cannot be read, say so as a risk.

## Risk signals

Look for these in the README, the scripts above and the metadata. Report only what you found.

- Stars as a gate for features, or stars far beyond the repo's age (compare stars, forks and created date)
- Bypassing another service's free quota or accounts, posing as an official client, rotating IPs to dodge limits
- Remote notices, auto-update or remote config that let the maintainer reach installed machines
- Where credentials, API keys, prompts and target data go, and whether they are logged
- Benchmarks the project ran on itself, with or without a way to reproduce them; inflated comparisons
- A same-name fake package, archived, stale, a fork, or a re-upload of another repo that is not a GitHub fork
- Offensive or dual-use tools: note that they are for authorized targets only
