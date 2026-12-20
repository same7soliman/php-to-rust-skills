# Turn a migration lesson into a pull request

This workflow is optional. Start it once at the end of a migration phase only if the user explicitly chooses to contribute. Finish the port and deliver the results first. There is no per-file contribution step, automatic prompt, or background upload.

**What would have prevented the hardest mistake?** Give the next person a small experiment they can run before making it.

Contributions go to [same7soliman/php-to-rust-skills](https://github.com/same7soliman/php-to-rust-skills) through pull requests. **Only @same7soliman reviews for acceptance and merges.** Read the [project permissions](LICENSE.md) before submitting.

## 1. Separate the lesson from the application

Review the completed phase as a whole. Group repeated issues by cause. Pick one transferable lesson and summarize the faulty assumption, observable difference, fix, and missing guidance. If the user has authorized online research, check the current skill and [existing PRs](https://github.com/same7soliman/php-to-rust-skills/pulls?q=is%3Apr) with general terms. Skip a PR if the problem is already addressed.

Rebuild the example from scratch using invented names and data. Keep private repositories, source code, logs, IDs, URLs, credentials, file names, screenshots, and production data out of branches, commit messages, tests, and PRs. If the lesson depends on confidential information, keep it local.

## 2. Show the mistake before fixing it

Suppose PHP filters a list and serializes the remaining values. Try these commands locally.

```sh
php -r 'echo json_encode(array_filter(["A", "", "C"])), PHP_EOL;'
php -r 'echo json_encode(array_values(array_filter(["A", "", "C"]))), PHP_EOL;'
```

| Observation | What the next port should test |
| --- | --- |
| `{"0":"A","2":"C"}` | With a gap in the numeric keys, the first expression produced an object. |
| `["A","C"]` | Explicit reindexing gave a list for the same input. |
| A Rust implementation that collects both results into a vector | The first case would lose the key gap. Check both return shapes before choosing a representation. |

A useful PR title would be **Check sparse PHP array keys before choosing a Rust vector**. A strong change names the affected boundary, reproduces the mistake, and tests both cases. A blanket rule to convert every collection to a map would break the second case.

## 3. Make one focused change

For a local draft, use a clean copy of the skill. With permission to access GitHub, use a fresh checkout of **the skill**, separate from the application and from any installed skill. Substitute a new public branch name for the example below.

```sh
git clone https://github.com/same7soliman/php-to-rust-skills.git skill-contribution
cd skill-contribution
git switch -c lesson/sparse-array-keys
cp .github/pull_request_template.md .git/lesson.md
```

| What was missing? | Where to put it |
| --- | --- |
| A decision that changes the overall migration workflow | [SKILL.md](SKILL.md) |
| A PHP or framework behavior | [Compatibility notes](references/traps.md), with version and sample output |
| A step for a particular kind of project | The relevant [playbook](guides/README.md) and a reproducible exercise |
| A checker accepted a wrong result | The affected tool, one failing synthetic fixture, and a neighboring passing case |

First demonstrate the gap on the unchanged skill. For a tool, run the new regression test before applying the fix. For guidance, walk through the old instruction on the synthetic input and identify precisely what it missed. Repeat after the change and run the [verification commands](README.md#verify-the-toolkit). Document any checks you could not run.

Fill in `.git/lesson.md` using the [PR template](.github/pull_request_template.md). Include exact commands, expected output, observed output before and after, and the unaffected case. Stage only the files you intend to share. Review the staged patch and commit identity. For example, a documentation-only change could use the following commands.

```sh
git add -- references/traps.md
git diff --cached --check
git diff --cached
git commit -m "Check sparse PHP array keys before choosing a Rust vector"
git show --format=fuller HEAD
python3 scripts/lesson.py --title "Check sparse PHP array keys before choosing a Rust vector" --body .git/lesson.md
```

The last command checks the local branch, file scope, and PR structure offline. It expects a clean checkout and one commit based on `origin/main`. Inspect the text and patch yourself. Structural checks cannot verify confidentiality or the technical claim.

## 4. Submit the public PR

**For agents:** opting in to prepare a lesson only authorizes a local draft. Before any public fork, push or PR, confirm that the contributor authorized publication of this specific change from their account. Show the proposed title, body, patch, and destination if permission is missing. Keep a local draft if they decline or GitHub is unavailable. Never use the application repository as a contribution branch.

With permission, use a personal fork on GitHub. If one does not exist, [create a fork](https://github.com/same7soliman/php-to-rust-skills/fork) with the original repository name. Keep the clean checkout's `origin` pointing at the original skill. The helper uses Git and an authenticated GitHub CLI (`gh`) and verifies the fork's parent. The owner can use a separate lesson branch in the original repository.

```sh
python3 scripts/lesson.py --title "Check sparse PHP array keys before choosing a Rust vector" --body .git/lesson.md --submit
```

The helper looks for an open PR from that branch. If found, it returns the link without pushing. Otherwise it pushes the reviewed commit to the lesson branch and opens a PR against `same7soliman/php-to-rust-skills:main`. If creation fails after a push, check the branch and open PRs before retrying.

You can also push the reviewed branch to your fork and use [GitHub's comparison page](https://github.com/same7soliman/php-to-rust-skills/compare) to submit the same template. Return the actual PR link. Respond to review on that branch. Leave merging and publication to the owner.
