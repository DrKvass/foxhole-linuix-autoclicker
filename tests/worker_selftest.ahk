; Appended only to a temporary copy by run_worker_smoke.py.
WorkerSelfTest:
SetTimer, CheckCommand, Off
SetTimer, Heartbeat, Off
SetTimer, CheckGame, Off
SetTimer, TestTimeout, -10000
TestReport := StateDir "\selftest-report"
FileDelete, %StateFile%
FileAppend, CONFIG`nalt-mode`n250`n0`n0`n0`n0`n1`n, %StateFile%
Gosub, CheckCommand
TestAssert(AltClick && !ShiftClick && Interval = 250, "Alt command/preferences decoded")
FileDelete, %StateFile%
FileAppend, CANCEL`nshift-mode`n750`n0`n0`n1`n0`n0`n, %StateFile%
Gosub, CheckCommand
TestAssert(!AltClick && ShiftClick && Interval = 750, "account switch retains preferences")
Gui, Probe:New, +HwndProbeWindow +ToolWindow
Gui, Probe:Show, NoActivate w120 h80, Clicker input test
for _, msg in [0x100, 0x101, 0x104, 0x105, 0x201, 0x202]
    OnMessage(msg, "CaptureProbeMessage")
for _, alt in [true, false] {
    ProbeMessages := []
    TestAssert(ModifiedLeftClick(ProbeWindow, 31, 47, alt), "send modified click")
    Sleep, 100
    TestAssert(ProbeMessages.Length() = 4, "four ordered modifier/mouse messages")
    TestAssert(ProbeMessages[1][1] = (alt ? 0x104 : 0x100), "modifier down message")
    TestAssert(ProbeMessages[1][2] = (alt ? 0x12 : 0x10), "correct modifier key")
    TestAssert(ProbeMessages[2][1] = 0x201 && ProbeMessages[2][2] = (alt ? 1 : 5), "mouse down flags")
    TestAssert(ProbeMessages[3][1] = 0x202 && ProbeMessages[3][2] = (alt ? 0 : 4), "mouse up flags")
    TestAssert(ProbeMessages[2][3] = (31 | (47 << 16)), "designated coordinates")
    TestAssert(ProbeMessages[4][1] = (alt ? 0x105 : 0x101), "modifier released")
}
; Run the production focus-gating function with deterministic focus/state probes.
ProbeStarts := 0, ProbePauses := 0
ProbeFocus := false, ProbeValid := true, Selecting := false, Running := false
ProbeToggleFocused()
TestAssert(ProbeStarts = 0 && ProbePauses = 0, "unfocused game ignored")
ProbeFocus := true, Selecting := true
ProbeToggleFocused()
TestAssert(ProbeStarts = 0, "selection never starts clicking")
Selecting := false, ProbeValid := false
ProbeToggleFocused()
TestAssert(ProbeStarts = 0 && !Selecting, "unset target ignored without selection")
ProbeValid := true
ProbeToggleFocused()
TestAssert(ProbeStarts = 1 && Running, "focused account starts")
ProbeToggleFocused()
TestAssert(ProbePauses = 1 && !Running, "focused account pauses")
Gui, Probe:Destroy
FileAppend, PASS: command modes; Alt/Shift message order and coordinates; focused start/pause guards.`n, %TestReport%
ExitApp

TestTimeout:
TestAssert(false, "worker self-test timed out")
return

CaptureProbeMessage(wParam, lParam, msg, hwnd) {
    global ProbeMessages, ProbeWindow
    if (hwnd = ProbeWindow) {
        ProbeMessages.Push([msg, wParam, lParam])
        return 0
    }
}
TestAssert(ok, message) {
    global TestReport
    if (!ok) {
        FileAppend, FAIL: %message%`n, %TestReport%
        ExitApp, 1
    }
}
ProbeGameAlive() {
    return true
}
ProbeTargetValid() {
    global ProbeValid
    return ProbeValid
}
ProbeWinActive(window) {
    global ProbeFocus
    return ProbeFocus
}
ProbeStartClicking() {
    global ProbeStarts, Running
    ProbeStarts++, Running := true
}
ProbePauseClicking(message) {
    global ProbePauses, Running
    ProbePauses++, Running := false
}
