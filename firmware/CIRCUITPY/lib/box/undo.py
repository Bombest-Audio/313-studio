# Undo for the beat: one slot that swaps, so pressing undo again is redo (docs/box-ux.md A3). Pure Python.


class Undo:
    def __init__(self, beat):
        self._beat = beat
        self._snap = None          # a beat snapshot to go back to (or forward to, after an undo)
        self._is_redo = False

    def remember(self, snap):
        """Keep the beat as it was before a change. snap: beat.snapshot() taken before the change."""
        self._snap = snap
        self._is_redo = False

    def swap(self):
        """Swap the beat with the slot. Returns "UNDO" or "REDO" for what just happened, or None if the slot is empty."""
        if self._snap is None:
            return None
        current = self._beat.snapshot()
        self._beat.restore(self._snap)
        self._snap = current
        word = "REDO" if self._is_redo else "UNDO"
        self._is_redo = not self._is_redo
        return word
