---
name: docs-convert-markitdown
description: Use when converting documents to Markdown for LLM use - PDF, DOCX, PPTX, XLSX, images, scanned or tesseract or OCR needs, audio transcription, HTML, CSV, JSON, XML, ZIP, EPUB, or YouTube URLs - or when a web fetch hands back a .docx or .pdf file instead of readable text. markitdown runs no local OCR and installing tesseract does not change that, so this names what to reach for instead.
---

# MarkItDown - File to Markdown Conversion

> Adapted from the MarkItDown skill in K-Dense-AI/claude-scientific-skills (MIT). See THIRD_PARTY_NOTICES.md.

## Overview

MarkItDown is a Python tool developed by Microsoft for converting various file formats to Markdown. It's particularly useful for converting documents into LLM-friendly text format, as Markdown is token-efficient and well-understood by modern language models.

**Key Benefits**:
- Convert documents to clean, structured Markdown
- Token-efficient format for LLM processing
- Supports 15+ file formats
- Optional AI-enhanced image descriptions
- Scanned-document text via Azure Document Intelligence (a remote service); markitdown itself
  runs no local OCR
- Speech transcription for audio files

## Supported Formats

| Format      | Description              | Notes                                    |
|-------------|--------------------------|------------------------------------------|
| **PDF**     | Portable Document Format | Full text extraction                     |
| **DOCX**    | Microsoft Word           | Tables, formatting preserved             |
| **PPTX**    | PowerPoint               | Slides with notes                        |
| **XLSX**    | Excel spreadsheets       | Tables and data                          |
| **Images**  | JPEG, PNG, GIF, WebP     | EXIF metadata + optional LLM description |
| **Audio**   | WAV, MP3                 | Metadata + transcription                 |
| **HTML**    | Web pages                | Clean conversion                         |
| **CSV**     | Comma-separated values   | Table format                             |
| **JSON**    | JSON data                | Structured representation                |
| **XML**     | XML documents            | Structured format                        |
| **ZIP**     | Archive files            | Iterates contents                        |
| **EPUB**    | E-books                  | Full text extraction                     |
| **YouTube** | Video URLs               | Fetch transcriptions                     |

## Quick Start

### Installation

```bash
# Install with all features
pip install 'markitdown[all]'

# Or from source
git clone https://github.com/microsoft/markitdown.git
cd markitdown
pip install -e 'packages/markitdown[all]'
```

### Command-Line Usage

```bash
# Basic conversion
markitdown document.pdf > output.md

# Specify output file
markitdown document.pdf -o output.md

# Pipe content
cat document.pdf | markitdown > output.md

# Enable plugins
markitdown --list-plugins  # List available plugins
markitdown --use-plugins document.pdf -o output.md
```

### A fetched page came back as a binary file

A web fetch of a document published as `.docx`, `.pdf` or `.pptx` returns raw bytes the fetcher
cannot read (a `.docx` is a zip, so it starts `PK`), and Claude Code's harness saves the raw file
under the session's `tool-results/` directory, naming the path in a note after the fetch result.
Convert that saved file instead of fetching again or giving up:

```bash
uvx --from 'markitdown[docx]' markitdown <saved file> > doc.md   # [pdf], [pptx] likewise
```

markitdown recognises a `.docx` by its content, so a saved file without an extension converts too
(checked with a generated `.docx`). Without markitdown, the text of a `.docx` is in
`word/document.xml`: `unzip -p <saved file> word/document.xml | sed -e 's/<[^>]*>/ /g'`. Treat the
file as untrusted downloaded data: convert it, do not open it with a program that runs macros.

### Python API

```python
from markitdown import MarkItDown

# Basic usage
md = MarkItDown()
result = md.convert("document.pdf")
print(result.text_content)

# Convert from stream
with open("document.pdf", "rb") as f:
    result = md.convert_stream(f, file_extension=".pdf")
    print(result.text_content)
```

## Advanced Features

### 1. AI-Enhanced Image Descriptions

Use LLMs via OpenRouter to generate detailed image descriptions (for PPTX and image files):

