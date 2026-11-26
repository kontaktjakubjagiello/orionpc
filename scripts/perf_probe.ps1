# Sonda FPS Victory: mierzy fps z tytulu okna (Victory pokazuje "N fps, ms/frame"),
# naprzemiennie fokusujac okno gry i konsole runnera, aby odtworzyc zaobserwowana
# roznice "nieaktywne 30 fps / aktywne 5 fps".
param([int]$Cycles = 8, [int]$CycleSec = 25)

Add-Type @"
using System;
using System.Runtime.InteropServices;
public class W {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
  [DllImport("user32.dll")] public static extern void keybd_event(byte bVk, byte bScan, uint dwFlags, UIntPtr dwExtraInfo);
}
"@

function Focus-Hwnd([IntPtr]$h) {
  [W]::keybd_event(0x12, 0, 0, [UIntPtr]::Zero)
  [void][W]::SetForegroundWindow($h)
  [W]::keybd_event(0x12, 0, 2, [UIntPtr]::Zero)
}

function Get-VictoryHwnd {
  $v = Get-Process victory -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
  if ($v) { $v.MainWindowHandle } else { [IntPtr]::Zero }
}

function Get-RunnerHwnd {
  Get-Process cmd -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -eq 'VIctoryRunner' } |
    Select-Object -First 1 -ExpandProperty MainWindowHandle
}

$log = 'C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\perf_probe.log'
"# start $(Get-Date -Format HH:mm:ss)" | Set-Content $log

Start-Process -FilePath 'C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\run_victory_perf.bat'
Start-Sleep -Seconds 75   # boot gry zanim fps pojawi sie w tytule

for ($c = 1; $c -le $Cycles; $c++) {
  $v = Get-Process victory -ErrorAction SilentlyContinue
  if (-not $v) { Add-Content $log "cykl ${c}: proces Victory zakonczony"; break }

  if ($c % 2 -eq 1) {
    $h = Get-VictoryHwnd
    if ($h -ne [IntPtr]::Zero) { Focus-Hwnd $h }
    $state = 'focused'
  } else {
    $h = Get-RunnerHwnd
    if ($h -ne [IntPtr]::Zero) { Focus-Hwnd $h }
    $state = 'unfocused'
  }
  Start-Sleep -Seconds 4

  $samples = @()
  $deadline = (Get-Date).AddSeconds($CycleSec)
  while ((Get-Date) -lt $deadline) {
    $v = Get-Process victory -ErrorAction SilentlyContinue
    if (-not $v) { break }
    $t = $v.MainWindowTitle
    if ($t) {
      $fps = if ($t -match '(\d+(\.\d+)?) fps') { $matches[1] } else { '?' }
      $samples += $fps
    }
    Start-Sleep -Seconds 5
  }
  $gpu = (nvidia-smi --query-gpu=utilization.gpu --format=csv,noheader 2>$null)
  Add-Content $log ("cykl {0} [{1}]: fps = {2} | gpu {3}" -f $c, $state, ($samples -join ','), $gpu)
  if (-not (Get-Process victory -ErrorAction SilentlyContinue)) { Add-Content $log "cykl ${c}: proces zakonczony w trakcie"; break }
}
Add-Content $log "# koniec $(Get-Date -Format HH:mm:ss)"
