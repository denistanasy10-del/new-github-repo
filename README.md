<div align="center">

<img src="assets/frameflow-mark.svg" width="88" height="88" alt="FrameFlow camera lens logo" />

# FrameFlow

**Spend less time sorting. Spend more time creating.**

Your private photo library, batch image converter, and safe organizer — all on your device.

[![Tests](https://github.com/denistanasy10-del/new-github-repo/actions/workflows/tests.yml/badge.svg)](https://github.com/denistanasy10-del/new-github-repo/actions/workflows/tests.yml)
[![GitHub stars](https://img.shields.io/github/stars/denistanasy10-del/new-github-repo?style=flat)](https://github.com/denistanasy10-del/new-github-repo/stargazers)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-2ea44f.svg)](LICENSE)

<br />

[Launch the app](#launch-the-app) · [Convert images](#convert-a-batch-of-images) · [Get started](#get-started) · [Safety](#safety-by-design)

</div>

FrameFlow brings photo browsing, batch conversion, custom color presets, duplicate detection, and safe organization into one private workspace. Preview a 3D LUT on your photos, export finished copies, and keep your originals untouched.

> **Local-first · no cloud account**
> The browser library scans a folder you explicitly select and keeps it in memory only. Conversion and preset processing run on a loopback-only local server; nothing is sent to an external service, and originals are never overwritten, moved, or deleted.

## At a glance

| Browse | Convert | Presets | Protect |
|:--|:--|:--|:--|
| Preview and search supported photos in your selected folder. | Batch-convert into every encoder available in your Pillow installation. | Preview and apply your own 3D `.cube` color look. | Detect exact duplicates and preview safe organization. |

No cloud account. Local processing. Originals stay untouched by default.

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

### Convert a batch of images

In the app, choose a photo folder, open **Convert**, select one or more available output formats, and start the conversion. Results download together in a ZIP archive with a report for files that could not be decoded.

The CLI offers the same conversion engines with a preview-first workflow:

```bash
# See the conversion plan; no files are written
frameflow convert ~/Pictures ~/Pictures-converted --format WEBP --format AVIF

# Create converted copies after reviewing the plan
frameflow convert ~/Pictures ~/Pictures-converted --format WEBP --format AVIF --quality 88 --apply
```

`frameflow convert --help` lists the encoders available in your current installation. Quality is configurable for lossy JPEG, WebP, and AVIF output. Conversion keeps source files unchanged and never overwrites existing destinations.

### Preview and apply your own preset

Open **Presets**, choose a photo folder, and drop in a 3D `.cube` LUT file. FrameFlow previews the selected photo with the look applied; choose another photo to compare, then select an output format and export finished copies of the selected photos as a ZIP. The export includes a report for any files that could not be decoded. Presets and images are processed by the local app; originals are not changed.

Only standard 3D `.cube` LUTs are supported. 1D LUTs and editor-specific preset formats (such as XMP) are not supported yet. Presets are limited to 16 MB; an export can contain up to 100 photos and 64 MB of source images.

#### Codec support, honestly

FrameFlow discovers encoder plugins available in its installed Pillow build. Common outputs include AVIF, BMP, GIF, JPEG, JPEG 2000, PNG, QOI, TIFF, WebP, TGA, PCX, and PPM; the exact list depends on your Python wheel and platform codecs. Inputs are validated by Pillow when converted; RAW camera formats and some HEIC variants need additional decoders and may be reported as unsupported. No application can promise every proprietary or future codec.

Animated images are converted from their first frame. Transparent pixels become white for formats that cannot store alpha; formats that support alpha preserve it. Images larger than 100 megapixels, individual inputs over 64 MB, and individual outputs over 128 MB are rejected to keep local processing bounded.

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

JPEG, PNG, GIF, BMP, TIFF, WebP, HEIC, JPEG 2000, QOI, TGA, PCX, PPM, ICO, and common RAW extensions: ARW, CR2, CR3, DNG, NEF, ORF, PEF, RAF, RW2, and SRW.

FrameFlow identifies candidates by extension, then Pillow validates and decodes file contents during conversion. Browser previews depend on the browser. Camera RAW and HEIC files may appear in the library but require an installed decoder to convert. Modification dates are used for organization; EXIF capture dates are not read.

## Safety by design

| Default | Guarantee |
|:--|:--|
| **Local-only** | Photos are not sent to an external service. The browser app and conversion endpoint bind to loopback only. |
| **Read-only scan** | Scanning, conversion, and duplicate detection never change your library. |
| **Preview first** | Organization and CLI conversion show a plan first; `--apply` is required to write converted files. |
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

If FrameFlow is useful to you, a GitHub star helps other photo-library users discover it. Bug reports and focused contributions are welcome.

## License

FrameFlow is available under the [MIT License](LICENSE).
