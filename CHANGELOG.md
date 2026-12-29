## 1.2.0 (2026-12-28)

### Feat

- **auth**: remove requests in favor of aiohttp and async IO

### Refactor

- improve type handling and error specificity in CLI and utils

## 1.1.0 (2026-12-24)

### Feat

- **auth**: add new android auth method to enable 24-bit tracks

### Fix

- **docker**: update package name

### Refactor

- **clients**: move client modules to core/clients

## 1.0.1 (2026-12-23)

### Refactor

- **tidakeep**: project brand overhaul

## 1.0.0 (2026-12-23)

### Feat

- **cli**: add --version option and improve help output
- **tiddle**: add prek checks, includes ruff, ty, bandit and commitizen

### Fix

- **api**: add custom exception for lyrics API errors
- **download**: handle --no-skip flag with positive semantics
- **download**: route failed downloads to error handler in run_plan
- **download**: write lyrics only if metadata_lyrics is enabled
- **download**: fetch albums info only when needed
- **debug**: fix concurrent calls collision, restrict debug files to owner
- **store**: fix silent auth-file deletion, use getpass instead of getlogin
- **utils/auth**: fix auth file flags and mode to avoid non-owner manipulation
- handle null/missing fields in Video API responses (#295)

### Refactor

- **tidakeep**: project brand overhaul
- **models**: move url parsing from model to utils
- **utils**: rename format to templates
- **core**: switch from request to aiohttp for TidalClient
- **commands**: replace ctx injection for explicit external layer service
- **cli**: move cli settings to cli
- **commands/auth**: inject auth data in ctx
- **cli**: update ctx with new api pattern
- **api**: add service layer to apis
- **auth**: add auth storage protocol
- **api**: prevent infinite token refresh loop
- **auth**: move auth api to core/api
- **cli**: pass download resources through subcommand results
- **console**: replace console injection for a singleton
- **tiddl**: move from implicit imports to explicit
- **tiddl**: remove .vscode
- **auth**: move auth utils from cli to core
- **commands/download**: move subcommands inside download command folder
- **gitignore**: allow uv.lock back
- **commands/download**: centralize shapes
- **models**: centralize models and types
- **commands/download**: refactor download command and remove all closures
- **commands/download**: update album_id reference in API call
- **commands/download**: extract pagination logic to core
- **commands/download**: extract item pipeline closure from command
- **commands/download**: move metadata item to core/metadata
- **command/download**: move nested closures from download command
- **cli**: update downloader logic to use core downloader
- **core**: move downloader logic from cli
- **tiddl**: centralize project models
- **tiddl**: centralize constants
- **tiddl**: centralize project types
- **core**: centralize project exceptions
- **cli**: remove auth_data logging
- **core/utils**: update subprocess check boolean
- **tiddl**: run pre-commit checks over all files
- **cli**: unify commands/subcommands under explicit assignament pattern

### Perf

- **download**: reuse sessions for downloads instead of creating new ones
