# Stands in for lib/box/link.py Link: commands from the "app" go in, everything the box sends is kept.


class FakeLink:
    def __init__(self):
        self.watching = False
        self.sent = []                  # every message the engine sent
        self._incoming = []

    def command(self, msg):
        self._incoming.append(msg)

    def poll(self):
        commands, self._incoming = self._incoming, []
        return commands

    def send(self, msg):
        self.sent.append(msg)

    def event(self, kind, **fields):
        fields["ev"] = kind
        self.send(fields)

    def messages(self, key):
        """Every sent message that has this key, e.g. messages("ack")."""
        return [m for m in self.sent if key in m]