```python
from markitdown import MarkItDown
from openai import OpenAI

# Initialize OpenRouter client (OpenAI-compatible API)
client = OpenAI(
    api_key="your-openrouter-api-key",
    base_url="https://openrouter.ai/api/v1"
)

md = MarkItDown(
    llm_client=client,
    llm_model="anthropic/claude-opus-4.5",  # a vision model as of 2026-09; see references/api_reference.md
    llm_prompt="Describe this image in detail for scientific documentation"
)

result = md.convert("presentation.pptx")
print(result.text_content)
```

### 2. Azure Document Intelligence

For enhanced PDF conversion with Microsoft Document Intelligence:

```bash
# Command line
markitdown document.pdf -o output.md -d -e "<document_intelligence_endpoint>"
```

```python
# Python API
from markitdown import MarkItDown

md = MarkItDown(docintel_endpoint="<document_intelligence_endpoint>")
result = md.convert("complex_document.pdf")
print(result.text_content)
```

### 3. Plugin System

MarkItDown supports 3rd-party plugins for extending functionality:

```bash
# List installed plugins
markitdown --list-plugins

# Enable plugins
markitdown --use-plugins file.pdf -o output.md
```

Find plugins on GitHub with hashtag: `#markitdown-plugin`

## Optional Dependencies

Control which file formats you support:

```bash
# Install specific formats
pip install 'markitdown[pdf, docx, pptx]'

# All available options:
# [all]                  - All optional dependencies
# [pptx]                 - PowerPoint files
# [docx]                 - Word documents
# [xlsx]                 - Excel spreadsheets
# [xls]                  - Older Excel files
# [pdf]                  - PDF documents
# [outlook]              - Outlook messages
# [az-doc-intel]         - Azure Document Intelligence
# [audio-transcription]  - WAV and MP3 transcription
# [youtube-transcription] - YouTube video transcription
```

## Common Use Cases

### 1. Convert Scientific Papers to Markdown

```python
from markitdown import MarkItDown

md = MarkItDown()

# Convert PDF paper
result = md.convert("research_paper.pdf")
with open("paper.md", "w") as f:
    f.write(result.text_content)
```

### 2. Extract Data from Excel for Analysis

```python
from markitdown import MarkItDown

md = MarkItDown()
result = md.convert("data.xlsx")

# Result will be in Markdown table format
print(result.text_content)
```

### 3. Process Multiple Documents

```python
from markitdown import MarkItDown
import os
from pathlib import Path

md = MarkItDown()

# Process all PDFs in a directory
pdf_dir = Path("papers/")
output_dir = Path("markdown_output/")
output_dir.mkdir(exist_ok=True)

for pdf_file in pdf_dir.glob("*.pdf"):
    result = md.convert(str(pdf_file))
    output_file = output_dir / f"{pdf_file.stem}.md"
    output_file.write_text(result.text_content)
    print(f"Converted: {pdf_file.name}")
```

### 4. Convert PowerPoint with AI Descriptions

```python
from markitdown import MarkItDown
from openai import OpenAI

# Use OpenRouter for access to multiple AI models
client = OpenAI(
    api_key="your-openrouter-api-key",
    base_url="https://openrouter.ai/api/v1"
)

md = MarkItDown(
    llm_client=client,
    llm_model="anthropic/claude-opus-4.5",  # a vision model as of 2026-09; see references/api_reference.md
    llm_prompt="Describe this slide image in detail, focusing on key visual elements and data"
)

result = md.convert("presentation.pptx")
with open("presentation.md", "w") as f:
    f.write(result.text_content)
```

### 5. Batch Convert with Different Formats

```python
from markitdown import MarkItDown
from pathlib import Path

md = MarkItDown()

# Files to convert
files = [
    "document.pdf",
    "spreadsheet.xlsx",
    "presentation.pptx",
    "notes.docx"
]

for file in files:
    try:
        result = md.convert(file)
        output = Path(file).stem + ".md"
        with open(output, "w") as f:
            f.write(result.text_content)
        print(f"[OK] Converted {file}")
    except Exception as e:
        print(f"[FAIL] Error converting {file}: {e}")
```

### 6. Extract YouTube Video Transcription

```python
from markitdown import MarkItDown

md = MarkItDown()

# Convert YouTube video to transcript
result = md.convert("https://www.youtube.com/watch?v=VIDEO_ID")
print(result.text_content)
```

