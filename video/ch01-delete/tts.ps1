param([string]$Script, [string]$Out, [string]$Voice = 'Kangkang', [double]$Rate = 1.0)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime]
[void][Windows.Media.SpeechSynthesis.SpeechSynthesisStream, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
$syn = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$syn.Voice = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.DisplayName -like "*$Voice*" } | Select-Object -First 1
$syn.Options.IncludeWordBoundaryMetadata = $true
$syn.Options.SpeakingRate = $Rate
New-Item -ItemType Directory -Force $Out | Out-Null
$lines = Get-Content -Raw -Encoding UTF8 $Script | ConvertFrom-Json
$res = @()
foreach ($l in $lines) {
  $say = if ($l.say) { $l.say } else { $l.text }
  $t = $asTask.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]).Invoke($null, @($syn.SynthesizeTextToStreamAsync($say)))
  $s = $t.Result
  $fs = [System.IO.File]::Create((Join-Path $Out "$($l.id).wav"))
  $in = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($s); $in.CopyTo($fs); $fs.Close()
  $cues = @()
  foreach ($tr in $s.TimedMetadataTracks) { foreach ($c in $tr.Cues) {
    $cues += @{ t = $c.StartTime.TotalSeconds; s = $c.StartPositionInInput; e = $c.EndPositionInInput; w = $c.Text } } }
  $res += @{ id = $l.id; say = $say; cues = $cues }
}
[System.IO.File]::WriteAllText((Join-Path $Out 'cues.json'), (ConvertTo-Json $res -Depth 6), (New-Object System.Text.UTF8Encoding $false))
"voice: $($syn.Voice.DisplayName); clips: $($res.Count); cues: $(($res | ForEach-Object { $_.cues.Count } | Measure-Object -Sum).Sum)"
