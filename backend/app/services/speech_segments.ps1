param([string]$ManifestFile,[string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$speech = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voices = @($speech.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'en-US' })
    if ($voices.Count -lt 2) { throw 'Two en-US desktop voices are required.' }
    $speech.Rate = 0
    $chunks = Get-Content -Raw -LiteralPath $ManifestFile | ConvertFrom-Json
    foreach ($chunk in $chunks) {
        $destination = Join-Path $OutputDirectory ($chunk.id + '.wav')
        if (-not (Test-Path -LiteralPath $destination)) {
            $temporary = $destination + '.partial.wav'
            $speech.SelectVoice($voices[[int]$chunk.host].VoiceInfo.Name)
            $speech.SetOutputToWaveFile($temporary)
            $speech.Speak([string]$chunk.text)
            $speech.SetOutputToNull()
            Move-Item -LiteralPath $temporary -Destination $destination
        }
        Write-Output ('{"chunk":"' + $chunk.id + '"}')
    }
} finally { $speech.Dispose() }
