# ==============================================================================
# LABEL:               Launch Aether MD Forge (desktop)
# USE:                 Start the Chrome-free pywebview app from any shell or shortcut.
# MECHANISM_OF_ACTION: Runs app.py with pythonw (no console window) from this script's folder; falls back to python.
# ==============================================================================
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = (Get-Command pythonw -ErrorAction SilentlyContinue).Source
if (-not $py) { $py = (Get-Command python).Source }
Start-Process -FilePath $py -ArgumentList @('-B', "`"$here\app.py`"") -WorkingDirectory $here
