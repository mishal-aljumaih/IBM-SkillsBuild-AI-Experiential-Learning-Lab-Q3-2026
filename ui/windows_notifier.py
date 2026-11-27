"""
windows_notifier.py — Native Windows desktop notification helper
----------------------------------------------------------------
Sends a real Windows notification (Toast / Tray Balloon) using built-in
Windows PowerShell + .NET / WinRT APIs — no extra pip packages required.

Public API:
  send_windows_notification(title, message, on_done=None)
"""

import subprocess
import threading


def _escape_ps(text: str) -> str:
    """Escape single quotes and newlines for PowerShell single-quoted strings."""
    return (text or "").replace("'", "''").replace("\r", " ").replace("\n", " ")


def _send_sync(title: str, message: str) -> tuple[bool, str]:
    """
    Try Windows 10/11 ToastNotificationManager first, then fall back to
    System.Windows.Forms.NotifyIcon balloon tip.
    """
    t = _escape_ps(title)
    m = _escape_ps(message)

    ps_script = f"""
$ErrorActionPreference = 'Stop'
try {{
    [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
    [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
    $xml = New-Object Windows.Data.Xml.Dom.XmlDocument
    $template = @"
<toast>
  <visual>
    <binding template="ToastText02">
      <text id="1">{t}</text>
      <text id="2">{m}</text>
    </binding>
  </visual>
</toast>
"@
    $xml.LoadXml($template)
    $toast = New-Object Windows.UI.Notifications.ToastNotification $xml
    $appId = '{{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}}\\WindowsPowerShell\\v1.0\\powershell.exe'
    [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
    Write-Output 'TOAST_OK'
}} catch {{
    Add-Type -AssemblyName System.Windows.Forms
    Add-Type -AssemblyName System.Drawing
    $notify = New-Object System.Windows.Forms.NotifyIcon
    $notify.Icon = [System.Drawing.SystemIcons]::Information
    $notify.BalloonTipIcon = [System.Windows.Forms.ToolTipIcon]::Info
    $notify.BalloonTipTitle = '{t}'
    $notify.BalloonTipText = '{m}'
    $notify.Visible = $true
    $notify.ShowBalloonTip(5000)
    Start-Sleep -Milliseconds 1500
    $notify.Dispose()
    Write-Output 'BALLOON_OK'
}}
"""

    try:
        # CREATE_NO_WINDOW prevents a flashing PowerShell console
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=creation_flags,
        )
        out = (proc.stdout or "").strip()
        if proc.returncode == 0 and ("TOAST_OK" in out or "BALLOON_OK" in out):
            method = "Windows Toast" if "TOAST_OK" in out else "Tray Balloon"
            return True, method
        err = (proc.stderr or proc.stdout or "Unknown error").strip()
        return False, err[:160]
    except Exception as exc:
        return False, str(exc)


def send_windows_notification(
    title: str = "Eye & Body Care Agent",
    message: str = "Test notification: Time to rest your eyes (20-20-20 rule)!",
    on_done=None,
):
    """
    Send a Windows notification in a background thread so the UI stays responsive.
    If `on_done(ok: bool, detail: str)` is provided, it is called when finished.
    """
    def _worker():
        ok, detail = _send_sync(title, message)
        if on_done:
            on_done(ok, detail)

    threading.Thread(target=_worker, daemon=True).start()
