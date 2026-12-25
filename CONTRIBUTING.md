# Contributing to tidakeep

Thanks for helping. Bug reports, ideas, docs and code are all welcome.

- Questions and ideas: use [Discussions](https://github.com/jazzify/tidakeep/discussions).
- Bugs and feature requests: open an [issue](https://github.com/jazzify/tidakeep/issues).
- For large changes, please open an issue before writing code.

## Setup

You need Python 3.13+, [uv](https://docs.astral.sh/uv/), [prek](https://github.com/j178/prek), [ffmpeg](https://ffmpeg.org/download.html), [commitizen](https://commitizen-tools.github.io/commitizen/#installation)

Fork the repository, then:

```bash
git clone https://github.com/<your-username>/tidakeep.git
cd tidakeep
uv sync
prek install
```

## Making a change

1. Create a branch from `main`.
2. Make your change and add tests for it.
3. Run the checks:

   ```bash
   prek run --all-files
   uv run ruff check
   uv run pytest
   ```

4. Commit using [Conventional Commits](https://www.conventionalcommits.org) (`cz commit` helps).
5. Open a pull request. Its title must also follow Conventional Commits, because it becomes the squash commit.

Never include tokens, client secrets or signed media URLs in issues, commits or logs.

By contributing, you agree that your work is licensed under the project's [Apache-2.0 license](LICENSE).
