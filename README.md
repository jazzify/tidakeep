# TidaKeep

Download tracks and videos from Tidal with maximum quality. `tidakeep` is a CLI application and Python library.

> **Forked from [tiddl](https://github.com/oskvr37/tiddl)** by [oskvr37](https://github.com/oskvr37). This fork has been substantially modified and is developed and versioned independently. It is not maintained or endorsed by the original author.

> **Disclaimer:**
> This app is for personal use only and is not affiliated with Tidal. Users must ensure their use complies with Tidal's terms of service and local copyright laws. Downloaded tracks are for personal use and may not be shared or redistributed. The developer assumes no responsibility for misuse of this app.

---

> **Important:** Make sure you have `ffmpeg` installed on your system, as it is required to convert downloaded tracks to the proper format.

## Download live demo:

![til](docs/download_live_demo.gif)

## Installation

Requires Python 3.13 or newer and [`ffmpeg`](https://ffmpeg.org/download.html).

```bash
uv tool install tidakeep
# or
pip install tidakeep
```

## Usage

Run the app with the `tidakeep` or `tk` command:

    $ tk --help
     Usage: tk [OPTIONS] COMMAND [ARGS]...

    ┌─ Options ───────────────────────────────────────────────────────────────────┐
    │ --version                   <bool>  Show the version and exit.              │
    │ --omit-cache                <bool>                                          │
    │ --debug                     <bool>                                          │
    │ --install-completion        <bool>  Install completion for the current      │
    │                                     shell.                                  │
    │ --show-completion           <bool>  Show completion for the current shell,  │
    │                                     to copy it or customize the             │
    │                                     installation.                           │
    │ --help                      <bool>  Show this message and exit.             │
    └─────────────────────────────────────────────────────────────────────────────┘
    ┌─ Commands ──────────────────────────────────────────────────────────────────┐
    │ auth      Manage Tidal authentication.                                      │
    │ download  Download resources from TIDAL, including tracks, albums,          │
    │           playlists, and videos.                                            │
    └─────────────────────────────────────────────────────────────────────────────┘

## Authentication

Log in to the app with your Tidal account by running:

```bash
tk auth login
```

Follow the on-screen instructions to complete the authentication process.

### Login methods

There are two login methods available:

| Method           | Max `track_quality` setting | Max audio quality           |
| ---------------- | --------------------------- | --------------------------- |
| Device (default) | `lossless`                  | 16-bit FLAC (up to 48 kHz)  |
| Android (opt-in) | `max`                       | 24-bit FLAC (up to 192 kHz) |

The device login is the default and works with the familiar TV device-code flow. If you have Hi-Res equipment and want the best quality, switch to the android login:

```bash
tk auth logout
tk auth login --android
```

When using the android login, follow the prompts:

1. Open the authorization URL in your browser and log in to Tidal.
2. After logging in, the browser redirects to a URL like `https://tidal.com/android/login/auth?code=...` -- the page may look blank or show an error, that's normal.
3. Copy the full URL from your browser's address bar and paste it back into the terminal.

**Important:** the redirect URL expires quickly (around 10 seconds). Copy it immediately after the redirect happens -- if you wait too long, the code will be invalid and you'll need to start over.

## Downloading

You can download tracks, videos, albums, artists, playlists, and mixes:

```bash
tk download url <url>
```

> **Tip:** You don't have to paste full URLs. Shortened formats like `track/103805726` or `album/103805723` will also work. Run `tk download` to see all available download options.

### Quality Options

| Quality  | File Extension | Details               |
| -------- | -------------- | --------------------- |
| `LOW`    | `.m4a`         | 96 kbps               |
| `NORMAL` | `.m4a`         | 320 kbps              |
| `HIGH`   | `.flac`        | 16-bit, 44.1 kHz      |
| `MAX`    | `.flac`        | Up to 24-bit, 192 kHz |

### Output Formatting

You can format filenames and organize downloaded resources into specific directories using templates.
For example, setting the output flag to `"{album.artist}/{album.title}/{item.number:02d}. {item.title}"` will structure your downloads like this:

    Music
    └── Kanye West
        └── Graduation
            ├── 01. Good Morning.flac
            ├── 02. Champion.flac
            ├── 03. Stronger.flac
            └── ...

> **Note:** Learn more about file templating in the [docs](docs/templating.md).

---

## Configuration

Configuration files are stored in your home directory by default (`~/.tidakeep`).
You can (and should) create a `config.toml` file to customize the app's behavior. You can copy the [example config](docs/config.example.toml) to get started.

## Environment Variables

- **`TIDAKEEP_PATH`**: Set a custom path for the `tidakeep` app directory.
  _Example:_ `TIDAKEEP_PATH=~/custom/tidakeep tk auth login`
- **`TIDAKEEP_AUTH`**: Override default credentials if authentication stops working.
  _Format:_ `TIDAKEEP_AUTH=<CLIENT_ID>;<CLIENT_SECRET>`

---

## Development & Contributing

This fork enforces strict code quality, type safety, and security standards using a modern Python tooling stack. Contributions are welcome. Please ensure your PRs pass all local checks before submitting.

### Tooling Stack

- **[prek](https://github.com/j178/prek)**: A fast, drop-in replacement for `pre-commit` written in Rust, used to run all checks automatically.
- **[ty](https://github.com/astral-sh/ty)**: A high-performance Python type checker.
- **[ruff](https://github.com/astral-sh/ruff)**: An extremely fast Python linter and code formatter.
- **[bandit](https://github.com/PyCQA/bandit)**: A security linter to find common security issues in Python code.
- **[import-linter](https://github.com/import-linter/import-linter)**: Impose constraints on the imports between your Python modules.

### Where things live

`core` is the library. It never imports `cli`, `typer` or `rich`.
Every shape of data has exactly one home, so look here first:

| You are looking for                                  | Look in         |
| ---------------------------------------------------- | --------------- |
| Literals, enums                                      | `types.py`      |
| Constants                                            | `constants.py`  |
| Exceptions                                           | `exceptions.py` |
| Protocols and callback types                         | `protocols.py`  |
| Pydantic models and dataclasses                      | `models/`       |
| ... shapes we receive from Tidal                     | `models/tidal/` |
| ... shapes we define (settings, options, plans, ...) | `models/*.py`   |

Everything else (`api`, `auth`, `metadata`, `utils`, `download`) is behavior.
A helper dataclass used by a single module may stay in that module, as a private name.

#### Layers

Each layer may import only from the ones below it (checked by `lint-imports`,
see `[tool.importlinter]` in `pyproject.toml`).

```
cli
 └─ core.download
     └─ api · metadata · protocols                    (never import each other)
         └─ clients                                  (HTTP for auth + tidal)
             └─ utils
                 └─ models
                     └─ constants
                         └─ types · exceptions        (import nothing from tidakeep)
```

A type belongs in the lowest layer that can hold it: everything it references
must be in that layer or below. If a type needs something from a higher layer,
the type belongs there too.

### Setup for Development

1.  Clone the repository:

```bash
git clone https://github.com/jazzify/tidakeep
cd tidakeep
```

2.  Create and setup your development environment:

```bash
uv sync
```

3.  Install the `prek` hooks:

```bash
# Install prek from https://prek.j178.dev/dev/installation/
prek install
```

---

## Using Docker

**Coming soon**

---

## Resources

- [Tidal API Wiki](https://github.com/Dniel97/RedSea/wiki/Tidal-API) (API endpoints reference)
- [Tidal-Media-Downloader](https://github.com/yaronzz/Tidal-Media-Downloader) (Original inspiration)

---

## License

This project is licensed under the **Apache License 2.0**.
See the [LICENSE](LICENSE) file for full details. The original copyright and attribution notices have been preserved in accordance with the license terms.
