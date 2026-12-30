# The players for recordings: which one a recording gets, and the files they hold open. Pure Python: hw.py hands over
# the mixer's voices and how to open a WAV.
# A recording that is still ringing starts again on its own player, so a drum roll on one pad does not pile up. A new
# one takes a player that is quiet, else the one that started longest ago. Its file stays open on its player, so the
# next hit is quick.


class Player:
    def __init__(self, voice):
        self.voice = voice
        self.path = self.file = self.wave = None

    def let_go(self):
        """Stop, and close the file. In that order: the mixer reads the file while it plays."""
        self.voice.stop()
        if self.file:
            self.file.close()
        self.path = self.file = self.wave = None


class ClipVoices:
    def __init__(self, voices, open_wave):
        self.open_wave = open_wave            # open_wave(file) -> what a mixer voice can play
        self.players = [Player(v) for v in voices]      # the one that started longest ago first

    def _pick(self, path):
        for p in self.players:
            if p.path == path:
                return p
        for p in self.players:
            if not p.voice.playing:
                return p
        return self.players[0]

    def play(self, path):
        """Play a WAV. Raises what opening it raises, and then nothing is cut off. Raises what playing it raises,
        with the player empty again."""
        p = self._pick(path)
        if p.path != path:
            file = open(path, "rb")           # before let_go: a file that is not there must not cut a sound
            try:
                wave = self.open_wave(file)
            except Exception:
                file.close()
                raise
            p.let_go()
            p.path, p.file, p.wave = path, file, wave
        self.players.remove(p)
        self.players.append(p)
        try:
            p.voice.play(p.wave)
        except Exception:
            p.let_go()
            raise

    def stop_one(self, path):
        """Stop this recording if it plays. Its file stays open for the next hit."""
        for p in self.players:
            if p.path == path:
                p.voice.stop()

    def stop(self):
        """Stop them all and let go of every file, before one is written over."""
        for p in self.players:
            p.let_go()