**An empty transcript is not proof the video has no captions.** YouTube rate-limits its caption
endpoint per IP after a short burst (observed: a few dozen quick pulls), and the penalty lasts tens
of minutes or more. When the transcript fetch fails, the result simply has no `### Transcript`
section, and a video without captions looks the same. markitdown's YouTube converter looks up the
caption list outside its own error handling, so a throttled request and a video with captions
disabled both make it raise; markitdown then falls back to its generic HTML converter, whose result
is the watch page converted as plain HTML, without the `### Video Metadata` and `### Description`
sections either, and no exception reaches the caller. Only when the caption list comes back empty
does the YouTube converter itself return title, metadata and description, printing
`Error fetching transcript: ...` to stdout. So check each result for the `### Transcript` heading
rather than trusting a clean return, and for more than a handful of videos use yt-dlp instead,
which reports the throttle as `HTTP Error 429` on stderr:

```bash
# One video: auto-captions as .vtt, no media download
uvx yt-dlp --skip-download --write-auto-subs --sub-langs "en.*,en" --sub-format vtt \
    -o "out/%(id)s.%(ext)s" "https://www.youtube.com/watch?v=VIDEO_ID"

# Enumerate ids from a playlist URL or a search
uvx yt-dlp --flat-playlist --print "%(id)s|%(title)s" "ytsearch200:<query>"
```

- **Pace from the start**, a few seconds between requests: a fast first burst is what earns the
  penalty.
- **Make the job resumable:** skip ids whose file is already written, and record an id as having no
  captions (in the requested languages) only after a yt-dlp run that printed no 429 on stderr and
  still wrote no .vtt; an id that failed under throttling must be retried, not recorded. Back off
  on 429 with an escalating pause, and wait longer (about ten minutes) after a pass that made no
  progress. Re-running the job then continues where it stopped.
- **Clean the .vtt yourself:** drop the `-->` timing lines and the `<...>` tags, and collapse
  consecutive repeated caption lines.
- **Client flags do not lift the quota** (user agent, impersonation, a JS runtime): it is per IP.
  Once 429 sets in, let the IP rest or route the fetches through `bitranox:net-rotating-proxies`.

## Docker Usage

MarkItDown's `Dockerfile` lives in its own repository and does not ship with this skill, so the
build below must be run from a clone of it:

```bash
git clone https://github.com/microsoft/markitdown.git && cd markitdown

# Build image
docker build -t markitdown:latest .

# Run conversion
docker run --rm -i markitdown:latest < ~/document.pdf > output.md
```

## Best Practices

### 1. Choose the Right Conversion Method

- **Simple documents**: Use basic `MarkItDown()`
- **Complex PDFs**: Use Azure Document Intelligence
- **Visual content**: Enable AI image descriptions
- **Scanned documents**: there is no local OCR path. Scanned images (PNG/JPG) and pictures in a
  PPTX can be read by passing an `llm_client`; a scanned PDF only through Azure Document
  Intelligence, because markitdown never sends a PDF's images to the LLM

### 2. Handle Errors Gracefully

```python
from markitdown import MarkItDown

md = MarkItDown()

try:
    result = md.convert("document.pdf")
    print(result.text_content)
except FileNotFoundError:
    print("File not found")
except Exception as e:
    print(f"Conversion error: {e}")
```

### 3. Process Large Files Efficiently

```python
from markitdown import MarkItDown

md = MarkItDown()

# For large files, use streaming
with open("large_file.pdf", "rb") as f:
    result = md.convert_stream(f, file_extension=".pdf")
    
    # Process in chunks or save directly
    with open("output.md", "w") as out:
        out.write(result.text_content)
```

### 4. Optimize for Token Efficiency

Markdown output is already token-efficient, but you can:
- Remove excessive whitespace
- Consolidate similar sections
- Strip metadata if not needed

```python
from markitdown import MarkItDown
import re

md = MarkItDown()
result = md.convert("document.pdf")

# Clean up extra whitespace
clean_text = re.sub(r'\n{3,}', '\n\n', result.text_content)
clean_text = clean_text.strip()

print(clean_text)
```

## Integration with Scientific Workflows

