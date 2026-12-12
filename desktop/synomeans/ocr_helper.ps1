# Synomeans OCR helper: uses the OCR engine built into Windows.
# Reads one image path per line on stdin, writes one JSON line of words + positions per image.
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-Op($op, [Type]$t) { $task = $asTask.MakeGenericMethod($t).Invoke($null, @($op)); $task.Wait(-1) | Out-Null; $task.Result }
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
while ($true) {
  $path = [Console]::In.ReadLine(); if ($path -eq $null -or $path -eq 'quit') { break }
  try {
    $file = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
    $stream = Wait-Op ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $dec = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bmp = Wait-Op ($dec.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $res = Wait-Op ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult])
    $lines = @(); foreach ($l in $res.Lines) { $ws = @(); foreach ($w in $l.Words) { $r = $w.BoundingRect; $ws += @{ t = $w.Text; x = $r.X; y = $r.Y; w = $r.Width; h = $r.Height } }; $lines += @{ words = $ws } }
    $stream.Dispose()
    [Console]::Out.WriteLine((ConvertTo-Json @{ lines = $lines } -Depth 6 -Compress))
  } catch { [Console]::Out.WriteLine((ConvertTo-Json @{ error = "$_" } -Compress)) }
  [Console]::Out.Flush()
}
