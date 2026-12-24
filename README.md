<div align="center">

<img src="assets/frameflow-mark.svg" width="88" height="88" alt="FrameFlow camera lens logo" />

# FrameFlow

**Spend less time sorting. Spend more time creating.**

An elegant, local-first photo library and organization toolkit.

[![Tests](https://github.com/denistanasy10-del/new-github-repo/actions/workflows/tests.yml/badge.svg)](https://github.com/denistanasy10-del/new-github-repo/actions/workflows/tests.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-2ea44f.svg)](LICENSE)

<br />

[Launch the app](#launch-the-app) · [Get started](#get-started) · [Commands](#commands) · [Safety](#safety-by-design) · [Development](#development)

</div>

FrameFlow gives your photo folders a calm, private workspace. Browse and search a local photo library in your browser, compare exact duplicates, preview a date-based plan, or use the CLI to safely copy files into folders. Your photos stay on your device.

> **Local-first · no cloud account**
> The browser library scans a folder you explicitly select and keeps it in memory only. It does not create an account, catalog, upload, move, or delete photos.

## At a glance

| Browse | Compare | Organize |
|:--|:--|:--|
| Preview supported images and search file names in a selected folder. | Find exact duplicates without loading entire files into memory. | Preview a date-based layout in the app; explicitly copy with the CLI. |

No cloud account. No runtime dependencies. No changes to originals by default.

## Get started

### Install

```bash
git clone https://github.com/denistanasy10-del/new-github-repo.git
cd new-github-repo
python -m venv .venv
```

Activate the environment:

```bash
# macOS / Linux
source .venv/bin/activate
```

```powershell
# Windows PowerShell
.venv\Scripts\Activate.ps1
```

Install FrameFlow:

```bash
python -m pip install -e .
```

### Launch the app

```bash
frameflow app
```

FrameFlow opens a private, loopback-only page in your browser. Select a photo folder to view supported image previews, search file names, compare exact duplicates, and preview date folders. The app server runs only while the command is open; press `Ctrl+C` to stop it. If the browser does not open automatically, copy the local address shown in the terminal.

To keep the terminal URL handy and open it yourself:

```bash
frameflow app --no-browser
```

The app can preview an organization plan but does not copy or alter files. To perform a copy, use the CLI command below.

### Your first scan

```console
$ frameflow scan ~/Pictures/Weekend
IMG_1024.JPG    4.8 MB
IMG_1025.JPG    5.1 MB

Found 2 images (9.9 MB total).
```

## Commands

### Scan a folder

```bash
frameflow scan ~/Pictures
```

Lists supported files with readable sizes and reports a total. Scanning is read-only and symbolic links are skipped.

### Find exact duplicates

```bash
frameflow duplicates ~/Pictures
```

Only byte-for-byte identical files are reported as duplicates. Similar-looking photos and resized or re-encoded copies are not detected.

### Preview, then copy into date folders

```bash
# Preview only; does not create or change files
frameflow organize ~/Pictures ~/Pictures-organized

# Explicitly copy the planned files; originals are kept
frameflow organize ~/Pictures ~/Pictures-organized --apply
```

The destination is grouped by each image's **file modification date**, not its EXIF capture date. If names collide, FrameFlow adds a numbered suffix instead of overwriting. If a source file changes after the preview, the copy is stopped.

### See all options

```bash
frameflow --help
frameflow organize --help
frameflow --version
```

## Supported extensions

JPEG, PNG, GIF, BMP, TIFF, WebP, HEIC, and common RAW extensions: ARW, CR2, CR3, DNG, NEF, ORF, PEF, RAF, RW2, and SRW.

FrameFlow identifies files by extension. The browser can preview formats supported by your browser; some camera RAW and HEIC files may appear as file-type tiles instead. Modification dates are used for organization; EXIF capture dates are not read.

## Safety by design

| Default | Guarantee |
|:--|:--|
| **Local-only** | Photos are not uploaded. The browser app serves its bundled page from a loopback-only local server. |
| **Read-only scan** | Scanning and duplicate detection never change your library. |
| **Preview first** | The app shows a plan only; `--apply` is required in the CLI to copy. |
| **Keep originals** | Files are copied, never moved or deleted. |
| **No silent overwrite** | Name collisions get a numbered suffix; existing files are left untouched. |
| **Change-aware** | A source file that changes after preview is rejected during copying. |

Keep a backup before applying bulk file operations, as with any photo workflow.

## Development

```bash
python -m pip install -e ".[dev]"
python -m unittest discover -s tests -v
ruff check src tests
```

The test suite uses Python's standard library; Ruff checks code style. GitHub Actions runs tests on Python 3.11, 3.12, and 3.13 across Ubuntu, macOS, and Windows.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the development and pull request workflow.

## Roadmap

The app and CLI intentionally focus on safe discovery and organization. Potential next steps:

- EXIF capture-date and camera metadata
- An optional persistent local catalog
- Keyboard-first photo triage
- Similarity detection for near-duplicate images

These are ideas, not promises or currently available features. Suggestions and focused contributions are welcome via [GitHub Issues](https://github.com/denistanasy10-del/new-github-repo/issues).

## License

FrameFlow is available under the [MIT License](LICENSE).