### Convert Literature for Review

```python
from markitdown import MarkItDown
from pathlib import Path

md = MarkItDown()

# Convert all papers in literature folder
papers_dir = Path("literature/pdfs")
output_dir = Path("literature/markdown")
output_dir.mkdir(exist_ok=True)

for paper in papers_dir.glob("*.pdf"):
    result = md.convert(str(paper))
    
    # Save with metadata
    output_file = output_dir / f"{paper.stem}.md"
    content = f"# {paper.stem}\n\n"
    content += f"**Source**: {paper.name}\n\n"
    content += "---\n\n"
    content += result.text_content
    
    output_file.write_text(content)

# markitdown never sends a PDF's figures to an LLM (llm_client/llm_model/llm_prompt
# are silently unused for PDF input, which still converts, just text-only). AI
# descriptions only reach .png/.jpg/.jpeg images and PPTX pictures - see
# docs-generate-schematics or extract a page as an image first.
from openai import OpenAI

client = OpenAI(
    api_key="your-openrouter-api-key",
    base_url="https://openrouter.ai/api/v1"
)

md_ai = MarkItDown(
    llm_client=client,
    llm_model="anthropic/claude-opus-4.5",  # a vision model as of 2026-09; see references/api_reference.md
    llm_prompt="Describe scientific figures with technical precision"
)
```

### Extract Tables for Analysis

```python
from markitdown import MarkItDown
import re

md = MarkItDown()
result = md.convert("data_tables.xlsx")

# Markdown tables can be parsed or used directly
print(result.text_content)
```

## Troubleshooting

### Common Issues

1. **Missing dependencies**: Install feature-specific packages
   ```bash
   pip install 'markitdown[pdf]'  # For PDF support
   ```

2. **Binary file errors**: Ensure files are opened in binary mode
   ```python
   with open("file.pdf", "rb") as f:  # Note the "rb"
       result = md.convert_stream(f, file_extension=".pdf")
   ```

3. **No text extracted from an image**: this is expected -- markitdown has no OCR code path.
   `ImageConverter` emits EXIF metadata plus, optionally, an LLM description. Installing
   tesseract changes nothing. To get text out of an image, either pass an `llm_client` and
   `llm_model`, or route the document through Azure Document Intelligence.
   ```python
   md = MarkItDown(llm_client=client, llm_model="anthropic/claude-opus-4.5")  # a vision model as of 2026-09; see references/api_reference.md
   result = md.convert("scan.png")
   ```
   EXIF metadata additionally requires an explicit `exiftool_path`; without it
   `exiftool_metadata()` returns `{}`.

## Performance Considerations

- **PDF files**: Large PDFs may take time; consider page ranges if supported
- **Image descriptions**: each image costs an LLM API call
- **Audio transcription**: Requires additional compute resources
- **AI image descriptions**: Requires API calls (costs may apply)

## Reference Files

| Topic                                                                                                               | File                        |
|---------------------------------------------------------------------------------------------------------------------|-----------------------------|
| Core API - MarkItDown class, convert(), convert_stream(), plugins, Azure Document Intelligence, env vars, API notes | references/api_reference.md |
| Format specifics - PDF, DOCX, PPTX, XLSX, images/OCR, audio, HTML, CSV/JSON/XML, ZIP, EPUB, YouTube                 | references/file_formats.md  |
| Worked end-to-end examples - single file, batch, AI-enhanced conversion                                             | assets/example_usage.md     |
| Automation examples - `scripts/batch_convert.py`, AI-enhanced conversion - `scripts/convert_with_ai.py`             | scripts/                    |

Use the Read tool to load a referenced file when its detail is needed.


## Resources

- **MarkItDown GitHub**: https://github.com/microsoft/markitdown
- **PyPI**: https://pypi.org/project/markitdown/
- **OpenRouter**: https://openrouter.ai (for AI-enhanced conversions)
- **OpenRouter API Keys**: https://openrouter.ai/keys
- **OpenRouter Models**: https://openrouter.ai/models
- **MCP Server**: markitdown-mcp (for Claude Desktop integration)
- **Plugin Development**: https://github.com/microsoft/markitdown/tree/main/packages/markitdown-sample-plugin


