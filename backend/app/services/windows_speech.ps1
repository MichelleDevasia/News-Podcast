param([string]$TurnsFile,[string]$WaveFile)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$speech = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $voices = @($speech.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'en-US' })
    if ($voices.Count -lt 2) { throw 'Two en-US voices are required.' }
    $speech.SetOutputToWaveFile($WaveFile)
    $turns = Get-Content -Raw -LiteralPath $TurnsFile | ConvertFrom-Json
    foreach ($turn in $turns) {
        $speech.SelectVoice($voices[[int]$turn[1]].VoiceInfo.Name)
        $speech.Speak([string]$turn[0])
    }
} finally { $speech.Dispose() }
