"""Read the text inside copied images with Windows' built-in OCR engine.

Windows 10/11 ship an OCR engine (Windows.Media.Ocr) for the languages you
have installed. Windows PowerShell can reach it without any extra Python
package, so we run a small script per image in a background thread.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys

SCRIPT = r"""
param([string]$Path)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, [Type]$type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
    $null = $task.Wait(-1)
    $task.Result
}
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Path)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) {
    foreach ($lang in [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages) {
        $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
        if ($null -ne $engine) { break }
    }
}
if ($null -eq $engine) { [Console]::Error.WriteLine('No OCR language is installed in Windows.'); exit 3 }
if ($bitmap.PixelWidth -gt [Windows.Media.Ocr.OcrEngine]::MaxImageDimension -or
    $bitmap.PixelHeight -gt [Windows.Media.Ocr.OcrEngine]::MaxImageDimension) {
    [Console]::Error.WriteLine('Image is larger than the OCR limit.'); exit 4
}
$result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
foreach ($line in $result.Lines) { [Console]::Out.WriteLine($line.Text) }
$stream.Dispose()
"""


def clean(raw: str, limit: int = 20_000) -> str:
    """Tidy OCR output: trim lines, drop empty ones and stray single symbols."""
    lines = []
    for line in raw.replace("\r", "").split("\n"):
        line = re.sub(r"[ \t]+", " ", line).strip()
        if len(line) >= 2 or line.isalnum():
            lines.append(line)
    return "\n".join(lines)[:limit]


def available() -> bool:
    return sys.platform == "win32"


class OcrError(Exception):
    pass


def read_text(png_path: str, script_dir: str, timeout: float = 40) -> str:
    """OCR one PNG file. Returns '' if the image has no text; raises OcrError if OCR itself failed."""
    if not available():
        raise OcrError("OCR needs Windows 10 or 11.")
    script = os.path.join(script_dir, "ocr.ps1")
    if not os.path.exists(script) or open(script, encoding="utf-8").read() != SCRIPT:
        with open(script, "w", encoding="utf-8") as f:
            f.write(SCRIPT)
    try:
        r = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", script, "-Path", png_path],
            capture_output=True, timeout=timeout, creationflags=0x08000000)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise OcrError(f"PowerShell didn't run: {exc}") from exc
    if r.returncode != 0:
        err = r.stderr.decode("utf-8", "replace").strip() or r.stdout.decode("utf-8", "replace").strip()
        raise OcrError(err[-800:] or f"exit code {r.returncode}")
    return clean(r.stdout.decode("utf-8", "replace"))
