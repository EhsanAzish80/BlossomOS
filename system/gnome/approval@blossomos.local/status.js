// Presentation only: pending is the existing authenticated, live-deadline result.
export function indicatorState(pending, locked) {
    if (locked)
        return 'locked';
    return pending === true ? 'pending' : 'idle';
}
