# GNOME lock, idle and power

The default idle interval is five minutes. Users can change the interval in GNOME Settings; the screen blanks at that interval using GNOME's own idle handling. Root-owned dconf locks require locking to remain enabled, with no delay after blanking, and prohibit disabling the lock screen. Existing lock-before-sleep and pending-approval cancellation are unchanged.

Power profiles use power-profiles-daemon and GNOME Quick Settings. Available modes depend on the hardware driver: a VM may not offer Performance. Lid close requests suspend on battery and external power, and is ignored while docked. GNOME/logind inhibitors still apply.

The UPower drop-in changes only CriticalPowerAction to HybridSleep. Warning thresholds retain vendor defaults. UPower's native fallback tries Hibernate if HybridSleep is unavailable, then PowerOff if Hibernate is unavailable. No custom timer or battery handler is installed.

The defaults, dconf lock file, logind drop-in and UPower drop-in are hashed in the existing protection-health manifest. A missing or changed file is reported by the existing login warning; nothing repairs it automatically.

## Qualification

The disposable VM and Daily idle checks wait for GNOME SessionManager.IsSessionRunning, then temporarily set the user-adjustable idle delay to 60 seconds, wait 75 seconds without input and inspect logind LockedHint and pending approval cancellation. The test setting is reset afterwards to the five-minute default. The recorded result includes Mutter's actual idle counter, even on failure: a disturbed idle interval cannot qualify locking. Run the 75-second interval without host input or UTM polling, then retrieve the report. Earlier failed runs remain in the PR evidence; a later pass does not establish their cause. Test settings are not packaged.

Physical checks remain manual: lid close on battery/external power and docked, low-battery warnings and critical-action fallback, and real suspend/resume (including lock-before-suspend). ARM64 VM results do not qualify these hardware behaviours. Performance profile availability also needs supported hardware.
